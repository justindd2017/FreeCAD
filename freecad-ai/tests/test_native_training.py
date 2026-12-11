"""Regression tests for native training example generation without FreeCAD."""
import ast
import importlib.util
from pathlib import Path
import random
import unittest

path=Path(__file__).resolve().parents[1]/"cad/native_training.py"
spec=importlib.util.spec_from_file_location("native_training",path)
lib=importlib.util.module_from_spec(spec)
spec.loader.exec_module(lib)


class NativeTrainingTests(unittest.TestCase):
    def test_all_macros_parse(self):
        rng=random.Random(42)
        for family in lib.FAMILIES:
            for _ in range(100):
                p=lib.sample(rng,family)
                code=lib.render(family,p)
                ast.parse(code)
                self.assertIn("import Part\n",code)
                self.assertIn("import Sketcher\n",code)
                self.assertIn("App.newDocument(",code)
                self.assertIn('body.newObject("Sketcher::SketchObject"',code)
                self.assertNotIn(".Support =",code)
                self.assertNotIn("Gui.",code)
                self.assertNotIn("LineSegment2D",code)

    def test_sample_geometry(self):
        rng=random.Random(0)
        for family in lib.FAMILIES:
            for _ in range(100):
                p=lib.sample(rng,family)
                self.assertGreater(p["height"],0)
                if "inner" in p:
                    self.assertLess(p["inner"],p["radius"])
                if "depth" in p:
                    self.assertLess(p["depth"],p["height"])

    def test_design_hash_order_independent(self):
        self.assertEqual(lib.key_for("rectangular_pad",{"height":4,"width":25}),
                         lib.key_for("rectangular_pad",{"width":25,"height":4}))

    def test_family_hash_distinct(self):
        p={"radius":20,"inner":5,"height":10}
        self.assertNotEqual(lib.key_for("annular_pad",p),
                            lib.key_for("circular_blind_pocket",p))

    def test_prompts_are_distinct(self):
        rng=random.Random(42)
        for family in lib.FAMILIES:
            p=lib.sample(rng,family)
            self.assertNotEqual(lib.instruction(family,p),lib.repair_prompt(family,p))
            self.assertIn(lib.instruction(family,p),lib.repair_prompt(family,p))

    def test_split_deterministic(self):
        rng=random.Random(42)
        keys=[lib.key_for("rectangular_pad",lib.sample(rng,"rectangular_pad"))
              for _ in range(100)]
        groups=[lib.split(key) for key in keys]
        self.assertIn("eval",groups)
        self.assertIn("train",groups)
        self.assertEqual(groups,[lib.split(key) for key in keys])

    def test_pocket_curriculum_geometry_and_code(self):
        import math
        rng=random.Random(83)
        for family in lib.POCKET_FAMILIES:
            for _ in range(150):
                p=lib.sample(rng,family)
                centers=p["centers"]
                r=p["hole_radius"]
                for i,(x,y) in enumerate(centers):
                    self.assertNotEqual(x,0)
                    self.assertNotEqual(y,0)
                    if family in lib.RECTANGULAR_FAMILIES:
                        self.assertGreater(x-r,0)
                        self.assertLess(x+r,p["length"])
                        self.assertGreater(y-r,0)
                        self.assertLess(y+r,p["width"])
                    else:
                        self.assertLess(math.hypot(x,y)+r,p["radius"])
                    for u,v in centers[:i]:
                        self.assertGreater(math.hypot(x-u,y-v),2*r)
                code=lib.render(family,p)
                self.assertIn("pocket.Type = 1",code)
                self.assertIn('cut.setExpression("Placement.Base.z", "Pad.Length")',code)
                self.assertIn("pocket.Profile = cut",code)
                self.assertIn('Sketcher.Constraint("Diameter"',code)
                self.assertEqual(len(centers),{"rectangular_offset_through":1,
                    "rectangular_pair_through":2,"circular_three_through":3}[family])

    def test_legacy_curriculum_unchanged(self):
        self.assertEqual(lib.CURRICULA["v1"],("rectangular_pad","annular_pad","circular_blind_pocket"))
        self.assertEqual(set(lib.CURRICULA["all"]),set(lib.V1_FAMILIES+lib.POCKET_FAMILIES))
        self.assertFalse(set(lib.CURRICULA["v1"]) & set(lib.CURRICULA["pockets"]))

    def test_unknown_family(self):
        with self.assertRaises(ValueError):
            lib.render("mounting_plate_v1",{})


if __name__=="__main__":
    unittest.main()
