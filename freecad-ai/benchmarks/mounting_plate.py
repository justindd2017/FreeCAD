"""Independent mounting-plate benchmark; never executes LLM-generated code.

Use the source-built FreeCAD Python environment. Only open trusted FCStd files.
"""
def main():
    import argparse
    import json
    import math
    from pathlib import Path

    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    ref = commands.add_parser("reference", help="Build and validate the trusted control")
    ref.add_argument("--output", type=Path, required=True)
    check = commands.add_parser("check", help="Validate an existing trusted FCStd")
    check.add_argument("file", type=Path)
    args = parser.parse_args()

    import FreeCAD as App
    import Part
    import Sketcher

    def reference(doc):
        body = doc.addObject("PartDesign::Body", "Body")
        sketch = body.newObject("Sketcher::SketchObject", "PlateProfile")
        points = [(0, 0), (80, 0), (80, 40), (0, 40)]
        for i, p in enumerate(points):
            q = points[(i + 1) % 4]
            sketch.addGeometry(Part.LineSegment(App.Vector(*p, 0), App.Vector(*q, 0)), False)
        for i in range(4):
            sketch.addConstraint(Sketcher.Constraint("Coincident", i, 2, (i+1)%4, 1))
            sketch.addConstraint(Sketcher.Constraint("Horizontal" if i%2 == 0 else "Vertical", i))
        sketch.addConstraint(Sketcher.Constraint("Coincident", 0, 1, -1, 1))
        sketch.addConstraint(Sketcher.Constraint("Distance", 0, 80.0))
        sketch.addConstraint(Sketcher.Constraint("Distance", 1, 40.0))
        doc.recompute()
        pad = body.newObject("PartDesign::Pad", "Pad")
        pad.Profile = sketch
        pad.Length = 5
        doc.recompute()
        holes = body.newObject("Sketcher::SketchObject", "HoleProfile")
        holes.setExpression("Placement.Base.z", "Pad.Length")
        for i, (x, y) in enumerate(((8,8),(72,8),(8,32),(72,32))):
            holes.addGeometry(Part.Circle(App.Vector(x,y,0), App.Vector(0,0,1), 2.5), False)
            holes.addConstraint(Sketcher.Constraint("DistanceX", i, 3, float(x)))
            holes.addConstraint(Sketcher.Constraint("DistanceY", i, 3, float(y)))
            holes.addConstraint(Sketcher.Constraint("Diameter", i, 5.0))
        doc.recompute()
        pocket = body.newObject("PartDesign::Pocket", "Pocket")
        pocket.Profile = holes
        pocket.Type = 1  # Through all
        doc.recompute()

    def errors(doc):
        return [o.Name for o in doc.Objects
                if any(str(s) in ("Invalid", "Error") for s in o.State)]

    def expected(origin, height):
        shape = Part.makeBox(80, 40, height, origin)
        for x,y in ((8,8),(72,8),(8,32),(72,32)):
            shape = shape.cut(Part.makeCylinder(2.5, height,
                              origin + App.Vector(x,y,0)))
        return shape

    def shape_checks(shape, height):
        if shape.isNull():
            return dict(non_null=False), {}
        b = shape.BoundBox
        origin = App.Vector(b.XMin,b.YMin,b.ZMin)
        target = expected(origin, height)
        # Both directions detect misplaced holes even when total volume matches.
        diff = shape.cut(target).Volume + target.cut(shape).Volume
        target_volume = (80*40-4*math.pi*2.5**2)*height
        bounds = [b.XLength,b.YLength,b.ZLength]
        close = lambda a,b: math.isclose(a,b,rel_tol=1e-6,abs_tol=1e-4)
        return dict(valid=bool(shape.isValid()), one_solid=len(shape.Solids)==1,
                    bounds=all(close(a,b) for a,b in zip(bounds,[80,40,height])),
                    volume=close(shape.Volume,target_volume),
                    exact_geometry=diff < 0.01), dict(bounds_mm=bounds,
                    volume_mm3=shape.Volume, symmetric_difference_mm3=diff)

    def validate(doc):
        doc.recompute()
        result = {"task":"mounting_plate_v1", "checks":{}, "measurements":{}}
        checks = result["checks"]
        checks["recompute"] = not errors(doc)
        bodies = [o for o in doc.Objects if o.TypeId == "PartDesign::Body"]
        checks["single_body"] = len(bodies)==1
        if len(bodies)==1:
            body = bodies[0]
            pads = [o for o in body.Group if o.TypeId=="PartDesign::Pad"]
            pockets = [o for o in body.Group if o.TypeId=="PartDesign::Pocket"]
            checks["native_pad_and_pocket"] = bool(pads and pockets and body.Tip in pockets)
            if len(pads)==1:
                pad = pads[0]
                profile = pad.Profile
                if isinstance(profile,(tuple,list)):
                    profile = profile[0] if profile else None
                checks["fully_constrained_rectangle"] = bool(
                    profile and profile.TypeId=="Sketcher::SketchObject"
                    and profile.FullyConstrained and profile.GeometryCount==4
                    and all(isinstance(g,Part.LineSegment) for g in profile.Geometry))
                checks["pad_thickness"] = abs(pad.Length.Value-5)<1e-5
            else:
                pad = None
                checks["fully_constrained_rectangle"] = False
                checks["pad_thickness"] = False
            geo, measurements = shape_checks(body.Shape,5)
            checks.update(geo)
            result["measurements"] = measurements
            checks["parametric_thickness_edit"] = False
            if pad is not None and checks["pad_thickness"] and all(geo.values()):
                original = pad.Length.Value
                try:
                    pad.Length = 7
                    doc.recompute()
                    edit_checks, edit_measurements = shape_checks(body.Shape,7)
                    checks["parametric_thickness_edit"] = not errors(doc) and all(edit_checks.values())
                    result["edited_measurements"] = edit_measurements
                except Exception as exc:
                    result["edit_error"] = str(exc)
                finally:
                    pad.Length = original
                    doc.recompute()
                restored, _ = shape_checks(body.Shape,5)
                checks["restored_geometry"] = not errors(doc) and all(restored.values())
        result["pass"] = all(checks.values())
        return result

    if args.command=="reference":
        output = args.output.resolve()
        if output.exists():
            parser.error("Reference output already exists; choose a new path")
        output.parent.mkdir(parents=True,exist_ok=True)
        doc = App.newDocument("BenchmarkPlate")
    else:
        doc = App.openDocument(str(args.file.resolve(strict=True)))
    try:
        if args.command=="reference":
            reference(doc)
        result = validate(doc)
        if args.command=="reference" and result["pass"]:
            doc.saveAs(str(output))
        print(json.dumps(result,indent=2))
        return 0 if result["pass"] else 1
    finally:
        App.closeDocument(doc.Name)


if __name__ == "__main__":
    raise SystemExit(main())
