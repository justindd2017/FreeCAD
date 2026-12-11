"""Trusted procedural recipes. Each returns an editable native feature tree."""
import math
import FreeCAD as App
import Part
import Sketcher

FAMILIES = ('box','cylinder','bored_plate','round_pad')

def build(doc, recipe):
    kind = recipe['kind']
    p = {k: float(v) for k,v in recipe['parameters'].items()}
    if any(not math.isfinite(v) or not 0 < v <= 1000 for v in p.values()):
        raise ValueError('Dimensions must be finite and in (0, 1000] mm')
    keys = {'box':{'length','width','height'}, 'cylinder':{'radius','height'}, 'bored_plate':{'length','width','height','radius'}, 'round_pad':{'radius','height'}}
    if kind not in keys or set(p) != keys[kind]:
        raise ValueError('Unknown recipe or invalid parameter names')
    if kind in ('box','bored_plate'):
        box = doc.addObject('Part::Box','Stock')
        box.Length=p['length']; box.Width=p['width']; box.Height=p['height']
        result=box
        if kind=='bored_plate':
            if 2*p['radius'] >= min(p['length'],p['width']): raise ValueError('Hole must fit inside plate')
            hole=doc.addObject('Part::Cylinder','Bore')
            hole.Radius=p['radius']; hole.setExpression('Height','Stock.Height + 2 mm')
            hole.setExpression('Placement.Base.x','Stock.Length / 2')
            hole.setExpression('Placement.Base.y','Stock.Width / 2')
            hole.setExpression('Placement.Base.z','-1 mm')
            result=doc.addObject('Part::Cut','Result'); result.Base=box; result.Tool=hole
    elif kind=='cylinder':
        result=doc.addObject('Part::Cylinder','Result'); result.Radius=p['radius']; result.Height=p['height']
    else:
        body=doc.addObject('PartDesign::Body','Body')
        sketch=doc.addObject('Sketcher::SketchObject','Profile'); body.addObject(sketch)
        sketch.addGeometry(Part.Circle(App.Vector(0,0,0),App.Vector(0,0,1),p['radius']),False)
        sketch.addConstraint(Sketcher.Constraint('Coincident',0,3,-1,1))
        sketch.addConstraint(Sketcher.Constraint('Radius',0,p['radius']))
        doc.recompute()
        result=body.newObject('PartDesign::Pad','Pad'); result.Profile=sketch; result.Length=p['height']
    doc.recompute()
    # Only GUI visibility is optional; geometry is independent of it.
    for obj in doc.Objects:
        if App.GuiUp and getattr(obj,'ViewObject',None):
            obj.ViewObject.Visibility = obj == result or (kind=='round_pad' and obj.Name=='Body')
    return result

def expected(recipe):
    p=recipe['parameters']; k=recipe['kind']; h=p['height']
    if k in ('box','bored_plate'):
        area=p['length']*p['width']-(math.pi*p['radius']**2 if k=='bored_plate' else 0)
        return area*h,[p['length'],p['width'],h]
    return math.pi*p['radius']**2*h,[2*p['radius'],2*p['radius'],h]

def measure(obj):
    s=obj.Shape; b=s.BoundBox
    return {'name':obj.Name,'type':obj.TypeId,'valid':not s.isNull() and s.isValid(),'solids':len(s.Solids),'volume':s.Volume,'bounds':[b.XLength,b.YLength,b.ZLength],'faces':len(s.Faces)}

def validate(doc,obj,recipe):
    m=measure(obj); vol,bounds=expected(recipe)
    m['expected_volume']=vol; m['expected_bounds']=bounds
    errors=[o.Name for o in doc.Objects if 'Invalid' in o.State or 'Error' in o.State]
    m['errors']=errors
    m['pass']=m['valid'] and m['solids']==1 and not errors and math.isclose(m['volume'],vol,rel_tol=1e-6,abs_tol=1e-5) and all(math.isclose(a,b,rel_tol=1e-6,abs_tol=1e-5) for a,b in zip(m['bounds'],bounds))
    if recipe['kind']=='round_pad':
        m['fully_constrained']=bool(doc.getObject('Profile').FullyConstrained)
        m['pass']=m['pass'] and m['fully_constrained']
    return m
