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
