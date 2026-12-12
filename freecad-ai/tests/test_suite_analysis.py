"""Regression tests for offline benchmark diagnostics."""
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"benchmarks"))
import analyze_suite as a


class DiagnosticTests(unittest.TestCase):
    def test_execution_failure_does_not_count_geometry_failure(self):
        result={"stage":"candidate","pass":False,
                "stderr_tail":"Traceback...\nAttributeError: Support\n"}
        row=a.detail("mounting_plate_v1",result)
        self.assertEqual(row["error"],"AttributeError: Support")
        self.assertEqual(row["not_tested"],list(a.METRICS))
        self.assertEqual(row["failed_checks"],[])

    def test_old_mounting_plate_aliases_and_gated_edit(self):
        result={"stage":"geometry","pass":False,
                "checks":{"single_body":True,"valid":True,"one_solid":True,
                          "native_pad_and_pocket":True,"volume":False,
                          "parametric_thickness_edit":False},
                "measurements":{"volume_mm3":16000,"symmetric_difference_mm3":125*math.pi}}
        row=a.detail("mounting_plate_v1",result)
        self.assertIn("valid_solid",row["passed_checks"])
        self.assertIn("native_features",row["passed_checks"])
        self.assertIn("volume",row["failed_checks"])
        self.assertIn("parametric_edit",row["not_tested"])
        self.assertGreater(row["volume_error_pct"],0)

    def test_multi_solid_not_valid_solid(self):
        result={"stage":"geometry","checks":{"valid":True,"one_solid":False}}
        self.assertIs(a.status(result,"valid_solid"),False)

    def test_attempted_edit_failure(self):
        result={"stage":"geometry","checks":{"parametric_edit":False,
                 "restored_geometry":True},"edit_error":"failed"}
        self.assertIs(a.status(result,"parametric_edit"),False)
        self.assertIs(a.status(result,"restoration"),True)

    def test_aggregate_preserves_indeterminate(self):
        report={"suite":"cad_suite_v1","manifest":{"tasks":["task"]},
                "models":{"model":{"tasks":{"task":{"pass":None,"stage":"validator_error"}}}}}
        model=a.analyze(report)["models"]["model"]
        self.assertEqual(model["passed"],0)
        self.assertEqual(model["stages"],{"validator_error":1})
        self.assertEqual(model["checks"]["geometry"],{"passed":0,"failed":0,"not_tested":1})

    def test_incomplete_report_rejected(self):
        report={"suite":"cad_suite_v1","manifest":{"tasks":["task"]},
                "models":{"model":{"tasks":{}}}}
        with self.assertRaises(ValueError):
            a.analyze(report)


if __name__=="__main__":
    unittest.main()
