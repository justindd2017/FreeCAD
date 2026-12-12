"""Frozen independent CAD benchmark suite v1. Not a source of training data.

All dimensions are millimetres. Validation uses independently constructed
Part shapes and native feature/constraint checks. No candidate code is
executed by this module; use suite.py and the existing isolated runner.
"""
TASKS = {
    "rectangular_recess_v1": {
        "base": ["rect", 0, 0, 63, 37], "height": 11,
        "features": [("Pocket", ["rect", 9, 7, 22, 13], 4)],
        "request": "Create a 63 x 37 x 11 mm rectangular plate from (0,0) to (63,37). "
                   "Cut a rectangular blind recess from (9,7) to (31,20), 4 mm deep from the top."
    },
    "unequal_holes_v1": {
        "base": ["circle", 0, 0, 28], "height": 9,
        "features": [("Pocket", ["circles", [-11, 4, 2.75], [12, -6, 4.25]], "through")],
        "request": "Create a circular disk centered at the origin, diameter 56 mm and thickness 9 mm. "
                   "Cut two through holes with one cutting sketch: diameter 5.5 mm at (-11,4) "
                   "and diameter 8.5 mm at (12,-6)."
    },
    "mixed_depth_v1": {
        "base": ["rect", 0, 0, 61, 43], "height": 13,
        "features": [("Pocket", ["circle", 13, 17, 3.5], "through"),
                     ("Pocket", ["circle", 43, 28, 5.5], 6)],
        "request": "Create a rectangular plate 61 x 43 x 13 mm starting at (0,0). "
                   "First cut a diameter 7 mm through hole centered at (13,17), then a diameter "
                   "11 mm blind hole centered at (43,28), 6 mm deep from the top. Use two distinct pockets."
    },
    "stepped_boss_v1": {
        "base": ["circle", 0, 0, 24], "height": 8,
        "features": [("Pad", ["circle", 0, 0, 12], 7)],
        "request": "Create a two-step concentric solid centered at the origin: a diameter 48 mm "
                   "base pad 8 mm high, and a diameter 24 mm boss padded another 7 mm above it. "
                   "Use two native Pad features with separate sketches."
    },
    "keyed_ring_v1": {
        "base": ["circles", [0, 0, 23], [0, 0, 10]], "height": 12,
        "features": [("Pocket", ["rect", 8, -3, 6, 6], "through")],
        "request": "Create an annular ring centered at the origin, outer diameter 46 mm, "
                   "inner diameter 20 mm, thickness 12 mm. Pad the two concentric circles in one "
                   "sketch. Cut a rectangular keyway through the full thickness from (8,-3) "
                   "to (14,3), opening into the central bore."
    },
}
SUFFIX = (" Use exactly one native Part Design Body. Start with a fully constrained "
          "sketch on XY and a Pad. Each additional Pad or Pocket must use a separate fully "
          "constrained sketch on the appropriate top plane. Keep the added/cut feature "
          "positions and depths correct if the initial Pad height increases by 2 mm. "
          "Recompute, leave exactly one document open, and return standalone executable "
          "headless FreeCAD Python with explicit imports. Do not use Gui, access files "
          "or the network, or save the model yourself.")


def prompt(task):
    return TASKS[task]["request"] + SUFFIX


def sketch_lines(shape, name):
    """Trusted reference construction. Never use these solutions for training."""
    lines = []
    if shape[0] == "rect":
        x,y,l,w = shape[1:]
        points = [(x,y),(x+l,y),(x+l,y+w),(x,y+w)]
        lines += [f"points = {points!r}",
                  "for i,(x,y) in enumerate(points):",
                  "    u,v=points[(i+1)%4]",
                  f"    {name}.addGeometry(Part.LineSegment(App.Vector(x,y,0),App.Vector(u,v,0)),False)",
                  "for i in range(4):",
                  f'    {name}.addConstraint(Sketcher.Constraint("Coincident",i,2,(i+1)%4,1))',
                  f'    {name}.addConstraint(Sketcher.Constraint("Horizontal" if i%2==0 else "Vertical",i))']
        if x==0 and y==0:
            lines.append(f'{name}.addConstraint(Sketcher.Constraint("Coincident",0,1,-1,1))')
        else:
            # All frozen non-origin rectangles have nonzero X and Y.
            lines.extend([f'{name}.addConstraint(Sketcher.Constraint("DistanceX",0,1,{float(x)}))',
                          f'{name}.addConstraint(Sketcher.Constraint("DistanceY",0,1,{float(y)}))'])
        lines += [f'{name}.addConstraint(Sketcher.Constraint("Distance",0,{float(l)}))',
                  f'{name}.addConstraint(Sketcher.Constraint("Distance",1,{float(w)}))']
    else:
        circles = [shape[1:]] if shape[0]=="circle" else shape[1:]
        for i,(x,y,r) in enumerate(circles):
            lines.append(f'{name}.addGeometry(Part.Circle(App.Vector({x},{y},0),App.Vector(0,0,1),{r}),False)')
            if x==0 and y==0:
                lines.append(f'{name}.addConstraint(Sketcher.Constraint("Coincident",{i},3,-1,1))')
            else:
                lines.extend([f'{name}.addConstraint(Sketcher.Constraint("DistanceX",{i},3,{float(x)}))',
                              f'{name}.addConstraint(Sketcher.Constraint("DistanceY",{i},3,{float(y)}))'])
            lines.append(f'{name}.addConstraint(Sketcher.Constraint("Diameter",{i},{float(2*r)}))')
    return lines


def reference_code(task):
    spec=TASKS[task]
    lines=["import FreeCAD as App","import Part","import Sketcher",
           'doc=App.newDocument("Reference")','body=doc.addObject("PartDesign::Body","Body")',
           'profile=body.newObject("Sketcher::SketchObject","Profile")']
    lines+=sketch_lines(spec["base"],"profile")
    lines+=["doc.recompute()", 'pad=body.newObject("PartDesign::Pad","Pad")',
            "pad.Profile=profile",f"pad.Length={spec['height']}","doc.recompute()"]
    top="Pad.Length"
    for i,(kind,shape,depth) in enumerate(spec["features"],1):
        lines += [f'sketch=body.newObject("Sketcher::SketchObject","Profile{i}")',
                  f'sketch.setExpression("Placement.Base.z",{top!r})']
        lines += sketch_lines(shape,"sketch")
        lines += ["doc.recompute()",f'feature=body.newObject("PartDesign::{kind}","Feature{i}")',
                  "feature.Profile=sketch"]
        if depth=="through":
            lines.append("feature.Type=1")
        else:
            lines.append(f"feature.Length={depth}")
        lines.append("doc.recompute()")
        if kind=="Pad":
            top+=f" + Feature{i}.Length"
    return "\n".join(lines)+"\n"


def target_shape(task,height):
    import Part
    import FreeCAD as App
    spec=TASKS[task]

    def solid(profile,z,h):
        if profile[0]=="rect":
            x,y,l,w=profile[1:]
            return Part.makeBox(l,w,h,App.Vector(x,y,z))
        if profile[0]=="circle":
            x,y,r=profile[1:]
            return Part.makeCylinder(r,h,App.Vector(x,y,z))
        circles=profile[1:]
        shapes=[Part.makeCylinder(r,h,App.Vector(x,y,z)) for x,y,r in circles]
        if all(c[:2]==circles[0][:2] for c in circles) and len(circles)==2:
            return shapes[0].cut(shapes[1])
        result=shapes[0]
        for other in shapes[1:]:
            result=result.fuse(other)
        return result

    result=solid(spec["base"],0,height)
    top=height
    for kind,profile,depth in spec["features"]:
        if kind=="Pad":
            result=result.fuse(solid(profile,top,depth))
            top+=depth
        else:
            cut_depth=top if depth=="through" else depth
            result=result.cut(solid(profile,top-cut_depth,cut_depth))
    return result.removeSplitter()


def validate(doc,task):
    import math
    spec=TASKS[task]
    checks={}
    result={"task":task,"checks":checks}
    def healthy():
        return not any(str(s) in ("Invalid","Error") for o in doc.Objects for s in o.State)
    def compare(shape,height):
        expected=target_shape(task,height)
        if shape.isNull():
            return {"valid_solid":False,"bounds":False,"volume":False,"exact_geometry":False}, {}
        actual_bounds=shape.BoundBox
        target_bounds=expected.BoundBox
        names=("XMin","XMax","YMin","YMax","ZMin","ZMax")
        close=lambda a,b: math.isclose(a,b,rel_tol=1e-7,abs_tol=1e-5)
        good=shape.isValid() and len(shape.Solids)==1
        diff=shape.cut(expected).Volume+expected.cut(shape).Volume if good else None
        return {"valid_solid":bool(good),
                "bounds":all(close(getattr(actual_bounds,n),getattr(target_bounds,n)) for n in names),
                "volume":close(shape.Volume,expected.Volume),
                "exact_geometry":diff is not None and diff<0.001}, {
                    "volume_mm3":shape.Volume,"expected_volume_mm3":expected.Volume,
                    "symmetric_difference_mm3":diff,
                    "bounds_mm":[actual_bounds.XLength,actual_bounds.YLength,actual_bounds.ZLength]}
    doc.recompute()
    checks["recompute"]=healthy()
    bodies=[o for o in doc.Objects if o.TypeId=="PartDesign::Body"]
    checks["single_body"]=len(bodies)==1
    if len(bodies)!=1:
        result["pass"]=False
        return result
    body=bodies[0]
    features=[o for o in body.Group if o.TypeId in ("PartDesign::Pad","PartDesign::Pocket")]
    kinds=["PartDesign::Pad"]+["PartDesign::"+f[0] for f in spec["features"]]
    checks["native_feature_sequence"]=[o.TypeId for o in features]==kinds and body.Tip==features[-1]
    sketches=[o for o in body.Group if o.TypeId=="Sketcher::SketchObject"]
    checks["fully_constrained_sketches"]=len(sketches)==len(kinds) and all(s.FullyConstrained for s in sketches)
    profiles=[]
    for feature in features:
        profile=feature.Profile
        if isinstance(profile,(tuple,list)):
            profile=profile[0] if profile else None
        profiles.append(profile.Name if profile else None)
    checks["separate_feature_profiles"]=len(profiles)==len(kinds) and None not in profiles and len(set(profiles))==len(kinds)
    height=spec["height"]
    pad=features[0] if features and features[0].TypeId=="PartDesign::Pad" else None
    checks["base_pad_height"]=pad is not None and abs(pad.Length.Value-height)<1e-5
    geo,measurements=compare(body.Shape,height)
    checks.update(geo)
    result["measurements"]=measurements
    checks["parametric_edit"]=False
    checks["restored_geometry"]=False
    if pad is not None and all(geo.values()) and checks["base_pad_height"]:
        original=pad.Length.Value
        try:
            pad.Length=height+2
            doc.recompute()
            edited,measure=compare(body.Shape,height+2)
            checks["parametric_edit"]=healthy() and all(edited.values())
            result["edited_measurements"]=measure
        except Exception as exc:
            result["edit_error"]=repr(exc)
        finally:
            pad.Length=original
            doc.recompute()
        restored,_=compare(body.Shape,height)
        checks["restored_geometry"]=healthy() and all(restored.values())
    result["pass"]=all(checks.values())
    return result


def main():
    import argparse
    import json
    # Import under a stable name before FreeCAD modifies __main__.
    import suite_cases as lib
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task",choices=tuple(lib.TASKS))
    parser.add_argument("file")
    args=parser.parse_args()
    import FreeCAD as App
    doc=App.openDocument(args.file)
    try:
        result=lib.validate(doc,args.task)
        print(json.dumps(result,indent=2))
        return 0 if result["pass"] else 1
    finally:
        App.closeDocument(doc.Name)


if __name__=="__main__":
    raise SystemExit(main())
