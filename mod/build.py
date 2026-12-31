"""Assembles the drop-in mod folder and its ZIP."""
import hashlib, json, os, shutil, sys, tempfile, zipfile
from validate_release import gate
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'render'))
import anim
from pathlib import Path
game = Path(os.environ['CS_GAME']); gd = game / 'gamedata'
here = Path(os.environ.get('AMBRY_WORK', Path(__file__).resolve().parents[1])); out = here / 'mod/AmbryColonists'
load = lambda p: json.loads(p.read_text(encoding='utf-8-sig'))
def save(p, o): p.parent.mkdir(parents=True, exist_ok=True); p.write_text(json.dumps(o, ensure_ascii=False, indent='\t'), encoding='utf-8')
if out.exists(): shutil.rmtree(out)
out.mkdir(); types = []; jobs = []; meshes_ = {}; monsters = []; extra = {}; clips = set()
same = {}
def clip(n):                                                   # equal clips are shared, which spares downloads and textures
    n = same.setdefault(hashlib.sha1(clip_file(n).read_bytes()).digest(), n); clips.add(n); return f'./animations/{n}.glb'
def clip_file(n): return here / (f'render/people/an/{n}.glb' if n.startswith('r_') else f'render/an/{n}.glb')
import crew, human
people = {}                                                     # model name -> {look: name of the realistic person}; jobs without all of their people and clips keep the old ones
for mesh, rows in human.JOBS.items():
    files_ = [here / f"render/people/{r['name']}{q}.glb" for r in rows for q in ('', '_dead')] + [here / f'render/people/an/{n}.glb' for r in rows for n in crew.clip_names(mesh, r['sex'] == 'f').values()]
    if all(q.exists() for q in files_): people[mesh] = {r['name'][-2:]: r['name'] for r in sorted(rows, key=lambda r: r['sex'] == 'f')}
import era
era_ = here / 'render/era'; ours = [{'keyName': 'pipliz.' + k, 'mesh': f'../meshes/jobs/{v[0]}.glb', 'npcType': 'worker'} for k, v in era.NPCS.items()]
for node in load(gd / 'baseconfig/npctypes.json') + ours:
    name = node['keyName'].removeprefix('pipliz.')
    if name in anim.ZOMBIES:
        (out / 'meshes').mkdir(exist_ok=True); monsters.append(name); extra[f'b_{name}'] = name
        for t, style in zip('ab', anim.ZOMBIES[name]):
            shutil.copy(here / f'render/t/{name}_{t}.glb', out / 'meshes')
            types.append({**node, 'keyName': node['keyName'] if t == 'a' else f'ambrycolonists.b_{name}', 'mesh': f'./meshes/{name}_{t}.glb', 'animation': clip('z_' + style)})
            for kind, c in (('h', 'zh_' + style), ('d', 'dead')):    # h: hitting, d: dying
                types.append({**node, 'keyName': f'ambrycolonists.{kind}{t}_{name}', 'mesh': f'./meshes/{name}_{t}.glb', 'animation': clip(c)}); extra[f'{kind}{t}_{name}'] = name
    if '/jobs/' not in node.get('mesh', ''): continue
    mesh = Path(node['mesh']).stem; job = node['keyName'].removeprefix('pipliz.')
    keep = {k: v for k, v in node.items() if k not in ('mesh', 'animation')}
    files_ = {t: anim.names(mesh, t[0] == 'f') for t in ('m1', 'm2', 'f1', 'f2')}; body = mesh
    if mesh in people:                                          # three looks; ColonistVariants.cs shows the first of a sex where the second is missing
        body = 'r_' + mesh; new = {f: crew.clip_names(mesh, f) for f in (False, True)}; files_ = {t: (new[t[0] == 'f'][files_[t][0]], {k: new[t[0] == 'f'][v] for k, v in files_[t][1].items()}) for t in people[mesh]}
    types.append({**keep, 'mesh': f'./meshes/{body}_m1.glb', 'animation': clip('dead' if job == 'networkplayer' else files_['m1'][0])}); tags = ['m1']
    if job != 'networkplayer':
        jobs.append(job); meshes_[job] = mesh; tags = list(files_)
        types += [{**keep, 'keyName': f'ambrycolonists.{t}_{job}', 'mesh': f'./meshes/{body}_{t}.glb', 'animation': clip(files_[t][0])} for t in tags[1:]]
        for kind in files_['m1'][1]:
            types += [{**keep, 'keyName': f'ambrycolonists.{t}{kind}_{job}', 'mesh': f'./meshes/{body}_{t}.glb', 'animation': clip(files_[t][1][kind])} for t in tags]
            extra.update({f'{t}{kind}_{job}': job for t in tags})
        types += [{**keep, 'keyName': f'ambrycolonists.{t}c_{job}', 'mesh': f'./meshes/{body}_{t}_dead.glb', 'animation': clip('dead')} for t in tags]   # c: shown at the moment of death
        extra.update({f'{t}c_{job}': job for t in tags})
        extra.update({f'{t}_{job}': job for t in tags[1:]})
    (out / 'meshes').mkdir(exist_ok=True)
    for t in tags:
        for q in ('', '_dead')[:1 if job == 'networkplayer' else 2]: shutil.copy(here / (f'render/people/{people[mesh][t]}{q}.glb' if mesh in people else f'render/t/{mesh}_{t}{q}.glb'), out / f'meshes/{body}_{t}{q}.glb')
save(out / 'npctypes.json', types)
beats = {}
for t_ in types:                                                # working colonists' tool strokes for the client's sounds
    look, _, job = t_['keyName'].removeprefix('ambrycolonists.').partition('_')
    mesh_ = Path(t_['mesh']).stem.rsplit('_', 1)[0].removeprefix('r_')
    if look[2:] in ('w', 'p', 'q') and t_['keyName'].startswith('ambrycolonists.') and mesh_ not in anim.GUARD_COOLDOWN:
        k_ = (mesh_, look[2:]); beats.setdefault(k_, None); beats[k_] = beats[k_] or anim.hits(*k_); t_['_beat'] = k_
hit_lines = [f"{t_['keyName']} {beats[t_['_beat']][0]:.3f} " + ' '.join(f'{a:.3f}:{s}' for a, s in beats[t_['_beat']][1]) for t_ in types if '_beat' in t_]
print(len(hit_lines), 'sounding clips,', sum(len(b[1]) for b in beats.values()), 'strokes, silent:', [k for k, b in beats.items() if not b[1]])
(out / 'animations').mkdir()
for c in sorted(clips): shutil.copy(clip_file(c), out / 'animations')
def find(o, path=()):
    for k, v in o.items():
        if k == 'npcs': return path, v['pipliz']
        if isinstance(v, dict) and (r := find(v, path + (k,))): return r
def merged(a, b):
    return {k: merged(a[k], b[k]) if k in a and k in b and isinstance(a[k], dict) else b[k] if k in b else a[k] for k in {**a, **b}}
words = [load(era_ / f'words_{q}.json') for q in ('cs', 'en')]                   # Czech players read Czech, everybody else English
english = find(load(gd / 'localization/en-US.json'))[1]; files = []
for e in load(gd / 'localization/modInfo.json')[0]['jsonFiles']:
    path, names = find(load(gd / 'localization' / e['relativePath'])); node = {'npcs': {'ambrycolonists': {k: names.get(j) or words[1]['sentences']['npcs']['pipliz'].get(j) or english.get(j) or 'Zombie' for k, j in extra.items()}}}
    for k in reversed(path): node = {k: node}
    node = merged(node, words[0 if e['relativePath'].startswith('cs') else 1])
    save(out / 'localization' / e['relativePath'], node); files.append({'fileType': 'addOrOverrideLocalization', 'relativePath': 'localization/' + e['relativePath']})
shutil.copytree(here / 'render/tex', out / 'textures'); have = {k: {q.stem for q in (out / 'textures' / k).glob('*.png')} for k in ('albedo', 'normal', 'heightSmoothnessSpecularity')}
blocks = load(gd / 'baseconfig/texturemapping.json'); game_ = '../../textures/materials/blocks/'; base_ = blocks.pop('_settings')
mapping = {'_settings': {**{k: v.replace('../textures/', '../../textures/') for k, v in base_.items()}, 'folderAlbedo': './textures/albedo/', 'folderNormal': './textures/normal/', 'folderHeight': './textures/heightSmoothnessSpecularity/'}}
for k, v in blocks.items():
    if v.get('albedo') in have['albedo']:
        assert v['normal'] in have['normal'] and v['height'] in have['heightSmoothnessSpecularity'], k
        mapping[k] = v
shutil.copytree(here / 'render/era/textures', out / 'textures', dirs_exist_ok=True); mapping.update({era.P + k: {'albedo': era.P + k, 'normal': era.P + k, 'height': era.P + k} for k in [*era.BLOCKS, *era.HOME, 'hempreal', 'hempstation']})
save(out / 'texturemapping.json', mapping); print(len(mapping) - 1, 'block materials')
table = {}
for q in sorted((here / 'render/mesh').glob('table*.json')): table.update(load(q))
shutil.copytree(here / 'render/mesh', out / 'meshes/blocks', ignore=shutil.ignore_patterns('table*.json')); save(out / 'blockmodels.json', table)
assert all((out / 'meshes/blocks' / v).exists() for v in table.values()); print(len(table), 'block models')
shutil.copytree(era_, out / 'era', ignore=shutil.ignore_patterns('words_*', 'files.json', 'textures*')); era_files = load(era_ / 'files.json'); shutil.copy(here / 'render/town/crate.ply', out / 'era/meshes')      # the server's crate; overrides.json points at it
shutil.copytree(here / 'render/trees', out / 'meshes/trees'); shutil.copy(here / 'mod/names.json', out)
save(out / 'stances.json', {j: anim.stance(m) for j, m in sorted(meshes_.items()) if anim.stance(m)})
(out / 'client').mkdir()
for q in ('AmbryVisuals.dll', 'AmbryLook.dll', 'install.ps1', 'Loader.cs', 'AmbryVisuals.cs', 'Meadow.cs', 'Foley.cs', 'Counter.cs', 'BestPicture.cs', 'HempLook.cs', 'SmoothPeople.cs', 'SmoothGround.cs', 'Footing.cs', 'Marker.cs', 'NaturalLook.cs', 'Trees.cs', 'PhotoSurfaces.cs', 'RealWater.cs'): shutil.copy(here / 'mod/client' / q, out / 'client')
for q in ('mod/client/shader/ambryground.bundle', 'mod/client/shader/ambrytrees.bundle', 'mod/client/shader/ambrychips.bundle', 'mod/client/shader/ambrywater.bundle', 'mod/client/shader/ambrywaves.png', 'render/leaves/trees.gz', 'render/surfaces/surfaces.bin', 'render/surfaces_credits.md'): shutil.copy(here / q, out / 'client')   # trees.gz comes from render/leaves.py, surfaces.bin from render/surfaces.py
(out / 'client/hemp').mkdir(); import subprocess
for q in ('hempreal', 'hempstation'): subprocess.run([sys.executable, str(here / f'render/{q}.py'), str(out / 'client/hemp')], check=True)   # detailed hemp: the server never sends these files
shutil.copytree(here / 'render/town', out / 'client/town', ignore=shutil.ignore_patterns('*.ply', '*.log'))      # detailed town from render/town.sh, not sent either
shutil.copy(here / 'render/milkyway.jpg', out / 'client'); (out / 'client/hits.txt').write_text('\n'.join(hit_lines) + '\n'); shutil.copytree(here / 'render/snd', out / 'audio')
for q in (here / 'mod').glob('*.cmd'): shutil.copy(q, out)
save(out / 'modInfo.json', [{'name': 'Ambry Colonists', 'description': 'Detailed colonists with job animations, creepy zombies and realistic block textures and models', 'version': '1.17.0', 'compatibleversions': ['0.18.0'], 'isoptional': False, 'marksgamemodded': True,
    'dllpath': 'AmbryColonists.dll', 'jsonFiles': [{'fileType': 'addOrReplaceNPCTypes', 'relativePath': 'npctypes.json'}, {'fileType': 'addOrOverrideTextureMappingEntries', 'relativePath': 'texturemapping.json'}, {'fileType': 'addOrReplaceAudio', 'relativePath': 'audio/audioFiles.json'}] + era_files + files}])
shutil.copy(here / 'mod/AmbryColonists.dll', out); shutil.copytree(here / 'mod/src', out / 'src')
(out / 'README.txt').write_text('''Ambry Colonists 1.17.0 (Colony Survival 0.18)
Novinka 1.17: hladky teren, skutecne stromy, fotkove povrchy, voda s odrazy, nove modely mesta, moderni ucesy.
Novinka 1.16: konopi: 5 odrud s % THC/CBD na vlastnich polich, growbox bez farmare, live rosin, jointy, CBD olej, space cake.
Novinka 1.15: remesla (Pekar, Sladek, Bylinkar, Hodinar), 6 trvalych technik, balista, Teslova civka, kourovy kos, hospoda, vyveska.
Novinka 1.14: po Svetove vystave nekonecne legendy, kazda chce vic.
Novinka 1.13: Pribeh kolonie, 8 kapitol od prvniho tabora po Svetovou vystavu (nahore v Saze kolonie).
Novinka 1.12: rano jedna souhrnna zprava, sezonni udalosti, v Saze nejblizsi milnik.
Novinka 1.11: pocasi (jasno, oblacno, zatazeno, mlha), obdobi videt v obraze, slavnost na tlacitko v Saze, spesne zakazky (!).
Novinka 1.10: Inventar > Kolonie > Saga kolonie: titul kolonie, milniky s odmenami, rocni obdobi (7 dni),
krvavy mesic kazdy 7. den (lze vypnout), vypravy do lesa, hor a ruin, statistiky. Pet novych nahodnych udalosti.
Jmena kolonistu jsou anglicky. Cesky: v names.json nastav "language": "cs".
Novinky: F3 skryje/ukaze pocitadlo FPS (vpravo dole, jen se zapnutym lepsim obrazem).
Inventar > Kolonie: prehled kolonie a vypinac adaptivnich priorit vyroby.
Tamtez Deni v kolonii: zakazky, karavany, divy, odhad nocniho utoku, vyzvy a vypinac nahodnych udalosti.

INSTALACE
1. Zavři hru i server. Starou složku gamedata/mods/AmbryColonists smaž.
2. Složku AmbryColonists dej do "Colony Survival/gamedata/mods/". Nic dalšího se nespouští.
3. Spusť hru a načti svět. Mód si přitom sám zapne nový vzhled.
4. Poprvé hru ještě jednou vypni a zapni. Od té chvíle je nový terén, stromy, voda i město vidět hned od začátku.

MULTIPLAYER
Hostitel musí mít mód vždy. Kdo se jen připojuje, dostane postavy, bloky, konopí i zvuky ze serveru sám (poprvé asi 290 MB),
ale terén, stromy, vodu a většinu města vidí ve starém vzhledu.
Kdo chce plný vzhled i při připojení, nainstaluje si mód stejně a jednou u sebe spustí jakýkoli svět s módem, viz kroky 3 a 4.

ENGLISH: close the game, put the AmbryColonists folder into "Colony Survival/gamedata/mods/", load a world, then restart the game once.
Full guide: https://github.com/kubaam/colony-survival-ambry-overhaul-mod/blob/main/docs/INSTALL.md

PRŮMYSLOVÁ ÉRA
Funguje ve stávajícím světě. Začíná za Soustruhem výzkumem "1. Pára" a pokračuje podle čísel. Nové věci mají vlastní záložku
"Průmyslová éra"; u každé je napsáno, kdo ji vyrábí a k čemu je. Provedou tě i úkoly "Éra páry" až "Světová výstava".

ODINSTALACE
Spusť VYPNOUT-LEPSI-OBRAZ.cmd a složku smaž. Bloky průmyslové éry pak ve světě nebudou fungovat, proto si předtím svět zazálohuj.
''', encoding='utf-8')

def triangles(q):                                              # the game gives every triangle of a person its own corners and counts them with 16 bits
    raw = q.read_bytes(); j = json.loads(raw[20:20 + int.from_bytes(raw[12:16], 'little')]); return sum(j['accessors'][p['indices']]['count'] for m in j.get('meshes', []) for p in m['primitives']) // 3
wrong = {str(q): n for q in {t['mesh'] for t in types} for n in [triangles(out / q)] if n > 21845}
assert not wrong, ('too many triangles for the game', wrong)
def joints(q):                                                 # the client refuses a model whose bones differ from its clip's
    raw = q.read_bytes(); j = json.loads(raw[20:20 + int.from_bytes(raw[12:16], 'little')]); return [j['nodes'][i]['name'] for i in j['skins'][0]['joints']]
bones = {q: joints(out / q) for t in types for q in (t['mesh'], t['animation'])}
wrong = [t['keyName'] for t in types if bones[t['mesh']] != bones[t['animation']]]
assert not wrong, (len(wrong), wrong[:5])
wrong = [t['keyName'] for t in types if ('.b_' in t['keyName'] or 'monster' in t['keyName'] or t['mesh'].endswith('_dead.glb')) and len(bones[t['mesh']]) != 16]
assert not wrong, ('no ragdoll', wrong[:5])
for q in (out / 'meshes').rglob('*.ply'):                       # the game reads triangles and quads only
    lines = q.read_text().splitlines(); faces = int(next(l for l in lines if l.startswith('element face')).split()[-1])
    assert max(int(l.split(' ', 1)[0]) for l in lines[-faces:]) <= 4, q
shared = {t['animation'] for t in types if t['keyName'] == 'pipliz.networkplayer' or t['mesh'].endswith('_dead.glb') or t['keyName'].startswith(('ambrycolonists.da_', 'ambrycolonists.db_'))}
assert len(shared) == 1, shared                                # else players move like the first body that fell
living = {t['mesh'] for t in types if t['mesh'].count('/') == 2 and not t['mesh'].endswith('_dead.glb') and 'monster' not in t['mesh']}; weight = sum((out / q).stat().st_size for q in living) / 1e6; print(len(people), 'jobs with realistic people; living people', round(weight, 1), 'MB, clips', round(sum(q.stat().st_size for q in (out / 'animations').glob('*.glb')) / 1e6, 1), 'MB'); assert weight <= 114, weight          # a joining client is dropped after 30 s of unpacking
print('skeletons match, faces fine')

def package_release(out, archive):
    """Only replace an existing release after the new archive passes all checks."""
    with tempfile.TemporaryDirectory(prefix='.ambry-release-', dir=archive.parent) as tmp:
        candidate = Path(tmp) / archive.name
        with zipfile.ZipFile(candidate, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            for p in sorted(out.rglob('*')):
                if p.is_file(): z.write(p, p.relative_to(out.parent))
        with zipfile.ZipFile(candidate) as z:
            total, missing, unknown = gate(z)
            if missing or unknown:
                raise ValueError(f'Release validation failed: {total} references; missing {missing}; nested references unknown: {unknown}')
            if (bad := z.testzip()) is not None:
                raise ValueError(f'Release CRC failure: {bad}')
        os.replace(candidate, archive)
    print(total, 'release references verified; CRC OK')

package_release(out, here / 'mod/AmbryColonists.zip')
print(len(types), 'types', len(jobs), 'jobs', len(monsters), 'monsters', len(clips), 'clips', 'locale root', path, 'zip MB', round(os.path.getsize(here / 'mod/AmbryColonists.zip') / 1e6, 1))
