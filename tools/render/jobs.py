# jobs.py SERVEROOT OUTROOT > jobs.json
# Lists one render job per converted model (OUTROOT = the folder written by tools/assets.py and
# tools/metasprites.py, inside SERVEROOT): every model and collision mesh, each vehicle assembled
# from its body parts (front and back), each terrain field with its placed objects and plants,
# and a map and an aerial view of each world. Character models are skipped.
import json, os, glob, re, sys
S, Z = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
def rel(p): return '/' + os.path.relpath(p, S).replace(os.sep, '/')
jobs = []
for root in ('models', 'collision'):
    for o in sorted(glob.glob(Z + f'/{root}/**/*.obj', recursive=True)):
        if '/Characters/' in o:
            continue
        plain = root == 'collision'
        m = o[:-4] + '.mtl'
        jobs.append({'out': o[:-4] + '_view.jpg', 'view': 'q', 'items': [{'obj': rel(o), 'mtl': None if plain or not os.path.exists(m) else rel(m), 'plain': plain, 'wire': plain}]})
for vd in sorted(glob.glob(Z + '/models/*/Vehicles/*/')):
    v = os.path.basename(vd.rstrip('/'))
    parts = [p for p in glob.glob(vd + '*.obj') if not re.search(r'\d$', os.path.basename(p)[:-4])
             and 'shadow' not in p.lower() and not os.path.basename(p).lower().startswith('armour')]
    if not any('chassis' in p for p in parts):
        continue
    items = [{'obj': rel(p), 'mtl': rel(p[:-4] + '.mtl')} for p in parts]
    for view in ('q', 'b'):
        jobs.append({'out': vd + f'{v}_assembled_{"front" if view == "q" else "back"}.jpg', 'view': view, 'items': items})
for wd in sorted(glob.glob(Z + '/terrain/*/')):
    w = os.path.basename(wd.rstrip('/'))
    fields = sorted(f for f in glob.glob(wd + '*.obj') if re.search(r'\d{4}\.obj$', f))
    allitems = []
    for f in fields:
        its = [{'obj': rel(f), 'mtl': rel(f[:-4] + '.mtl')}]
        for extra in ('_objects', '_veggies'):
            e = f[:-4] + extra + '.obj'
            if os.path.exists(e):
                its.append({'obj': rel(e), 'mtl': rel(wd + 'objects.mtl')})
        jobs.append({'out': f[:-4] + '_view.jpg', 'view': 'q', 'items': its, 'opts': {'aerial': True}})
        allitems += its[:2]
    jobs.append({'out': wd + f'{w}_overview_map.jpg', 'view': 't', 'items': [i for i in allitems if '_objects' not in i['obj']]})
    jobs.append({'out': wd + f'{w}_overview_aerial.jpg', 'view': 'q', 'items': allitems, 'opts': {'aerial': True}})
print(json.dumps(jobs))
