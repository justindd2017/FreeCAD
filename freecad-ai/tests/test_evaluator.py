"""Fast evaluator regression tests; no CUDA, FreeCAD or Bubblewrap required."""
import importlib.util
import io
import json
from pathlib import Path
import unittest
import zipfile

path = Path(__file__).resolve().parents[1]/"benchmarks/evaluate.py"
spec = importlib.util.spec_from_file_location("cad_evaluator", path)
ev = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ev)


def archive(entries):
    out = io.BytesIO()
    with zipfile.ZipFile(out,"w",compression=zipfile.ZIP_DEFLATED) as z:
        for name,data in entries:
            z.writestr(name,data)
    return out.getvalue()


class ExtractionTests(unittest.TestCase):
    def test_plain(self):
        self.assertEqual(ev.extract_code("x = 1\n"),"x = 1\n")

    def test_fenced_with_prose(self):
        fence = chr(96)*3
        self.assertEqual(ev.extract_code("Here:\n"+fence+"python\nx = 1\n"+fence+"\nDone"),"x = 1\n")

    def test_ambiguous(self):
        block = chr(96)*3+"\npass\n"+chr(96)*3+"\n"
        with self.assertRaises(ValueError):
            ev.extract_code(block+block)

    def test_invalid(self):
        with self.assertRaises(SyntaxError):
            ev.extract_code("not valid Python !")

    def test_oversize(self):
        with self.assertRaises(ValueError):
            ev.extract_code("#"* (ev.MAX_CODE+1))


class ArchiveTests(unittest.TestCase):
    def test_valid_structure(self):
        data = archive([("Document.xml","<Document/>"),("shape.brp","test")])
        self.assertEqual(ev.check_model_bytes(data),data)

    def test_traversal(self):
        for bad in ("../foo","/foo","a/../../b","a\\b","C:foo"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                ev.check_model_bytes(archive([("Document.xml",""),(bad,"bad")]))

    def test_missing_document(self):
        with self.assertRaises(ValueError):
            ev.check_model_bytes(archive([("test","")]))

    def test_candidate_nonzero(self):
        with self.assertRaises(ValueError):
            ev.artifact({"exit_code":1,"timeout":False,"stdout":""})


class CandidateDiagnosticTests(unittest.TestCase):
    def test_bounded_diagnostics_without_artifact(self):
        run = {"exit_code":1,"timeout":False,
               "stdout":"FCSTD_BASE64:secret-payload\n" + "x"*5000,
               "stderr":"y"*5000 + "NameError"}
        result = ev.candidate_failure(run, ValueError("failed"))
        self.assertFalse(result["pass"])
        self.assertEqual(result["exit_code"],1)
        self.assertEqual(len(result["stderr_tail"]),4000)
        self.assertTrue(result["stderr_tail"].endswith("NameError"))
        self.assertEqual(len(result["stdout_tail"]),4000)
        self.assertNotIn("secret-payload",result["stdout_tail"])

    def test_short_artifact_is_removed(self):
        result = ev.candidate_failure(
            {"exit_code":1,"timeout":False,"stdout":"FCSTD_BASE64:abc\nhello",
             "stderr":""}, ValueError("failed"))
        self.assertEqual(result["stdout_tail"],"hello")


class ReportTests(unittest.TestCase):
    def result(self, passed, code):
        return {"exit_code":code,"timeout":False,"stdout":"FreeCAD log\n"+json.dumps(
            {"task":"mounting_plate_v1","checks":{"geometry":passed},"pass":passed})}

    def test_correct(self):
        self.assertTrue(ev.read_report(self.result(True,0))["pass"])

    def test_incorrect(self):
        self.assertFalse(ev.read_report(self.result(False,1))["pass"])

    def test_inconsistent(self):
        with self.assertRaises(RuntimeError):
            ev.read_report(self.result(True,1))

    def test_missing_report(self):
        with self.assertRaises(RuntimeError):
            ev.read_report({"exit_code":1,"timeout":False,"stdout":"failure"})


if __name__ == "__main__":
    unittest.main()
