"""Read existing suite reports without running FreeCAD or model inference.

Scores are diagnostic, not substitutes for the frozen all-or-nothing pass.
Missing or gated checks are reported as not tested, rather than failures.
No candidate source or FCStd is executed or opened.
"""
import argparse
from collections import Counter
import json
import math
from pathlib import Path

METRICS = ("recompute", "body", "native_features", "constraints",
           "base_height", "valid_solid", "bounds", "volume", "geometry",
           "parametric_edit", "restoration")
ALIASES = {
    "recompute": ("recompute",),
    "body": ("single_body",),
    "native_features": ("native_feature_sequence", "native_pad_and_pocket"),
    "constraints": ("fully_constrained_sketches", "fully_constrained_rectangle"),
    "base_height": ("base_pad_height", "pad_thickness"),
    "valid_solid": ("valid_solid", "valid"),
    "bounds": ("bounds",),
    "volume": ("volume",),
    "geometry": ("exact_geometry",),
    "parametric_edit": ("parametric_edit", "parametric_thickness_edit"),
    "restoration": ("restored_geometry",),
}


def status(result, metric):
    if result.get("stage") != "geometry":
        return None
    checks = result.get("checks", {})
    if metric in ("parametric_edit", "restoration"):
        # Existing validators only attempt edits after initial geometry passes.
        if ("edited_measurements" not in result and "edit_error" not in result
                and not any(checks.get(k) is True for k in ALIASES[metric])):
            return None
    for key in ALIASES[metric]:
        if key in checks and type(checks[key]) is bool:
            value = checks[key]
            if metric == "valid_solid" and "one_solid" in checks:
                value = value and checks["one_solid"] is True
            return value
    return None


def detail(task, result):
    metrics = {key:status(result,key) for key in METRICS}
    m = result.get("measurements", {})
    expected = m.get("expected_volume_mm3")
    if expected is None and task == "mounting_plate_v1":
        expected = (80*40-4*math.pi*2.5**2)*5
    actual = m.get("volume_mm3")
    diff = m.get("symmetric_difference_mm3")
    last_error = next((line.strip() for line in reversed(
        result.get("stderr_tail","").splitlines()) if line.strip()), None)
    return {"pass":result.get("pass"),"stage":result.get("stage","unknown"),
            "passed_checks":[k for k,v in metrics.items() if v is True],
            "failed_checks":[k for k,v in metrics.items() if v is False],
            "not_tested":[k for k,v in metrics.items() if v is None],
            "additional_failed_checks":[k for k,v in result.get("checks",{}).items()
                  if v is False and k not in {a for aliases in ALIASES.values() for a in aliases}
                  and k!="one_solid"],
            "volume_error_pct":round(100*(actual-expected)/expected,4)
                if actual is not None and expected else None,
            "symmetric_difference_pct":round(100*diff/expected,4)
                if diff is not None and expected else None,
            "error":last_error or result.get("error")}


def analyze(report):
    if report.get("suite")!="cad_suite_v1":
        raise ValueError("Expected a cad_suite_v1 report")
    tasks=report["manifest"]["tasks"]
    if not tasks or len(set(tasks))!=len(tasks):
        raise ValueError("Invalid manifest tasks")
    output={"suite":report["suite"],"models":{}}
    for model, data in report["models"].items():
        raw=data["tasks"]
        if set(raw)!=set(tasks):
            raise ValueError("Incomplete task results for "+model)
        rows={task:detail(task,raw[task]) for task in tasks}
        summary={metric:{"passed":sum(status(raw[t],metric) is True for t in tasks),
                         "failed":sum(status(raw[t],metric) is False for t in tasks),
                         "not_tested":sum(status(raw[t],metric) is None for t in tasks)}
                 for metric in METRICS}
        output["models"][model]={"passed":sum(r["pass"] is True for r in rows.values()),
                                 "total":len(tasks),
                                 "stages":dict(Counter(r["stage"] for r in rows.values())),
                                 "checks":summary,"tasks":rows}
    return output


def compact(output):
    for model, data in output["models"].items():
        print(f"\n{model}: {data['passed']}/{data['total']} complete passes; stages={data['stages']}")
        print("  Checks (pass/fail/not tested):")
        for key, count in data["checks"].items():
            print(f"    {key}: {count['passed']}/{count['failed']}/{count['not_tested']}")
        print("  Tasks:")
        for task, row in data["tasks"].items():
            failed=",".join(row["failed_checks"]+row["additional_failed_checks"]) or "-"
            message=f"    {task}: {row['stage']}; failed={failed}"
            if row["volume_error_pct"] is not None:
                message+=f"; volume error={row['volume_error_pct']:+g}%"
            if row["symmetric_difference_pct"] is not None:
                message+=f"; shape difference={row['symmetric_difference_pct']:g}%"
            if row["error"]:
                message+="; "+row["error"][:300]
            print(message)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report",type=Path)
    parser.add_argument("--json",action="store_true",help="Emit structured diagnostics")
    args=parser.parse_args()
    result=analyze(json.loads(args.report.read_text(encoding="utf-8")))
    if args.json:
        print(json.dumps(result,indent=2))
    else:
        compact(result)


if __name__=="__main__":
    main()
