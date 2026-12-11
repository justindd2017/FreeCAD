"""Generate short, independently checked native PartDesign training examples.

No benchmark prompts, solutions, or candidate logs are consumed. Training
families are deliberately different from the four-hole mounting-plate task.
"""
import hashlib
import json
import random

V1_FAMILIES = ("rectangular_pad", "annular_pad", "circular_blind_pocket")
POCKET_FAMILIES = ("rectangular_offset_through", "rectangular_pair_through",
                   "circular_three_through")
FAMILIES = V1_FAMILIES + POCKET_FAMILIES
RECTANGULAR_FAMILIES = ("rectangular_pad", "rectangular_offset_through",
                        "rectangular_pair_through")
CURRICULA = {"v1": V1_FAMILIES, "pockets": POCKET_FAMILIES, "all": FAMILIES}
IMPORTS = "import FreeCAD as App\nimport Part\nimport Sketcher\n\n"


def sample(rng, family):
    h = rng.randint(8, 35)
    if family == "rectangular_pad":
        return {"length":rng.randint(23, 95), "width":rng.randint(15, 65),
                "height":h}
    if family in ("rectangular_offset_through", "rectangular_pair_through"):
        length, width = rng.randint(30, 100), rng.randint(20, 70)
        hole = rng.randint(2, 4)
        y = rng.randint(hole+3, width-hole-3)
        if family == "rectangular_offset_through":
            centers = [[rng.randint(hole+3, length-hole-3), y]]
        else:
            x = rng.randint(hole+3, length//3)
            centers = [[x,y], [length-x,y]]
        return {"length":length,"width":width,"height":h,
                "hole_radius":hole,"centers":centers}
    if family == "circular_three_through":
        r = rng.randint(18, 45)
        offset = rng.randint(6, r//3)
        hole = rng.randint(2, 4)
        return {"radius":r,"height":h,"hole_radius":hole,
                "centers":[[offset,offset],[-offset,offset],[offset,-offset]]}
    if family not in V1_FAMILIES:
        raise ValueError("Unknown family")
    r = rng.randint(10, 40)
    inner = rng.randint(2, r-3)
    p = {"radius":r, "inner":inner, "height":h}
    if family == "circular_blind_pocket":
        p["depth"] = rng.randint(2,h-2)
    return p


def render(family, p):
    """The returned standalone macro is exactly what is executed for validation."""
    if family not in FAMILIES:
        raise ValueError("Unknown family")
    lines = [IMPORTS.rstrip(), "", 'doc = App.newDocument("Design")',
             'body = doc.addObject("PartDesign::Body", "Body")',
             'profile = body.newObject("Sketcher::SketchObject", "Profile")']
    if family in RECTANGULAR_FAMILIES:
        lines += [
            f"length, width = {p['length']}, {p['width']}",
            "points = [(0, 0), (length, 0), (length, width), (0, width)]",
            "for i, (x, y) in enumerate(points):",
            "    u, v = points[(i + 1) % 4]",
            "    profile.addGeometry(Part.LineSegment(App.Vector(x,y,0), App.Vector(u,v,0)), False)",
            "for i in range(4):",
            '    profile.addConstraint(Sketcher.Constraint("Coincident", i, 2, (i+1)%4, 1))',
            '    profile.addConstraint(Sketcher.Constraint("Horizontal" if i%2==0 else "Vertical", i))',
            'profile.addConstraint(Sketcher.Constraint("Coincident", 0, 1, -1, 1))',
            'profile.addConstraint(Sketcher.Constraint("Distance", 0, float(length)))',
            'profile.addConstraint(Sketcher.Constraint("Distance", 1, float(width)))']
    else:
        radii = [p["radius"],p["inner"]] if family == "annular_pad" else [p["radius"]]
        lines += [f"for i, radius in enumerate({radii!r}):",
                  "    profile.addGeometry(Part.Circle(App.Vector(0,0,0), App.Vector(0,0,1), radius), False)",
                  '    profile.addConstraint(Sketcher.Constraint("Coincident", i, 3, -1, 1))',
                  '    profile.addConstraint(Sketcher.Constraint("Radius", i, float(radius)))']
    lines += ["doc.recompute()", 'pad = body.newObject("PartDesign::Pad", "Pad")',
              "pad.Profile = profile", f"pad.Length = {p['height']}", "doc.recompute()"]
    if family == "circular_blind_pocket":
        lines += ['cut = body.newObject("Sketcher::SketchObject", "CutProfile")',
                  'cut.setExpression("Placement.Base.z", "Pad.Length")',
                  f"cut.addGeometry(Part.Circle(App.Vector(0,0,0), App.Vector(0,0,1), {p['inner']}), False)",
                  'cut.addConstraint(Sketcher.Constraint("Coincident", 0, 3, -1, 1))',
                  f'cut.addConstraint(Sketcher.Constraint("Radius", 0, {float(p["inner"])}))',
                  "doc.recompute()", 'pocket = body.newObject("PartDesign::Pocket", "Pocket")',
                  "pocket.Profile = cut", f"pocket.Length = {p['depth']}",
                  "doc.recompute()"]
    elif family in POCKET_FAMILIES:
        lines += ['cut = body.newObject("Sketcher::SketchObject", "CutProfile")',
                  'cut.setExpression("Placement.Base.z", "Pad.Length")',
                  f"centers = {p['centers']!r}",
                  f"radius = {p['hole_radius']}",
                  "for i, (x,y) in enumerate(centers):",
                  "    cut.addGeometry(Part.Circle(App.Vector(x,y,0), App.Vector(0,0,1), radius), False)",
                  '    cut.addConstraint(Sketcher.Constraint("DistanceX", i, 3, float(x)))',
                  '    cut.addConstraint(Sketcher.Constraint("DistanceY", i, 3, float(y)))',
                  '    cut.addConstraint(Sketcher.Constraint("Diameter", i, float(2*radius)))',
                  "doc.recompute()", 'pocket = body.newObject("PartDesign::Pocket", "Pocket")',
                  "pocket.Profile = cut", "pocket.Type = 1  # Through all",
                  "doc.recompute()"]
    return "\n".join(lines)+"\n"


def instruction(family,p):
    if family == "rectangular_pad":
        task = f"Create a rectangular {p['length']} by {p['width']} mm pad, {p['height']} mm thick."
    elif family == "annular_pad":
        task = (f"Create an annular spacer with outer radius {p['radius']} mm, "
                f"inner radius {p['inner']} mm and height {p['height']} mm.")
    elif family in POCKET_FAMILIES:
        if family in RECTANGULAR_FAMILIES:
            task = (f"Make a rectangular {p['length']} by {p['width']} mm plate, "
                    f"{p['height']} mm thick, with its lower left corner at (0,0). ")
        else:
            task = (f"Make a circular plate of radius {p['radius']} mm and height "
                    f"{p['height']} mm, centered at the origin. ")
        centers = ", ".join(f"({x},{y})" for x,y in p["centers"])
        task += (f"Cut {len(p['centers'])} through hole(s), each diameter "
                 f"{2*p['hole_radius']} mm, centered at {centers} in the XY plane. "
                 "Use a separate constrained cutting sketch and through-all Pocket. "
                 "The holes must remain through holes after a thickness edit.")
    else:
        task = (f"Create a circular pad of radius {p['radius']} mm and height "
                f"{p['height']} mm with a concentric blind pocket of radius "
                f"{p['inner']} mm and depth {p['depth']} mm from the top. "
                "Keep the pocket at the top when the pad height is edited.")
    return task+" Use native Part Design features and fully constrained sketches. Return standalone headless FreeCAD Python."


def repair_prompt(family,p):
    # Synthetic, narrow API errors rather than held-out benchmark answers.
    wrong = {
        "rectangular_pad": 'from FreeCAD import Document\n' 'doc = Document("Design")',
        "annular_pad": 'sketch = doc.addObject("Sketcher::SketchObject", "Profile")\n'
                       'sketch.Support = [(body, "Face1")]',
        "circular_blind_pocket": 'pocket = body.newObject("PartDesign::Pocket", "Pocket")\n'
                                 'pocket.Profile = base_profile',
        "rectangular_offset_through": 'pocket.Profile = profile\n'
                                      'pocket.Length = 1',
        "rectangular_pair_through": 'cut.addGeometry(Part.Circle(App.Vector(x,y,0), '
                                    'App.Vector(0,0,1), diameter), False)',
        "circular_three_through": 'cut.Placement.Base.z = 5\n'
                                  'pocket.Length = 5',
    }[family]
    return ("Repair this incomplete or incorrect FreeCAD code pattern:\n"
            +wrong+"\n"+instruction(family,p))


def key_for(family,p):
    return hashlib.sha256(json.dumps([family,p],sort_keys=True).encode()).hexdigest()[:20]


def split(key):
    return "eval" if int(key,16)%5==0 else "train"


def validate(doc,family,p):
    import math
    import FreeCAD as App
    import Part
    doc.recompute()
    body=doc.getObject("Body")
    pad=doc.getObject("Pad")
    h=p["height"]
    if family in RECTANGULAR_FAMILIES:
        target=Part.makeBox(p["length"],p["width"],h)
    else:
        target=Part.makeCylinder(p["radius"],h)
        if family=="annular_pad":
            target=target.cut(Part.makeCylinder(p["inner"],h))
        elif family=="circular_blind_pocket":
            target=target.cut(Part.makeCylinder(p["inner"],p["depth"],
                                      App.Vector(0,0,h-p["depth"])))
    if family in POCKET_FAMILIES:
        for x,y in p["centers"]:
            target=target.cut(Part.makeCylinder(p["hole_radius"],h,App.Vector(x,y,0)))
    has_pocket = family=="circular_blind_pocket" or family in POCKET_FAMILIES
    shape=body.Shape
    if shape.isNull():
        raise ValueError("Empty body")
    difference=shape.cut(target).Volume+target.cut(shape).Volume
    sketches=[o for o in body.Group if o.TypeId=="Sketcher::SketchObject"]
    checks={
        "valid":bool(shape.isValid()) and len(shape.Solids)==1,
        "native_features":pad.TypeId=="PartDesign::Pad" and
            body.Tip.TypeId==("PartDesign::Pocket" if has_pocket else "PartDesign::Pad"),
        "fully_constrained":len(sketches)==(2 if has_pocket else 1)
                            and all(o.FullyConstrained for o in sketches),
        "volume":math.isclose(shape.Volume,target.Volume,rel_tol=1e-7,abs_tol=1e-5),
        "geometry":difference<0.001,
        "recompute":not any(str(state) in ("Invalid","Error") for o in doc.Objects for state in o.State),
    }
    if family in POCKET_FAMILIES:
        cut=doc.getObject("CutProfile")
        checks["hole_contours"]=cut.GeometryCount==len(p["centers"])
        checks["through_all"]=str(body.Tip.Type).lower().replace(" ","")=="throughall"
    if not all(checks.values()):
        raise ValueError(str(checks))
    return {"checks":checks,"volume_mm3":shape.Volume,"difference_mm3":difference}


def main():
    import argparse
    import hashlib
    import json
    import random
    from pathlib import Path
    # Capture helper functions locally: FreeCAD initialization may alter globals
    # in __main__. Import this module under its real name before FreeCAD.
    import native_training as lib
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count",type=int,default=300)
    parser.add_argument("--curriculum",choices=tuple(lib.CURRICULA),default="v1")
    parser.add_argument("--seed",type=int,default=2026)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--save-models",action="store_true")
    args=parser.parse_args()
    if args.count<15:
        parser.error("Use at least 15 distinct designs")
    out=args.output.resolve()
    out.mkdir(parents=True,exist_ok=False)
    if args.save_models:
        (out/"models").mkdir()
    import FreeCAD as App
    rng=random.Random(args.seed)
    families=lib.CURRICULA[args.curriculum]
    seen=set()
    counts={"train":0,"eval":0,"failed":0,"designs":0}
    with (out/"train.jsonl").open("w") as train, (out/"eval.jsonl").open("w") as ev, (out/"failures.jsonl").open("w") as fail:
        for i in range(args.count):
            family=families[i%len(families)]
            for attempt in range(1000):
                p=lib.sample(rng,family)
                key=lib.key_for(family,p)
                if key not in seen:
                    break
            else:
                raise RuntimeError("Unique design sampling exhausted")
            seen.add(key)
            before=set(App.listDocuments())
            try:
                code=lib.render(family,p)
                scope={"__name__":"__main__"}
                exec(compile(code,"trusted_recipe.py","exec"),scope,scope)
                doc=scope["doc"]
                initial=lib.validate(doc,family,p)
                doc.Pad.Length=p["height"]+2
                edited=lib.validate(doc,family,{**p,"height":p["height"]+2})
                doc.Pad.Length=p["height"]
                restored=lib.validate(doc,family,p)
                if args.save_models:
                    doc.saveAs(str(out/"models"/(key+".FCStd")))
                group=lib.split(key)
                stream=train if group=="train" else ev
                for mode,prompt in (("create",lib.instruction(family,p)),("repair",lib.repair_prompt(family,p))):
                    row={"id":key+"-"+mode,"design_id":key,"family":family,
                         "recipe":p,"mode":mode,"validation":{"initial":initial,"edited":edited,"restored":restored},
                         "messages":[{"role":"user","content":prompt},{"role":"assistant","content":code}]}
                    stream.write(json.dumps(row)+"\n")
                    counts[group]+=1
                counts["designs"]+=1
            except Exception as exc:
                fail.write(json.dumps({"id":key,"family":family,"recipe":p,"error":repr(exc)})+"\n")
                counts["failed"]+=1
            finally:
                for name in set(App.listDocuments())-before:
                    App.closeDocument(name)
    (out/"summary.json").write_text(json.dumps(counts,indent=2)+"\n")
    print(json.dumps(counts,indent=2))
    return 1 if counts["failed"] or not counts["train"] or not counts["eval"] else 0


if __name__=="__main__":
    raise SystemExit(main())
