"""Run a frozen six-task suite using the existing isolated CAD evaluator."""
import argparse
import functools
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import evaluate as ev
import suite_cases as cases

ORIGINAL = "mounting_plate_v1"
TASKS = (ORIGINAL, *cases.TASKS)
ROOT = Path(__file__).resolve().parents[1]


def prompt(task):
    return ev.PROMPT if task == ORIGINAL else cases.prompt(task)


def prompt_hash(task):
    return hashlib.sha256(prompt(task).encode()).hexdigest()


def validator(task, directory, raw):
    if task == ORIGINAL:
        return ev.validate_artifact(directory, raw)
    artifact = directory / "result.FCStd"
    artifact.write_bytes(raw)
    run = ev.run_sandbox("/suite_cases.py", [task, "/input/result.FCStd"],
                         [(Path(cases.__file__), "/suite_cases.py"),
                          (artifact, "/input/result.FCStd")])
    ev.persist_logs(directory, "validator", run)
    return ev.read_report(run, task)


def preflight(directory):
    directory.mkdir(parents=True, exist_ok=False)
    original_dir = directory / ORIGINAL
    original_dir.mkdir()
    original = ev.self_test(original_dir)
    results = {ORIGINAL: original}
    for task in cases.TASKS:
        task_dir = directory / task
        task_dir.mkdir()
        good = task_dir / "reference.py"
        code = cases.reference_code(task)
        good.write_text(code, encoding="utf-8")
        check = functools.partial(validator, task)
        positive = ev.evaluate(good, task_dir / "positive", validator=check)
        # Deliberately change the first Pad's height. The native structure
        # remains correct, but the geometry must fail.
        height = cases.TASKS[task]["height"]
        old = f"pad.Length={height}\n"
        if code.count(old) != 1:
            raise RuntimeError("Reference mutation failed: " + task)
        bad = task_dir / "negative.py"
        bad.write_text(code.replace(old, f"pad.Length={height+1}\n", 1), encoding="utf-8")
        negative = ev.evaluate(bad, task_dir / "negative", validator=check)
        results[task] = {"reference":positive, "negative":negative}
        if positive.get("pass") is not True or negative.get("stage") != "geometry" or negative.get("pass") is not False:
            (directory / "controls.json").write_text(json.dumps(results, indent=2))
            raise RuntimeError(f"Controls failed for {task}; see {task_dir}")
        print("Controls passed:", task, flush=True)
    (directory / "controls.json").write_text(json.dumps(results, indent=2)+"\n")
    return results


def infer(directory, adapters, base, max_tokens):
    directory.mkdir(parents=True, exist_ok=False)
    models = {"base":["--base-model", base]}
    for path in adapters:
        path = path.resolve(strict=True)
        if not path.is_dir():
            raise ValueError("Adapter must be a directory: " + str(path))
        name = path.name
        if name in models:
            raise ValueError("Duplicate model name: " + name)
        models[name] = ["--adapter", str(path)]
    manifest = {"suite":"cad_suite_v1", "tasks":list(TASKS),
                "prompt_sha256":{task:prompt_hash(task) for task in TASKS},
                "max_new_tokens":max_tokens, "models":models}
    (directory / "manifest.json").write_text(json.dumps(manifest, indent=2)+"\n")
    for name, flags in models.items():
        model_dir = directory / name
        model_dir.mkdir()
        for task in TASKS:
            print(f"Inference: {name} / {task}", flush=True)
            with (model_dir / (task+".txt")).open("w") as out, (model_dir / (task+".stderr.txt")).open("w") as err:
                result = subprocess.run([sys.executable, str(ROOT/"training/infer.py"),
                                         *flags, "--max-new-tokens", str(max_tokens),
                                         prompt(task)], cwd=ROOT, stdout=out, stderr=err,
                                        timeout=1800)
            if result.returncode:
                raise RuntimeError(f"Inference failed: {name}/{task}; see {model_dir}")
    (directory / "complete").touch()


def score(responses, directory):
    manifest = json.loads((responses / "manifest.json").read_text())
    if (not (responses/"complete").exists()
            or manifest["suite"]!="cad_suite_v1"
            or manifest["tasks"]!=list(TASKS)
            or manifest["prompt_sha256"]!={task:prompt_hash(task) for task in TASKS}):
        raise ValueError("Incomplete or mismatched suite inference results")
    directory.mkdir(parents=True, exist_ok=False)
    preflight(directory/"preflight")
    result = {"suite":"cad_suite_v1","manifest":manifest,"models":{}}
    for name in manifest["models"]:
        if not name or name in (".","..") or Path(name).name!=name:
            raise ValueError("Invalid model identifier")
        model_dir = directory/name
        model_dir.mkdir()
        tasks={}
        for task in TASKS:
            check=functools.partial(validator,task)
            tasks[task]=ev.evaluate(responses/name/(task+".txt"), model_dir/task, validator=check)
            print(f"Score: {name} / {task}: {tasks[task].get('pass')}",flush=True)
        passed=sum(r.get("pass") is True for r in tasks.values())
        failed=sum(r.get("pass") is False for r in tasks.values())
        unknown=len(tasks)-passed-failed
        result["models"][name]={"passed":passed,"failed":failed,"indeterminate":unknown,
                                "total":len(tasks),"tasks":tasks}
        (directory/"report.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps({name:{k:v for k,v in data.items() if k!="tasks"}
                      for name,data in result["models"].items()},indent=2))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    p=sub.add_parser("self-test")
    p.add_argument("--output",type=Path,required=True)
    p=sub.add_parser("infer")
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--adapter",type=Path,action="append",required=True)
    p.add_argument("--base-model",default="Qwen/Qwen2.5-Coder-7B-Instruct")
    p.add_argument("--max-new-tokens",type=int,default=2048)
    p=sub.add_parser("score")
    p.add_argument("--responses",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    output=args.output.resolve()
    if args.command=="self-test":
        preflight(output)
    elif args.command=="infer":
        if args.max_new_tokens<1:
            parser.error("--max-new-tokens must be positive")
        infer(output,args.adapter,args.base_model,args.max_new_tokens)
    else:
        score(args.responses.resolve(strict=True),output)


if __name__=="__main__":
    main()
