import sys,glob as G,os; sys.path.insert(0,'render'); import glb, numpy as np
J=os.environ['CS_GAME'] + "/gamedata/meshes/jobs/"
def comps(g):
    key={}; w=np.array([key.setdefault((b,)+tuple(np.round(p,4)),len(key)) for p,b in zip(g['pos'],g['joint'][:,0])])
    par=list(range(len(key)))
    def f(a):
        while par[a]!=a: par[a]=par[par[a]]; a=par[a]
        return a
    for t in g['idx']:
        a,b,c=(f(w[k]) for k in t); par[b]=a; par[f(c)]=a
    r=np.array([f(x) for x in w]); return [np.where(r==k)[0] for k in np.unique(r)]
if __name__=='__main__':
    for n in sys.argv[1:]:
        g=glb.read(J+n+'.glb'); print(n)
        for c in sorted(comps(g),key=lambda c:g['joint'][c[0],0]):
            p=g['pos'][c]; cols=sorted({tuple(x) for x in g['col'][c].round(2).tolist()})
            print(' ',g['bones'][g['joint'][c[0],0]],len(c),p.min(0).round(2).tolist(),p.max(0).round(2).tolist(),len(cols),cols[:3])
