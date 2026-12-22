"""Every item, research and text the era table mentions must exist. Run after render/erabuild.py."""
import json,glob,os,re,sys
g=os.environ['CS_GAME']+'/gamedata/baseconfig/'; e=os.environ['AMBRY_WORK']+'/render/era/'
L=lambda p: json.loads(re.sub(r',(\s*[}\]])',r'\1',open(p,encoding='utf-8-sig').read()))
base=set(L(g+'types.json'))
for f in glob.glob(g+'types_*.json'): base|=set(L(f))
base|={x['typeName'] if 'typeName' in x else x.get('name') for f in glob.glob(g+'generateblocks*.json') for x in L(f)}
base|={x['type'] for f in glob.glob(g+'recipes/*.json') for r in L(f) for x in r['results']}
own=set(L(e+'types.json'))|{x['typeName'] for x in L(e+'blocks.json')}; sci={s['key'] for s in L(g+'science.json')}; my=L(e+'science.json'); allsci=sci|{s['key'] for s in my}
bad=[]; made=set()
for f in glob.glob(e+'recipes/*.json'):
    for r in L(f):
        for x in r['requires']+r['results']:
            if x['type'] not in base|own|{'points'}: bad.append((r['name'],x['type']))
        made|={x['type'] for x in r['results']}
        if 'requiresScience' in r and r['requiresScience'] not in allsci: bad.append((r['name'],r['requiresScience']))
for s in my: bad+=[(s['key'],d) for d in s['dependencies'] if d not in allsci]+[(s['key'],i['type']) for i in s['itemRequirements'] if i['type'] not in base|own]
print('dangling',bad); print('never made',sorted(own-made)); w=[L(e+f'words_{q}.json') for q in('cs','en')]
print('untranslated',[k for k in own for x in w if k not in x['types']], [s['key'] for s in my for x in w if s['key'].split('.')[1] not in x['sentences']['ambry']])
sys.exit(bool(bad))
