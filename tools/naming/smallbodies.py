import csv, re, glob, sys, pickle
A=sys.argv[1]
fs={r['name']:r for r in csv.DictReader(open(A+'/functions.csv'))}
tgt={n for n,f in fs.items() if (n.startswith('func_') or '__method_' in n or '__vfunc_' in n)}
bodies={}; cur=None
for f in glob.glob(A+'/*.s'):
    for l in open(f):
        if l.startswith('glabel '):
            cur=l[7:].strip(); bodies[cur]=[] if cur in tgt else None; continue
        if cur and bodies.get(cur) is not None:
            m=re.match(r'^/\* \S+ .{31}\*/  (.*)$',l)
            if m and not m.group(1).startswith('.byte'): bodies[cur].append(m.group(1).split(';')[0].strip())
            elif re.match(r'^loc_\w+:',l): bodies[cur].append(l.strip())
pickle.dump(bodies,open(sys.argv[2],'wb'))
