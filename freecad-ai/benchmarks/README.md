# Isolated CAD benchmark (v0.2 initial evaluator)

This milestone compares an unmodified coding model and a PEFT adapter with
the same mounting-plate prompt. It does not train, expose new MCP tools,
or change the existing FreeCAD compilation.

## Upgrade the working WSL installation

From the established FreeCAD checkout:

```bash
cd ~/freecad-ai/src/FreeCAD
git pull --ff-only
install -D -m 644 freecad-ai/benchmarks/evaluate.py ~/freecad-ai/benchmarks/evaluate.py
install -D -m 644 freecad-ai/benchmarks/mounting_plate.py ~/freecad-ai/benchmarks/mounting_plate.py
install -D -m 644 freecad-ai/tests/test_evaluator.py ~/freecad-ai/tests/test_evaluator.py
install -D -m 755 freecad-ai/scripts/benchmark-models.sh ~/freecad-ai/scripts/benchmark-models.sh
install -D -m 644 freecad-ai/training/infer.py ~/freecad-ai/training/infer.py
cd ~/freecad-ai
sudo apt-get update
sudo apt-get install -y bubblewrap
python3 tests/test_evaluator.py
bash scripts/benchmark-models.sh models/smoke
```

Do not run the evaluator with sudo. Do not disable AppArmor, user namespace
restrictions or other host security controls to make the sandbox work. If
Bubblewrap cannot initialize, share the preflight logs; no generated code
will be run without the preflight passing. WSL compatibility has to be
verified on the actual workstation.

## Outputs

Each run creates a fresh directory under logs/model-benchmark.*:
- preflight: sandbox probe, trusted reference, and rejected negative control.
- base.txt and adapter.txt: raw completions.
- *-inference.stderr.txt: inference diagnostics.
- evaluation/report.json: side-by-side geometry checks or failure stage.
- evaluation/base and evaluation/adapter: candidate source, inert text logs
  and any exported FCStd, plus independent validation logs.

A false model score is an expected result, not a failed installation. A null
score with validator_error means the result is indeterminate. The program
does not open generated FCStd documents in the normal desktop application.
Treat these files as untrusted.

## Isolation and limitations

Bubblewrap uses private user, network, mount, PID and other namespaces,
an empty environment with selected runtime settings, no Windows mounts or
normal user home mount, read-only system/FreeCAD runtime paths, and bounded
temporary writable mounts. Candidate execution and validation use separate
sandboxes. The FCStd artifact crosses the boundary as bounded data after
archive structure checks. CPU time, address space, file size, file descriptors,
process count and wall time are limited. The runtime is CPU-only.

This is defense in depth for accidental unsafe output, not a hardened
malware-analysis VM: FreeCAD, its file parser, the kernel and the runtime are
trusted components. Limits are per process rather than a full cgroup quota.
Do not use the setup for deliberately hostile code; use a disposable VM
without host integration or secrets for that threat model. The reference
benchmark currently covers a single task, not general CAD competency.
A single pass/fail is not evidence of model-wide improvement. Results can
be affected by prompt format and output token limit. Benchmark prompts and
reference solutions must not be included in training data.

Fast regression tests use only Python standard library; integration
preflight requires the installed source-built FreeCAD and Bubblewrap.
