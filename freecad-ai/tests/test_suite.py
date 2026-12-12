"""Standard-library regression tests for the frozen benchmark suite."""
import ast
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"benchmarks"))
import evaluate as ev
import suite
import suite_cases as cases


class SuiteTests(unittest.TestCase):
    def test_suite_ids_unique(self):
        self.assertEqual(len(suite.TASKS),6)
        self.assertEqual(len(set(suite.TASKS)),6)
        self.assertEqual(suite.prompt(suite.ORIGINAL),ev.PROMPT)

    def test_references_parse(self):
        for task,spec in cases.TASKS.items():
            with self.subTest(task=task):
                code=cases.reference_code(task)
                ast.parse(code)
                self.assertEqual(code.count(f"pad.Length={spec['height']}\n"),1)
                self.assertEqual(code.count('doc=App.newDocument('),1)
                self.assertIn("doc.recompute()",code)
                self.assertNotIn("Gui.",code)

    def test_prompt_hashes(self):
        hashes=[suite.prompt_hash(task) for task in suite.TASKS]
        self.assertEqual(len(set(hashes)),len(hashes))
        self.assertTrue(all(len(h)==64 for h in hashes))

    def test_task_specific_report(self):
        report={"task":"mixed_depth_v1","checks":{"volume":True},"pass":True}
        run={"exit_code":0,"timeout":False,"stdout":json.dumps(report)}
        self.assertEqual(ev.read_report(run,"mixed_depth_v1"),report)
        with self.assertRaises(RuntimeError):
            ev.read_report(run)


if __name__=="__main__":
    unittest.main()
