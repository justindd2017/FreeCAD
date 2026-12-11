"""Local MCP service; add typed tools here and trusted operations in cad/worker.py."""
import json,subprocess,sys,argparse
from pathlib import Path
from mcp.server.fastmcp import FastMCP
ROOT=Path(__file__).resolve().parents[1]
server=FastMCP('FreeCAD AI',host='127.0.0.1',port=8765)
def call(op,**kw):
    p=subprocess.run(['bash',str(ROOT/'scripts/fc-python.sh'),str(ROOT/'cad/worker.py')],input=json.dumps({'op':op,**kw}),capture_output=True,text=True,timeout=120,cwd=ROOT)
    for line in reversed(p.stdout.splitlines()):
        if line.startswith('FREECAD_AI_JSON='):
            r=json.loads(line.partition('=')[2]);
            if not r['ok']: raise RuntimeError(r['error'])
            return r['data']
    raise RuntimeError((p.stderr+'\n'+p.stdout)[-4000:])
@server.tool()
def health() -> dict:
    """Report the source-built CAD engine version."""
    return call('health')
@server.tool()
def create_model(name:str,kind:str,parameters:dict[str,float]) -> dict:
    """Create a validated new native document. Kinds: box(length,width,height), cylinder(radius,height), bored_plate(length,width,height,radius), round_pad(radius,height). All dimensions in mm."""
    return call('create',name=name,recipe={'kind':kind,'parameters':parameters})
@server.tool()
def inspect_model(name:str) -> dict:
    """Inspect a workspace model's feature tree, dependencies and shape measurements."""
    return call('inspect',name=name)
@server.tool()
def compare_models(name:str,other:str) -> dict:
    """Compare two workspace documents' feature trees and shape measurements."""
    return call('compare',name=name,other=other)
if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--http',action='store_true'); a=p.parse_args()
    server.run(transport='streamable-http' if a.http else 'stdio')
