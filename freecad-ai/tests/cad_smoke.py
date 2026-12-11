from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'cad'))
import FreeCAD as App
from recipes import build, validate
print('FreeCAD version:',App.Version())
for kind,p in [('box',dict(length=20,width=10,height=5)),('cylinder',dict(radius=5,height=12)),('bored_plate',dict(length=30,width=20,height=4,radius=3)),('round_pad',dict(radius=7,height=9))]:
    r={'kind':kind,'parameters':p}; d=App.newDocument('Smoke'); o=build(d,r); m=validate(d,o,r)
    print(kind,m); assert m['pass'],m
    App.closeDocument(d.Name)
print('CAD smoke test passed')
