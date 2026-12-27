import os,sys,tempfile; from pathlib import Path; from drafttour import model,bake; import numpy as np
m=model.load(Path('projects/_starter/plan.yaml'),Path('projects/_starter')); out=Path(sys.argv[1]).absolute(); out.mkdir(parents=True,exist_ok=True); os.environ['BAKE_KEEP']=str(out)
print('made by',bake.maker())
with tempfile.TemporaryDirectory() as d: bake.floor_light(m.floors[0],m.floors,Path(d),True,64)
def small(a): a=a.reshape(-1,3) if a.ndim!=3 or a.shape[0]<256 else a; return (a[:len(a)//30*30].reshape(-1,30,3).mean(1) if a.ndim==2 else a.reshape(64,a.shape[0]//64,64,a.shape[1]//64,3).mean((1,3))).astype('f4')
got={n:small(np.load(out/f'{n}.npy')) for n in ('atlas','floor','ceil','small')}
if len(sys.argv)>3: np.savez_compressed(sys.argv[2],**{k:v.astype('f2') for k,v in got.items()})
else:
    ref=np.load(sys.argv[2]); bad=False
    for k,b in got.items():
        a=ref[k].astype('f4'); assert a.shape==b.shape,(k,a.shape,b.shape); on=a.mean(-1)>1e-3; ratio=b.mean()/a.mean(); d=np.abs(a-b).mean(-1)[on]/(a.mean(-1)[on]+.02)
        print(f'{k:6} brightness {ratio:.4f} of Blender, typical difference {np.median(d):.4f}, 95% within {np.percentile(d,95):.4f}'); bad|=abs(ratio-1)>.02
    sys.exit(int(bad))
