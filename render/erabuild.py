"""Turns the table in era.py into the game's files: `render/era` becomes the mod's `era` folder."""
import os
import concurrent.futures as cf
import json
from pathlib import Path
import numpy as np
from era import *
import crops
import hempart
import hempreal
import hemptex
from eramodels import STATIONS, cube_icon, icon, picture

HERE = Path(__file__).resolve().parent
BASE = os.environ['CS_GAME'] + '/gamedata/baseconfig/'
STATIONS = {**STATIONS, 'hempworkshop': hempart.hempworkshop, 'growbox': hempart.growbox}
LOOKS = {k: s[8] for k, s in STRAINS.items()}
WILD = {'hempyoung': 1, 'hempwild': 3}                         # seedlings of every strain; the game's own field hemp in flower
HEMPSOIL = 8                                                   # a mark of our own beside the game's 1 arable, 2 marsh, 4 heath: hemp grows in every biome, other crops keep their rules
PAINTED = {'sideall': P + SHEET, 'customData': {'useNormalMap': True}}     # models that lie on the hemp sheet


def textures(out):
    import textures as T
    w = T.Writer(out); hemptex.write(out, P + SHEET); hempreal.write(out, P + 'hempreal'); X, Y, N = T.X, T.Y, T.N
    grain, big, pits = T.noise(901, 1.0), T.noise(902, 2.4), np.clip(T.noise(903, 1.3) - 1.5, 0, 1)
    edge = lambda k: np.minimum(np.minimum((X * k) % 1, 1 - (X * k) % 1), np.minimum((Y * k) % 1, 1 - (Y * k) % 1)) / k

    def slab(name, base, joints=0, holes=False):
        h = np.clip(.72 + .035 * big + .020 * grain - .30 * pits, 0, 1); rgb = T.tone(.94 + .055 * big + .030 * grain - .22 * pits, base)
        if joints:
            g = np.clip(edge(joints) / .008, 0, 1); h = h * (.45 + .55 * g); rgb = rgb * (.55 + .45 * g)[..., None]
        for cx in (.14, .36, .64, .86) if holes else ():
            for cy in (.14, .36, .64, .86):
                k = np.clip((np.hypot(X - cx, Y - cy) - .012) / .006, 0, 1); h = h * (.5 + .5 * k); rgb = rgb * (.45 + .55 * k)[..., None]
        w.albedo(P + name, np.clip(rgb * T.occlusion(h, 6, 1.2)[..., None], 0, 1)); w.surface(P + name, h, .22 + .05 * grain, np.full((N, N), .08), 6, .5)
    slab('concrete', (.63, .63, .61)); slab('concretedark', (.33, .34, .36)); slab('concretepanel', (.70, .69, .66), 2, True)
    d1, d2, i = T.voronoi(911, 900, 1, 1, .004); g, r = np.clip((d2 - d1) / .02, 0, 1), T.rand(i, 912)
    w.albedo(P + 'asphalt', np.clip(T.tone(.55 + .75 * g * r + .04 * grain, (.20, .20, .21)), 0, 1)); w.surface(P + 'asphalt', np.clip(.35 + .4 * g * r, 0, 1), np.full((N, N), .16), np.full((N, N), .06), 7, .5)
    g = np.clip((edge(4) - .005) / .010, 0, 1); k = T.rand((np.floor(X * 4) + 4 * np.floor(Y * 4)).astype(int), 921)
    w.albedo(P + 'tileswhite', np.clip(T.mix(T.tone(np.ones((N, N)), (.62, .61, .58)), T.tone(.96 + .05 * k + .008 * big, (.93, .94, .93)), g), 0, 1)); w.surface(P + 'tileswhite', .35 + .45 * g, .15 + .70 * g, .25 * g + .03, 7, .5)
    rim = np.clip((edge(1) - .03) / .012, 0, 1); brushed = T.noise(931, 1.2, 14, 1); rivet = np.zeros((N, N))
    for c in (.10, .30, .50, .70, .90):
        for cx, cy in ((c, .06), (c, .94), (.06, c), (.94, c)): rivet = np.maximum(rivet, np.clip(1 - np.hypot(X - cx, Y - cy) / .020, 0, 1) ** .5)
    w.albedo(P + 'steelplate', np.clip(T.tone(.88 + .045 * brushed + .05 * big + .16 * rivet - .10 * (1 - rim), (.58, .61, .64)), 0, 1))
    w.surface(P + 'steelplate', np.clip(.55 + .15 * (1 - rim) + .01 * brushed + .3 * rivet, 0, 1), .62 + .06 * brushed, np.full((N, N), .55), 7, .5)
    frame, bars = np.clip((edge(1) - .07) / .01, 0, 1), .5 + .5 * np.cos(2 * np.pi * Y * 4)
    w.albedo(P + 'ceilinglight', np.clip(T.mix(T.tone(.9 + .03 * brushed, (.62, .64, .66)), T.tone(.90 + .10 * bars, (1.0, .99, .95)), frame), 0, 1)); w.surface(P + 'ceilinglight', .75 - .25 * frame, np.full((N, N), .5), np.full((N, N), .2), 6, .4)


    # things for the home
    d1, d2, i = T.voronoi(941, 70, 1, 1, .012); g, k = np.clip((d2 - d1) / .035, 0, 1), T.rand(i, 942)
    w.albedo(P + 'cobbleroad', np.clip(T.mix(T.tone(.8 + .06 * grain, (.30, .27, .22)), T.tone(.82 + .28 * k + .05 * grain + .04 * big, (.50, .49, .46)), g), 0, 1)); w.surface(P + 'cobbleroad', np.clip(.2 + .65 * np.sqrt(g) + .02 * grain, 0, 1), .18 + .14 * g, np.full((N, N), .08), 7, .6)
    slope = np.abs(((X - Y) + .5) % 1 - .5) / 2 ** .5; beam = np.clip((.085 - np.minimum(edge(1), slope)) / .006, 0, 1); fibre = T.noise(951, 1.0, 12, 1)
    w.albedo(P + 'timberframe', np.clip(T.mix(T.tone(.96 + .05 * big + .03 * grain, (.84, .79, .67)), T.tone(.85 + .14 * fibre, (.31, .20, .12)), beam), 0, 1)); w.surface(P + 'timberframe', np.clip(.45 + .30 * beam + .03 * grain, 0, 1), .14 + .08 * beam, np.full((N, N), .06), 6, .5)
    dark = ((np.floor(X * 4) + np.floor(Y * 4)) % 2)[...]; g = np.clip((edge(4) - .003) / .006, 0, 1)
    w.albedo(P + 'checkerfloor', np.clip(T.mix(T.tone(np.ones((N, N)), (.30, .29, .27)), T.mix(T.tone(.94 + .05 * big + .03 * grain, (.80, .78, .72)), T.tone(.94 + .10 * big + .04 * grain, (.17, .17, .19)), dark), g), 0, 1)); w.surface(P + 'checkerfloor', .4 + .4 * g, .2 + .4 * g, .05 + .15 * g, 6, .5)
    weave = .5 + .25 * np.sin(2 * np.pi * X * 64) + .25 * np.sin(2 * np.pi * Y * 64); rim_ = edge(1); gold = np.clip(1 - np.abs(rim_ - .09) / .016, 0, 1)
    w.albedo(P + 'carpetred', np.clip(T.mix(T.tone(.80 + .22 * weave + .05 * big, (.55, .09, .10)), T.tone(.85 + .2 * weave, (.80, .62, .24)), gold), 0, 1)); w.surface(P + 'carpetred', np.clip(.4 + .25 * weave + .1 * gold, 0, 1), np.full((N, N), .06), np.full((N, N), .03), 5, .4)
    joint = np.clip((edge(2) - .002) / .003, 0, 1); vein = np.maximum(np.clip(1 - np.abs(T.noise(971, 3.0, high=26)) / .10, 0, 1), .6 * np.clip(1 - np.abs(T.noise(972, 2.6, high=40)) / .06, 0, 1))
    w.albedo(P + 'marble', np.clip(T.mix(T.tone(np.ones((N, N)), (.55, .54, .52)), T.mix(T.tone(.97 + .03 * big, (.88, .87, .84)), T.tone(np.ones((N, N)), (.56, .57, .60)), .75 * vein), joint), 0, 1)); w.surface(P + 'marble', .4 + .35 * joint, .25 + .5 * joint, .05 + .15 * joint, 5, .3)
    u, v = (X * 2) % 1 - .5, (Y * 2) % 1 - .5; far, turn_ = np.hypot(u, v), np.arctan2(v, u); star = np.clip((.30 + .11 * np.cos(8 * turn_) - far) / .012, 0, 1); ring = np.clip(1 - np.abs(far - .455) / .022, 0, 1)
    d1, d2, i = T.voronoi(975, 1600, 1, 1, .004); g, k = np.clip((d2 - d1) / .010, 0, 1), T.rand(i, 976); base = T.mix(T.mix(T.tone(.82 + .36 * k, (.16, .32, .56)), T.tone(.90 + .16 * k, (.90, .87, .78)), star), T.tone(.85 + .25 * k, (.80, .60, .22)), ring)
    w.albedo(P + 'mosaicblue', np.clip(T.mix(T.tone(np.ones((N, N)), (.50, .49, .46)), base, g), 0, 1)); w.surface(P + 'mosaicblue', .3 + .4 * g, .15 + .5 * g, .05 + .15 * g, 6, .4)
    n_ = 8; a_, b_ = np.floor(X * n_).astype(int), np.floor(Y * n_).astype(int); q_ = (a_ - b_) % 4; flat = q_ < 2                    # planks of one by two cells, lying and standing in turn
    fx, fy = (X * n_) % 1, (Y * n_) % 1; along = np.where(flat, (fx + q_) / 2, (fy + 3 - q_) / 2); across = np.where(flat, fy, fx); plank = np.where(flat, (a_ - q_) % n_ + n_ * b_, a_ + n_ * ((b_ - 3 + q_) % n_) + n_ * n_)
    k, g = T.rand(plank, 981), np.clip((np.minimum(np.minimum(across, 1 - across), 2 * np.minimum(along, 1 - along)) - .02) / .05, 0, 1); fibre = np.where(flat, T.noise(982, 1.0, 12, 1), T.noise(983, 1.0, 1, 12))
    w.albedo(P + 'herringbone', np.clip(T.tone((.45 + .55 * g) * (.80 + .34 * k + .07 * fibre), (.58, .38, .21)), 0, 1)); w.surface(P + 'herringbone', np.clip(.35 + .4 * g + .02 * fibre, 0, 1), .18 + .22 * g, np.full((N, N), .08), 5, .4)
    g = np.clip((edge(4) - .006) / .008, 0, 1); k = T.rand((np.floor(X * 4) + 4 * np.floor(Y * 4)).astype(int), 991)
    w.albedo(P + 'terracotta', np.clip(T.mix(T.tone(.9 + .05 * grain, (.62, .57, .50)), T.tone(.84 + .26 * k + .06 * big + .04 * grain, (.68, .34, .20)), g), 0, 1)); w.surface(P + 'terracotta', np.clip(.3 + .45 * g + .02 * grain, 0, 1), .12 + .12 * g, np.full((N, N), .06), 6, .5)
    chips = np.zeros((N, N)); shade = np.zeros((N, N))                                                                 # hempcrete: straw-like hurds pressed into clay
    for j, (a, b) in enumerate(((9, 1), (1, 9), (7, 2), (2, 7))): v = T.noise(995 + j, 1.1, a, b); hit = v > 1.0; chips = np.where(hit, np.clip((v - 1.0) * 1.6, 0, 1), chips); shade = np.where(hit, j * .06, shade)
    w.albedo(P + 'hempcrete', np.clip(T.mix(T.tone(.86 + .07 * big + .05 * grain - .16 * pits, (.66, .60, .46)), T.tone(.84 + shade + .10 * grain, (.84, .75, .50)), np.clip(chips * 3, 0, 1)), 0, 1)); w.surface(P + 'hempcrete', np.clip(.42 + .35 * chips + .04 * grain - .20 * pits, 0, 1), .10 + .06 * chips, np.full((N, N), .05), 7, .6)
    d1, d2, i = T.voronoi(961, 1500, 1, 1, .004); g, k = np.clip((d2 - d1) / .018, 0, 1), T.rand(i, 962)
    w.albedo(P + 'hedge', np.clip(T.mix(T.tone(np.full((N, N), .55), (.10, .16, .06)), T.tone(.62 + .62 * k + .08 * big, (.22, .37, .12)), g), 0, 1)); w.surface(P + 'hedge', np.clip(.15 + .75 * g * (.4 + .6 * k), 0, 1), .12 + .18 * g, np.full((N, N), .05), 8, .7)


def draw(task):
    """Mesh and icon of one thing; returns its number of vertices, or nothing for things that are only an icon."""
    out, k = Path(task[0]), task[1]
    if k in ('rawhemp', 'rawfibre'): hempart.icon(hempart.bundle() if k == 'rawhemp' else hempart.fibre(), out / f'icons/{P}{k}.png'); return k, None
    if k[:-1] in STRAINS and k[-1] in '1234': return k, hempreal.plain(hempreal.looks()[k[:-1]], int(k[-1]), str(out / f'meshes/{P}{k}.ply'))
    if k in WILD: return k, hempart.plant(WILD[k]).write(out / f'meshes/{P}{k}.ply')
    if k in STRAINS: hemptex.nugget(*map(crops.rgb, LOOKS[k][:3]), out / f'icons/{P}{k}.png'); return k, None
    m = hempart.picture(k, LOOKS)
    if m: hempart.icon(m, out / f'icons/{P}{k}.png'); return k, None
    if k in STATIONS:
        m = STATIONS[k]()
        for t in ('day', 'night') if k in ('rifleman', 'gunner') else (None,): hempart.icon(m, out / f'icons/{P}{k}.png') if k in HEMP else icon(m, out / f'icons/{P}{k}{t + "job" if t else ""}.png', t)
        return k, m.write(out / f'meshes/{P}{k}.ply')
    if k in ITEMS or k in MEALS: icon(picture(k), out / f'icons/{P}{k}.png')
    else: cube_icon(out / f'textures/albedo/{P}{k}.png', out / f'icons/{P}{k}.png')
    return k, None


def main():
    out = HERE / 'era'
    for d in ('meshes', 'icons', 'recipes'): (out / d).mkdir(parents=True, exist_ok=True)
    load = lambda f: json.load(open(BASE + f, encoding='utf-8-sig'))
    pic = lambda k: f'./icons/{P}{k}.png'
    tab = lambda k: HEMPTAB if k in HEMP else CRAFTTAB if k in CRAFTS else TAB
    name = lambda k: P + k[:-1] if k.endswith('*') else k      # a star marks our own things in the recipe table

    def save(f, o):
        with open(out / f, 'w', encoding='utf-8') as t: json.dump(o, t, ensure_ascii=False, indent=1)
    textures(str(out / 'textures'))
    with cf.ProcessPoolExecutor(8) as ex:
        sizes = {k: n for k, n in ex.map(draw, [(str(out), k) for k in [*STATIONS, *ITEMS, *MEALS, *BLOCKS, *HOME, 'rawhemp', 'rawfibre', *WILD, *(s + n for s in STRAINS for n in '1234')]]) if n}

    types = {P + k: {'categories': [tab(k)], 'icon': pic(k), 'isPlaceable': False} for k in ITEMS}
    types.update({P + k: {'categories': ['food'], 'icon': pic(k), 'isPlaceable': False, 'colonyPointsMeal': v[4]} for k, v in MEALS.items()})
    weapon = load('types.json')['musket']['attachBehaviour']; weapon[0].update(ammo=[{'type': P + 'rifleammo'}], cooldown=1.4, damage=2200, shootaudio='ambryrifle'); types[P + 'rifle']['attachBehaviour'] = weapon
    types[P + 'powertools']['attachBehaviour'] = [{'craftingspeed': 16.0, 'durability': 20000.0, 'id': 'tool', 'scienceHint': f'{P}.powertools'}]
    for k in BLOCKS: types[P + k] = {'categories': [TAB, 'decorative'], 'icon': pic(k), 'maxStackSize': 200, 'movementCost': 1, 'onPlaceAudio': 'stonePlace', 'onRemoveAudio': 'stoneDelete', 'sideall': 'SELF'}
    for k in HOME: types[P + k] = {'categories': ['decorative'] + ([HEMPTAB] if k in HEMP else []), 'icon': pic(k), 'maxStackSize': 200, 'movementCost': 1, 'onPlaceAudio': 'woodPlace' if k in ('timberframe', 'herringbone') else 'grassDelete' if k == 'hedge' else 'stonePlace',
                                   'onRemoveAudio': 'woodDeleteLight' if k in ('timberframe', 'herringbone') else 'grassDelete' if k == 'hedge' else 'stoneDelete', 'sideall': 'SELF'}
    types[P + 'asphalt']['movementCost'] = types[P + 'cobbleroad']['movementCost'] = types[P + 'carpetred']['movementCost'] = -1
    types[P + 'ceilinglight']['customData'] = {'torches': {'merged': {'color': '#eef4ff', 'intensity': 6.0, 'range': 18, 'volume': 0.0}}}
    # Every strain is a field of its own: four stages (seedling, leafy bush, early flower, ripe) that grow by the hour, so a quick strain is ready earlier.
    # They grow on the ground of every biome, sand and snow included. The plants come from hempreal.py; clients with the add-on swap in its detailed ones.
    field = {k: v for k, v in load('types.json')['hempstage2'].items() if k not in ('mesh', 'onRemoveType')} | {'sideall': P + 'hempreal', 'customData': {'useNormalMap': True}}; growables, areas = [], []
    for k, s in STRAINS.items():
        for n in '1234': types[P + k + n] = {**field, 'mesh': f'./meshes/{P}{k}{n}.ply', **({'onRemove': [{'type': P + k, 'amount': s[4]}, {'type': P + k, 'chance': s[5]}, {'type': 'hemp', 'chance': .5}]} if n == '4' else {'onRemoveAmount': 0})}
        if not s[5]: types[P + k + '4']['onRemove'].pop(1)
        types[P + k + '1']['requiredFertilityBelow'] = HEMPSOIL; stages = [P + k + n for n in '1234']
        growables.append({'identifier': P + k, 'patchType': 'simpleStages', 'growthType': 'Always', 'stages': [{'type': t, 'growthTime': s[3] / 3} for t in stages]})
        areas.append({'identifier': f'{P}.{k}', 'npcType': 'pipliz.hempfarmer', 'patchType': 'simpleFarm', 'fertileRequirement': HEMPSOIL, 'shouldTurnArableIntoDirt': True, 'stages': stages})
    areas.append({**next(j for j in load('areajobs.json') if j['identifier'] == 'pipliz.hempfarmer'), 'fertileRequirement': HEMPSOIL})     # the game's own hemp wanted a marsh
    soil = {k: {'blockFertility': v.get('blockFertility', 0) | HEMPSOIL} for k, v in load('types.json').items() if v.get('blockFertility') or k in ('sand', 'snow')}
    save('growables.json', growables); save('areajobs.json', areas); save('overrides.json', {**soil, 'hempstage1': {'requiredFertilityBelow': HEMPSOIL, 'mesh': f'./meshes/{P}hempyoung.ply', **PAINTED}, 'hempstage2': {'mesh': f'./meshes/{P}hempwild.ply', **PAINTED}, 'hemp': {'icon': pic('rawhemp')}, 'hempfibre': {'icon': pic('rawfibre')}})
    save('strains.json', [{'key': k, 'name': s[0], 'thc': s[1], 'cbd': s[2], 'hours': s[3], 'box': s[6], 'science': f'{P}.{s[7]}'} for k, s in STRAINS.items()])      # read by Hemp.cs
    blocks = []

    def rotated(k, mesh, base):
        blocks.append({'typeName': P + k, 'generateType': 'rotateBlock', 'baseType': {'icon': pic(k), 'mesh': f'./meshes/{P}{mesh}.ply', 'isSolid': False, 'needsBase': True, 'sideall': 'neutral', 'onPlaceAudio': 'woodPlace', 'onRemoveAudio': 'woodDeleteLight', **base}})
    audio = {'hempworkshop': 'ambryrustle', 'bakehouse': 'ambryrustle', 'brewery': 'ambrypour', 'herbalisttable': 'ambrypour', 'clockbench': 'ambryratchet', 'machineshop': 'ambrysteam', 'concretemixer': 'ambrymixer', 'electricshop': 'ambryelectric', 'chemlab': 'ambrybubbling', 'armoury': 'gunsmith'}
    high = {'hempworkshop': .70, 'bakehouse': .62, 'brewery': .80, 'herbalisttable': .72, 'clockbench': .74, 'machineshop': 1.08, 'concretemixer': .75, 'electricshop': .82, 'chemlab': .83, 'armoury': .91}
    for k, v in SHOPS.items():
        rotated(k, k, {**({'sideall': P + SHEET} if k in HEMP else {}), 'attachBehaviour': [{'id': 'craftingblock', 'npcType': 'pipliz.' + v[4], 'onCraftedAudio': audio[k], 'timeBetweenHauls': 40}], 'categories': [tab(k), 'job'], 'lightingTransparency': 150, 'pathingImpact': 'AsUntouchableSolid',
                       'colliders': [{'min': [-.5, -.5, -.5], 'max': [.5, .08, .5]}, {'min': [-.25, .081, -.48], 'max': [.25, high[k], .48], 'impactsBlockPlacement': True}]})
    for k, wide, top in (('radio', .16, -.06), ('fridge', .38, .49), ('television', .25, .36)):
        rotated(k, k, {'categories': [TAB, 'decorative'], 'lightingTransparency': 180, 'pathingImpact': 'AsUntouchableSolid', 'maxStackSize': 50, 'colliders': [{'min': [-wide, -.5, -.42], 'max': [wide, top, .42]}]})
    for k, wide, deep, top in (('gardenbench', .26, .48, .12), ('flowerpot', .22, .22, .20), ('barrel', .30, .30, .26), ('signpost', .10, .10, .5), ('autocrossbow', .34, .34, .30), ('infirmary', .32, .46, .5), ('weaponrack', .18, .44, .5), ('toolcart', .28, .44, .30), ('travelstone', .30, .30, .5), ('woodpile', .30, .46, .20), ('scarecrow', .14, .30, .5), ('marketstall', .40, .48, .5), ('trophy', .20, .20, .20), ('wonderwell', .46, .46, .5), ('wonderfountain', .46, .46, .5), ('wonderstatue', .32, .32, .5), ('wonderclock', .30, .30, .5), ('streetlamp', .16, .16, .5), ('ballista', .36, .44, .40), ('teslacoil', .30, .30, .5), ('smokebrazier', .24, .24, .10), ('tavern', .40, .48, .5), ('noticeboard', .10, .46, .5), ('grandclock', .18, .24, .5), ('growbox', .40, .46, .5)):
        sheet = {'sideall': P + SHEET} if k in HEMP else {}
        glow = {'streetlamp': ('#ffc77d', 9.0, .55, 18), 'smokebrazier': ('#ff8a3c', 5.0, .35, 10), 'teslacoil': ('#8fc4ff', 5.0, .60, 10), 'growbox': ('#d68cff', 4.0, .40, 7)}.get(k)
        light = {'customData': {'torches': {'merged': {'color': glow[0], 'intensity': glow[1], 'offsety': glow[2], 'range': glow[3], 'volume': 0.0}}}} if glow else {}
        rotated(k, k, {'categories': ['decorative'] + ([HEMPTAB] if k in HEMP else []) + (['light'] if light else []), 'lightingTransparency': 220, 'pathingImpact': 'AsUntouchableSolid', 'maxStackSize': 50, 'colliders': [{'min': [-wide, -.5, -deep], 'max': [wide, top, deep]}], **light, **sheet})
    for k, (_, _, sleep, damage, cooldown, reach) in GUARDS.items():
        rotated(k + 'job', 'rifleman' if 'rifle' in k else 'gunner', {'attachBehaviour': [{'id': 'guard', 'npcType': 'pipliz.' + k, 'cooldownShot': cooldown, 'damage': damage, 'hitForce': 25, 'range': reach, 'onHitAudio': 'fleshHit', 'onShootAudio': 'ambryrifle' if 'rifle' in k else 'ambrymachinegun',
                                'shootRequirements': [{'type': P + 'rifleammo'}], 'sleepType': sleep}], 'categories': [TAB, 'defense', 'guard'], 'lightingTransparency': 220, 'maxStackSize': 60, 'movementCost': 2, 'colliders': [{'min': [.22, -.5, -.36], 'max': [.38, -.36, -.12]}]})
    save('types.json', types); save('blocks.json', blocks)
    tools = [s for s in load('toolsets.json') if 'steeltools' in s['usable']]
    for s in tools: s['usable'].insert(0, P + 'powertools'); s['shown'].insert(0, P + 'powertools')
    save('toolsets.json', tools)

    files = [('addNewTypes', 'types.json', None), ('overrideTypeProperties', 'overrides.json', None), ('addOrOverrideGrowableTypes', 'growables.json', None), ('addOrOverrideAreaJobs', 'areajobs.json', None), ('generateBlocks', 'blocks.json', None), ('setToolsets', 'toolsets.json', None), ('addScience', 'science.json', None), ('addOrReplaceQuests', 'quests.json', None), ('addOrReplacePointRecipes', 'recipes/merchant.json', None)]
    weight = 5_000_000
    # A name with a dot is the game's own research; '@job' repeats what the job's first recipe needs.
    first = lambda job: next((r['requiresScience'] for r in load(f'recipes/recipes_{job}.json') if 'requiresScience' in r), None)
    def after(sci):
        key = first(sci[1:]) if sci[0] == '@' else sci if '.' in sci else f'{P}.{sci}'
        return {'requiresScience': key} if key else {}
    for job, rows in RECIPES.items():
        npc = job if '.' in job else 'pipliz.' + job; short = npc.split('.')[1]; recipes = []
        for res, n, sec, limit, need, sci in rows:
            weight += 10; res, _, kind = res.partition('#')
            recipes.append({'name': f'{P}.{short}.{res}{kind}', 'cooldown': float(sec), 'defaultLimit': limit, 'requires': [{'type': name(k), 'amount': v} for k, v in need.items()], 'results': [{'type': P + res, 'amount': n}], **after(sci), 'sortWeight': weight})
        save(f'recipes/{short}.json', recipes); files.append(('addOrReplaceNPCRecipes', f'recipes/{short}.json', npc))
    sell = []
    for i in range(FAIRS + 1):                                  # each fair adds a better offer for the same goods
        for k, pay in PRICES.items():
            weight += 10; sell.append({'name': f'{P}.merchant.{k}{i}', 'requires': [{'type': P + k}], 'results': [{'type': 'points', 'amount': round(pay * (1 + .2 * i))}], 'requiresScience': f'{P}.fair{i}' if i else f'{P}.appliances', 'sortWeight': weight})
    for k, (pay, sci) in TRADE.items(): weight += 10; sell.append({'name': f'{P}.merchant.{k}', 'requires': [{'type': P + k}], 'results': [{'type': 'points', 'amount': pay}], 'requiresScience': sci, 'sortWeight': weight})
    save('recipes/merchant.json', sell)
    job_of = {'hempstrains': 'hempworker', 'baking': 'baker', 'brewing': 'brewer', 'herbalism': 'herbalist', 'clockmaking': 'clockmaker', 'steam': 'machinist', 'concrete': 'concreteworker', 'electricity': 'electrician', 'chemistry': 'chemist', 'modernarms': 'armourer'}; science = []
    for n, (k, _, _, _, _, points, items, after, image) in enumerate(SCIENCE):
        s = {'key': f'{P}.{k}', 'icon': pic(image), 'colonyPointRequirement': points, 'itemRequirements': [{'type': t, 'amount': a} for t, a in items.items()], 'dependencies': [d if '.' in d else f'{P}.{d}' for d in after], 'sortWeight': 50_000_000 + n * 10}
        if k in job_of: s['unlocksClientHints'] = [{'data': 'pipliz.' + job_of[k], 'type': 'NPCType'}]
        science.append(s)
    save('science.json', science)
    quests, images = [], ('steamengine', 'concrete', 'lightbulb', 'plastic', 'rifle', 'powertools', 'television')
    for n, (_, _, steps, _, conditions, reward) in enumerate(QUESTS):
        key = f'popup.inventory.quests.content.{P}{n}'
        before = {'type': 'completedQuest', 'quest': f'{P}.quest.{n - 1}' if n else 'pipliz.quest.intomodernity'}     # the quest that asks for metal lathes
        quests.append({'key': f'{P}.quest.{n}', 'title': key + '.title', 'description': key + '.description', 'icon': pic(images[n]), 'sortOrder': 1000 + 10 * n, 'preconditions': [before], 'conditions': conditions,
                       'reward': {'type': 'stockpileItems', 'items': [{'type': t, 'amount': a} for t, a in reward.items()]}, 'instructions': [f'{key}.instructions.{i}' for i in range(len(steps))]})
    for n, (key, _, _, steps, _, conditions, reward, image, before) in enumerate(HOME_QUESTS):
        text = f'popup.inventory.quests.content.{P}{key}'
        quests.append({'key': f'{P}.quest.{key}', 'title': text + '.title', 'description': text + '.description', 'icon': pic(image), 'sortOrder': 900 + 10 * n, 'preconditions': [{'type': 'completedQuest', 'quest': 'pipliz.quest.' + before}], 'conditions': conditions,
                       'reward': {'type': 'stockpileItems', 'items': [{'type': t, 'amount': a} for t, a in reward.items()]}, 'instructions': [f'{text}.instructions.{i}' for i in range(len(steps))]})
    save('quests.json', quests)
    save('files.json', [{'fileType': t, 'relativePath': 'era/' + f, **({'npcType': n} if n else {})} for t, f, n in files])
    for lang, i in (('cs', 0), ('en', 1)):
        names, uses = {}, {}
        for k, v in {**ITEMS, **BLOCKS, **GOODS, **MEALS, **HOME, **DECOR}.items(): names[P + k], uses[P + k] = v[i], v[2 + i]
        for k, s in STRAINS.items():
            for n in '1234': names[P + k + n], uses[P + k + n] = s[0], s[9 + i]
        for k, v in SHOPS.items(): names[P + k], uses[P + k] = v[i], v[5 + i]
        for k, v in GUARDS.items():
            names[P + k + 'job'] = v[i]; uses[P + k + 'job'] = (f'Stráž s dosahem {v[5]} bloků, potřebuje puškové náboje. Vyrábí Zbrojíř.', f'Guard with a range of {v[5]} blocks, needs rifle rounds. Made by the Armourer.')[i]
        content = {f'{P}{n}': {'title': q[i], 'description': ('Průvodce průmyslovou érou, krok', 'Guide through the industrial age, step')[i] + f' {n + 1}/{len(QUESTS)}.', 'instructions': {str(j): t for j, t in enumerate(q[2 + i])}} for n, q in enumerate(QUESTS)}
        content.update({P + q[0]: {'title': q[1 + i], 'description': ('Domov a okolí: plní se nezávisle na průmyslové éře.', 'Home and surroundings: independent of the industrial age.')[i], 'instructions': {str(j): t for j, t in enumerate(q[3 + i])}} for q in HOME_QUESTS})
        save(f'words_{lang}.json', {'types': names, 'typeuses': uses, 'sentences': {'category': {TAB: ('Průmyslová éra', 'Industrial Age')[i], CRAFTTAB: ('Řemesla', 'Crafts')[i], HEMPTAB: ('Konopí', 'Hemp')[i]}, 'npcs': {'pipliz': {k: v[1 + i] for k, v in NPCS.items()}},
             P: {k[0]: {'name': k[1 + i], 'description': k[3 + i]} for k in SCIENCE}, 'ambrystrain': {'anyground': ('Roste v každém biomu, i na písku a sněhu', 'Grows in every biome, even on sand and snow')[i], 'menu': ('Odrůdy konopí', 'Hemp Strains')[i], 'menuhelp': ('Pole s vlastní odrůdou, procenty THC a dobou růstu.', 'Fields with their own strain, THC content and growing time.')[i],
                 **{k: f'{s[0]}\n{strength(s, i)}' for k, s in STRAINS.items()}, **{k + 'help': (f'{s[9]} THC {number(s[1], 0)} %, CBD {number(s[2], 0)} %. Zralé za {s[3]} hodin.', f'{s[10]} THC {number(s[1], 1)}%, CBD {number(s[2], 1)}%. Ripe in {s[3]} hours.')[i] for k, s in STRAINS.items()}}, 'ambryscreen': {k.replace('.', '_'): v[i] for k, v in SCREEN.items()}, 'popup': {'inventory': {'quests': {'content': content}}}}})
    print('models', sizes); print(len(types), 'types', len(blocks), 'rotatable', len(science), 'researches', sum(map(len, RECIPES.values())), 'recipes', len(sell), 'offers')


if __name__ == '__main__':
    main()
