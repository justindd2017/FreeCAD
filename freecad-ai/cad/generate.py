"""Generate verified instruction/code pairs and native CAD documents."""

def sample(rng,kind):
    h=rng.randint(3,35)
    if kind in ('box','bored_plate'):
        p=dict(length=rng.randint(24,100),width=rng.randint(20,80),height=h)
        if kind=='bored_plate': p['radius']=rng.randint(2,min(p['length'],p['width'])//3)
    else: p=dict(radius=rng.randint(3,35),height=h)
    return dict(kind=kind,parameters=p)

def standalone(r):
    import inspect
    from recipes import build
    return 'import math\nimport FreeCAD as App\nimport Part\nimport Sketcher\n\n'+inspect.getsource(build)+'\nrecipe = '+repr(r)+'\ndoc = App.newDocument("Design")\nresult = build(doc, recipe)\n'

def main():
    # Bind CLI and standard-library names in function scope, not FreeCAD globals.
    import argparse
    import json
    import random
    import hashlib
    from pathlib import Path
    ap=argparse.ArgumentParser(); ap.add_argument('--count',type=int,default=100); ap.add_argument('--seed',type=int,default=42); ap.add_argument('--output',type=Path,required=True); ap.add_argument('--no-models',action='store_true'); a=ap.parse_args()
    if a.count <= 0: ap.error("--count must be positive")
    import FreeCAD as App
    from recipes import build, validate, FAMILIES
    out=a.output.resolve(); out.mkdir(parents=True,exist_ok=True); (out/'models').mkdir(exist_ok=True)
    rng=random.Random(a.seed); seen=set(); passed=failed=0
    with (out/'train.jsonl').open('w') as train,(out/'eval.jsonl').open('w') as ev,(out/'failures.jsonl').open('w') as fail:
        for i in range(a.count):
            r=sample(rng,FAMILIES[i%len(FAMILIES)]); key=hashlib.sha256(json.dumps(r,sort_keys=True).encode()).hexdigest()[:16]
            if key in seen: continue
            seen.add(key); d=App.newDocument('Example')
            try:
                o=build(d,r); m=validate(d,o,r)
                if not m['pass']: raise ValueError(str(m))
                # Check height edit and restore, validating the parametric result after both recomputes.
                target=d.getObject('Stock') if r['kind']=='bored_plate' else o
                prop='Length' if r['kind']=='round_pad' else 'Height'
                p2=dict(r['parameters']); p2['height']+=2
                setattr(target,prop,p2['height']); d.recompute()
                edited=validate(d,o,dict(kind=r['kind'],parameters=p2))
                if not edited['pass']: raise ValueError(f'Edit validation failed: {edited}')
                setattr(target,prop,r['parameters']['height']); d.recompute()
                restored=validate(d,o,r)
                if not restored['pass']: raise ValueError(f'Restore validation failed: {restored}')
                if not a.no_models: d.saveAs(str(out/'models'/f'{key}.FCStd'))
                instruction=f"Create an editable FreeCAD {r['kind'].replace('_',' ')} in millimeters with {json.dumps(r['parameters'])}. Return an executable Python macro with native parametric features."
                item={'id':key,'family':r['kind'],'recipe':r,'checks':m,'messages':[{'role':'user','content':instruction},{'role':'assistant','content':standalone(r)}]}
                # Small deterministic holdout by recipe hash; not a family-independent benchmark.
                (ev if int(key,16)%5==0 else train).write(json.dumps(item)+'\n'); passed+=1
            except Exception as exc:
                fail.write(json.dumps({'id':key,'recipe':r,'error':repr(exc)})+'\n'); failed+=1
            finally: App.closeDocument(d.Name)
    print(json.dumps({'passed':passed,'failed':failed,'duplicates':a.count-passed-failed,'output':str(out)}))
    if not passed or failed: raise SystemExit(1)
if __name__=='__main__': main()
