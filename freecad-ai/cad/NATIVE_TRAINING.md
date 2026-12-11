# Native PartDesign training expansion

The first mounting-plate evaluation revealed API errors before geometry
validation. This generator creates short standalone Python macros using
native FreeCAD document, sketch, pad and pocket APIs.

Families: rectangular pads, annular pads and circular blind pockets.
Each unique design has a creation prompt and an API repair prompt.
The same design stays in the same train/eval split. This is an instance
holdout, not an independent test of CAD competency. No benchmark
mounting-plate solution is included.

Run from the deployed project:

```bash
cd ~/freecad-ai
python3 tests/test_native_training.py
scripts/fc-python.sh cad/native_training.py --count 30 --output "$PWD/data/native-pilot"
```

The generator executes the exact trusted assistant code emitted into JSONL,
checks native features, fully constrained sketches, valid single-solid
geometry and symmetric difference against independent reference geometry,
then edits and restores the pad height and validates both results.

Only verified examples are written to train.jsonl and eval.jsonl.
Failures are written to failures.jsonl; a failed design makes the program
return nonzero. Output directories must be new. Inspect summary.json before
scaling. The pilot targets 30 distinct designs and 60 instruction/code pairs.

After the pilot passes, generate a larger independent dataset with
`--count 1500 --output "$PWD/data/native-v1"` (same default seed includes
the pilot designs, so do not merge these two outputs). This targets 3000
pairs. These are three parameterized families, not 3000 unique modeling
strategies. Broader benchmarks and families are required before drawing
conclusions about general modeling ability.

## Through-pocket curriculum (v2)

Native v1 reached the geometry validator on the mounting-plate benchmark,
but returned a solid rectangular pad without the requested removed volume.
The new curriculum adds:
- a rectangular pad with one offset through hole;
- a rectangular pad with two through holes along one row;
- a circular pad with three offset through holes.

All use a separate constrained cutting sketch at an expression-driven top
plane, diameter and center coordinates, a through-all Pocket, and the same
independent Boolean comparison and thickness-edit validation. The exact
four-hole rectangular benchmark design and its reference solution remain
excluded. These examples do teach related operations, so improvement on
that benchmark should be treated as targeted transfer, not a general score.

The default curriculum is still v1. Select `--curriculum pockets` for
only the new families or `--curriculum all` for all six.

```bash
cd ~/freecad-ai
python3 tests/test_native_training.py
scripts/fc-python.sh cad/native_training.py --curriculum pockets \
  --count 30 --output "$PWD/data/pockets-pilot"
cat data/pockets-pilot/summary.json
```

After the pilot passes, generate a balanced six-family dataset:
```bash
scripts/fc-python.sh cad/native_training.py --curriculum all \
  --count 3000 --output "$PWD/data/native-v2"
cat data/native-v2/summary.json
```

This is 3000 designs and 6000 creation/repair pairs. Train a fresh adapter
into models/freecad-native-v2 rather than overwrite v1. Do not merge
native-v1 and native-v2 blindly: some old-family recipes may overlap.
For model comparisons, use identical benchmark prompts and inference
settings. A broader frozen benchmark is still required.
