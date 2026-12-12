"""Unit tests for benchmark repair prompts (no GPU or FreeCAD required)."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"benchmarks"))
import repair_suite as repair
import suite


class RepairPromptTests(unittest.TestCase):
    def test_includes_original_task_and_feedback(self):
        result={"stage":"candidate","pass":False,"stderr_tail":"NameError: radius"}
        prompt=repair.build_prompt(suite.ORIGINAL,"previous macro",result)
        self.assertIn(suite.prompt(suite.ORIGINAL),prompt)
        self.assertIn("previous macro",prompt)
        self.assertIn("NameError: radius",prompt)
        self.assertNotIn(repair.API_GUIDE,prompt)

    def test_optional_guide(self):
        prompt=repair.build_prompt(suite.ORIGINAL,"code",{"stage":"extract","pass":False},True)
        self.assertIn(repair.API_GUIDE,prompt)
        self.assertIn("RADIUS, not diameter",prompt)

    def test_expected_volume_feedback(self):
        result={"stage":"geometry","pass":False,"checks":{"volume":False},
                "measurements":{"volume_mm3":14429.2,"symmetric_difference_mm3":1178.1}}
        prompt=repair.build_prompt(suite.ORIGINAL,"code",result)
        self.assertIn("15607.300918301278",prompt)
        self.assertIn("14429.2",prompt)
        self.assertNotIn("expected_volume_mm3",json.dumps(result))

    def test_bounded_previous_response(self):
        prompt=repair.build_prompt(suite.ORIGINAL,"UNIQUE_PREFIX"+"a"*17000,
                                   {"stage":"candidate","pass":False})
        self.assertNotIn("UNIQUE_PREFIX",prompt)

    def test_no_reference_code(self):
        from unittest.mock import patch
        import suite_cases
        with patch.object(suite_cases,"reference_code",side_effect=AssertionError("reference accessed")):
            prompt=repair.build_prompt("mixed_depth_v1","code",{"stage":"geometry","pass":False})
        self.assertIn(suite.prompt("mixed_depth_v1"),prompt)


if __name__=="__main__":
    unittest.main()
