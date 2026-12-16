"""Tests for the pure-Python core. Run: python -m unittest discover -s tests"""
import math
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "unreal", "BIMjaViz", "Plugins",
                                "BIMjaArchViz", "Content", "Python"))

from bimja_unreal.core import select, rules, geom, shots, datacentre, presets, job, library  # noqa: E402


def item(label, meta=None, materials=None, mesh="", path=""):
    return {"label": label, "meta": meta or {}, "materials": materials or [], "mesh": mesh, "path": path}


def box(x0, y0, z0, x1, y1, z1):
    return {"min": [x0, y0, z0], "max": [x1, y1, z1]}


class SelectTests(unittest.TestCase):
    def test_fields_and_meta(self):
        items = [item("Rack 42U A1", {"Item_Type": "Specialty Equipment"}),
                 item("Tray 1", {"Element_Category": "Cable Trays"}),
                 item("Wall", materials=["Glass - clear"])]
        self.assertEqual(select.filter_items(items, {"label": "^rack"}), [0])
        self.assertEqual(select.filter_items(items, {"meta": {"category": "cable"}}), [1])
        self.assertEqual(select.filter_items(items, {"material": "glass"}), [2])
        self.assertEqual(select.filter_items(items, {"any": [{"label": "tray"}, {"label": "wall"}]}), [1, 2])
        self.assertEqual(select.filter_items(items, {"not": {"label": "rack"}}), [1, 2])
        self.assertEqual(select.filter_items(items, {"all": True}), [0, 1, 2])

    def test_errors(self):
        for bad in [None, {}, {"lable": "x"}, {"label": "("}, {"meta": {}}]:
            with self.assertRaises(select.SelectError):
                select.compile_select(bad)


class RulesTests(unittest.TestCase):
    def test_first_match_and_default(self):
        doc = {"library": {"A": "/Game/A", "B": "/Game/B"},
               "rules": [{"name": "racks", "select": {"label": "rack"}, "material": "A"},
                         {"name": "all", "select": {"label": "a"}, "material": "B"}],
               "default": "B"}
        out, rep = rules.plan_assignments([item("Rack"), item("Pipe"), item("Wall")], doc)
        self.assertEqual(out, [(0, "/Game/A"), (1, "/Game/B"), (2, "/Game/B")])
        self.assertEqual(rep["per_rule"], {"racks": 1, "all": 1, "(default)": 1})

    def test_unknown_material(self):
        with self.assertRaises(rules.RulesError):
            rules.validate_rules({"rules": [{"select": {"all": True}, "material": "Nope"}]})

    def test_datacentre_rules_valid(self):
        doc = datacentre.default_rules()
        compiled, default = rules.validate_rules(doc)
        self.assertEqual(len(compiled), len(datacentre.CATEGORIES))
        for _, _, _, mat in datacentre.CATEGORIES:
            self.assertIn(mat, library.LIBRARY)
        self.assertTrue(default.startswith("/Game/BIMja/Materials/"))


class DataCentreTests(unittest.TestCase):
    def test_classify(self):
        items = [item("Rack 42U H1-R1-1"), item("Cable tray H1"), item("x", {"Element_Category": "Cable Trays"}),
                 item("CRAH unit 3"), item("y", {"Item_Name": "Generator 2.5MVA"}),
                 item("Sprinkler pipe"), item("CHW supply pipe"), item("Curtain Panel 1"), item("Thing")]
        cats, summary = datacentre.classify(items)
        self.assertEqual(cats["rack"], [0])
        self.assertEqual(cats["cable_tray"], [1, 2])
        self.assertEqual(cats["cooling_unit"], [3])
        self.assertEqual(cats["generator"], [4])
        self.assertEqual(cats["fire"], [5])
        self.assertEqual(cats["chw_pipe"], [6])
        self.assertEqual(cats["glass"], [7])
        self.assertEqual(cats["other"], [8])
        self.assertEqual(sum(s["count"] for s in summary), len(items))

    def test_plan_shots_skips_missing(self):
        items = [item(f"Rack {i}") for i in range(12)]
        boxes = [box((i % 6) * 60, (0 if i < 6 else 300), 0, (i % 6) * 60 + 60, (120 if i < 6 else 420), 220) for i in range(12)]
        cats, _ = datacentre.classify(items)
        specs, skipped = datacentre.plan_shots(cats, boxes, geom.union_bounds(boxes))
        names = [s["name"] for s in specs]
        self.assertIn("05 Data hall aisle", names)
        self.assertIn("06 Aisle walk", names)
        self.assertEqual({s["name"] for s in skipped}, {"04 Plant yard", "07 Electrical room", "08 Cooling"})
        for spec in specs:
            shot = shots.build_shot(spec)
            self.assertTrue(shot["keys"])


class GeomTests(unittest.TestCase):
    def test_look_at(self):
        r = geom.look_at([0, 0, 0], [100, 100, 0])
        self.assertAlmostEqual(r["yaw"], 45)
        self.assertAlmostEqual(geom.look_at([0, 0, 0], [100, 0, 100])["pitch"], 45)

    def test_unwrap(self):
        self.assertEqual(geom.unwrap_yaws([170, -170, -150]), [170, 190, 210])

    def test_sun(self):
        # London, midsummer solar noon: about 62 degrees up, due south.
        e, a = geom.sun_position(51.48, 0.0, "2026-06-21T12:02:00+00:00")
        self.assertAlmostEqual(e, 62.0, delta=1.0)
        self.assertAlmostEqual(a, 180.0, delta=3.0)
        # Sun below the horizon at midnight.
        e, _ = geom.sun_position(51.48, 0.0, "2026-06-21T00:00:00+00:00")
        self.assertLess(e, 0)
        with self.assertRaises(ValueError):
            geom.sun_position(0, 0, "2026-06-21T12:00:00")

    def test_sun_light_rotation(self):
        r = geom.sun_light_rotation(30, 180)  # sun in the south shines north (+X when north_yaw 0)
        self.assertEqual(r["pitch"], -30)
        self.assertAlmostEqual(r["yaw"], 0)


class ShotTests(unittest.TestCase):
    B = box(0, 0, 0, 10000, 6000, 1500)

    def test_hero_frames_building(self):
        s = shots.build_shot({"type": "hero", "bounds": self.B})
        self.assertEqual(s["frames"], 1)
        loc = s["keys"][0]["location"]
        self.assertGreater(math.dist(loc[:2], [5000, 3000]), 5000)
        self.assertAlmostEqual(loc[2], 170)

    def test_orbit_continuous(self):
        s = shots.build_shot({"type": "orbit", "bounds": self.B, "seconds": 10})
        yaws = [k["rotation"]["yaw"] for k in s["keys"]]
        self.assertTrue(all(abs(b - a) < 30 for a, b in zip(yaws, yaws[1:])))
        self.assertEqual(s["frames"], 300)
        self.assertEqual(s["keys"][-1]["frame"], 299)

    def test_walkthrough_speed_and_holds(self):
        s = shots.build_shot({"type": "walkthrough", "points": [[0, 0], [1200, 0], [1200, 1200]],
                              "floor_z": 60, "speed_mps": 1.2, "holds": {"1": 2}})
        frames = [k["frame"] for k in s["keys"]]
        self.assertEqual(frames, [0, 300, 360, 660])
        self.assertAlmostEqual(s["keys"][0]["location"][2], 220)
        self.assertAlmostEqual(s["keys"][-1]["rotation"]["yaw"], 90)

    def test_find_aisles(self):
        # three rows of 10 racks along X; 120 cm aisles between rows
        boxes = [box(x * 60, y0, 60, x * 60 + 60, y0 + 120, 280) for y0 in (0, 240, 480) for x in range(10)]
        found = shots.find_aisles(boxes)
        self.assertEqual(found["row_axis"], "x")
        self.assertEqual(len(found["rows"]), 3)
        self.assertEqual([a["width_cm"] for a in found["aisles"]], [120, 120])
        a = found["aisles"][0]
        self.assertEqual(a["start"], [-150, 180, 60])
        self.assertEqual(a["end"], [750, 180, 60])
        walk = shots.build_shot({"type": "aisle_walk", "boxes": boxes})
        self.assertAlmostEqual(walk["keys"][0]["rotation"]["yaw"], 0)

    def test_unknown_type(self):
        with self.assertRaises(ValueError):
            shots.build_shot({"type": "drone"})


class PresetAndJobTests(unittest.TestCase):
    def test_presets(self):
        p = presets.lighting("exterior_day", {"sun": {"elevation_deg": 10}, "ev100": 12})
        self.assertEqual(p["sun"]["elevation_deg"], 10)
        self.assertEqual(p["sun"]["lux"], 75000)
        self.assertEqual(presets.LIGHTING["exterior_day"]["sun"]["elevation_deg"], 42)
        self.assertEqual(presets.render("preview")["renderer"], "lumen")
        with self.assertRaises(ValueError):
            presets.render("nope")

    def test_light_grid_capped(self):
        pts = presets.interior_light_grid(box(0, 0, 0, 30000, 30000, 600), 300, 40, 400)
        self.assertLessEqual(len(pts), 400)
        self.assertTrue(all(p[2] == 560 for p in pts))

    def test_plan_job(self):
        j = job.plan_job(r'"D:\Exports\Hall 2 - Rev C.udatasmith"')
        self.assertEqual(j["name"], "Hall_2_Rev_C")
        self.assertEqual(j["content_folder"], "/Game/BIMja/Projects/Hall_2_Rev_C")
        self.assertIsNone(j["render"])
        self.assertEqual(job.plan_job("x/9 dc.udatasmith")["name"], "M_9_dc")
        with self.assertRaises(ValueError):
            job.plan_job("model.nwd")
        self.assertNotIn("render", job.plan_job("a.udatasmith", {"skip": ["render"]})["stages"])

    def test_library_names(self):
        self.assertEqual(library.asset_name("Rack powder coat"), "MI_RackPowderCoat")
        self.assertEqual(len(set(library.library_paths().values())), len(library.LIBRARY))



class StillAtAlias(unittest.TestCase):
    def test_still_at_and_still(self):
        from bimja_unreal.core import shots
        a = shots.build_shot({"type": "still_at", "location": [0, 0, 160], "target": [1000, 0, 160], "name": "Door"})
        b = shots.build_shot({"type": "still", "location": [0, 0, 160], "target": [1000, 0, 160]})
        self.assertEqual(a["name"], "Door")
        self.assertEqual(a["keys"], b["keys"])

if __name__ == "__main__":
    unittest.main()
