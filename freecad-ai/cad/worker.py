"""Fresh FreeCAD process per request; stdout protocol uses a marked line.
Keep execution state local: loading FreeCAD can alter the __main__ namespace.
"""
def main():
    import sys
    import json
    import re
    import fcntl
    from pathlib import Path
    root = Path(__file__).resolve().parents[1] / 'workspace'
    try:
        request = json.loads(sys.stdin.read())
        import FreeCAD as App
        from recipes import build, validate, measure
        root.mkdir(exist_ok=True)

        def path_for(name):
            if not isinstance(name, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}', name):
                raise ValueError('Use a simple document ID')
            p = root / (name + '.FCStd')
            if p.is_symlink():
                raise ValueError('Symlinks not allowed')
            return p

        def inspect_doc(doc):
            return [dict(name=o.Name, type=o.TypeId, state=[str(x) for x in o.State],
                         dependencies=[x.Name for x in o.OutList],
                         geometry=measure(o) if hasattr(o, 'Shape') and not o.Shape.isNull() else None)
                    for o in doc.Objects]

        def read_model(path):
            doc = App.openDocument(str(path))
            try:
                doc.recompute()
                return inspect_doc(doc)
            finally:
                App.closeDocument(doc.Name)

        def run(q):
            op = q['op']
            if op == 'health':
                return {'version': App.Version()}
            p = path_for(q['name'])
            if op == 'create':
                with (root / '.create.lock').open('a') as lock:
                    fcntl.flock(lock, fcntl.LOCK_EX)
                    if p.exists():
                        raise FileExistsError('Choose a new document ID; existing models are not overwritten')
                    doc = App.newDocument('Model')
                    try:
                        recipe = q['recipe']
                        obj = build(doc, recipe)
                        metrics = validate(doc, obj, recipe)
                        if not metrics['pass']:
                            raise ValueError(str(metrics))
                        doc.saveAs(str(p))
                        return {'file': str(p), 'validation': metrics, 'objects': inspect_doc(doc)}
                    finally:
                        App.closeDocument(doc.Name)
            if op == 'inspect':
                return {'objects': read_model(p)}
            if op == 'compare':
                return {'before': read_model(p), 'after': read_model(path_for(q['other'])),
                        'note': 'Feature and measurement comparison; not a full geometric equivalence proof.'}
            raise ValueError('Unknown operation')

        result = {'ok': True, 'data': run(request)}
    except Exception as exc:
        import traceback
        traceback.print_exc(file=sys.stderr)
        result = {'ok': False, 'error': f'{type(exc).__name__}: {exc}'}
    print('FREECAD_AI_JSON=' + json.dumps(result), flush=True)

if __name__ == '__main__':
    main()
