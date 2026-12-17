"""The optimise planner (pure Python) and the offline Datasmith inspector."""
import os
import random
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(__file__)
PY = os.path.join(HERE, "..", "unreal", "BIMjaViz", "Plugins", "BIMjaArchViz", "Content", "Python")
sys.path.insert(0, PY)
from bimja_unreal.core import optimise as o  # noqa: E402
from bimja_unreal.core import job  # noqa: E402


def _box(pts):
    return {"min": [min(p[i] for p in pts) for i in range(3)], "max": [max(p[i] for p in pts) for i in range(3)]}


def _mesh(seed, n=200):
    r = random.Random(seed)
    return [[r.uniform(0, 60), r.uniform(0, 120), r.uniform(0, 220)] for _ in range(n)]


def _copy(pts, k, t):
    L = {"yaw": 90.0 * k, "translation": t}
    return [o.apply(L, p) for p in pts]


class Options(unittest.TestCase):
    def test_auto_follows_item_count(self):
        self.assertEqual(o.options({"preset": "auto"}, 10)["preset"], "none")
        self.assertEqual(o.options(None, 50001)["preset"], "light")

    def test_presets_match_bimja_render(self):
        self.assertEqual(o.options({"preset": "light"})["min_size_cm"], 5.0)
        s = o.options({"preset": "strong"})
        self.assertEqual((s["min_size_cm"], s["nanite_keep_percent"]), (15.0, 0.5))

    def test_explicit_values_win(self):
        r = o.options({"preset": "light", "min_size_cm": 8, "drop": "delete"})
        self.assertEqual((r["min_size_cm"], r["drop"]), (8.0, "delete"))

    def test_bad_values(self):
        for bad in ({"preset": "huge"}, {"drop": "move"}, {"min_size_cm": -1}, {"nanite_keep_percent": 2}):
            with self.assertRaises(ValueError):
                o.options(bad)

    def test_pack_threshold(self):
        self.assertFalse(o.should_pack("auto", 100000))
        self.assertTrue(o.should_pack("auto", 100001))
        self.assertTrue(o.should_pack(True, 3))
        self.assertFalse(o.should_pack("off", 10 ** 6))

    def test_job_plan(self):
        self.assertEqual(job.plan_job("C:/x/A.udatasmith")["optimise"], {"preset": "auto"})
        self.assertEqual(job.plan_job("C:/x/A.udatasmith", {"optimise": "strong"})["optimise"], {"preset": "strong"})
        self.assertFalse(job.plan_job("C:/x/A.udatasmith", {"optimise": False})["optimise"]["share"])
        st = job.STAGES
        self.assertLess(st.index("import"), st.index("optimise"))
        self.assertLess(st.index("optimise"), st.index("nanite"))
        self.assertLess(st.index("materials"), st.index("pack"))


class Sharing(unittest.TestCase):
    def _run(self, meshes, trust=False, unreadable=()):
        pts = {m["id"]: m.pop("pts") for m in meshes}

        def points(mid):
            if mid in unreadable:
                return None
            idx = o.sample_indices(len(pts[mid]))
            return [pts[mid][i] for i in idx]
        sh = o.Sharer(points, trust_size=trust)
        return [sh.add(m) for m in meshes], pts, sh

    def _info(self, mid, p, mats=("steel",)):
        return {"id": mid, "verts": len(p), "tris": len(p) * 2, "materials": list(mats), "box": _box(p), "pts": p}

    def test_moved_and_turned_copies_are_found_exactly(self):
        base = _mesh(1)
        meshes = [self._info("proto", base)]
        for k in range(4):
            meshes.append(self._info(f"copy{k}", _copy(base, k, [1000.0 * k, 37.5, 12.0])))
        hits, pts, sh = self._run(meshes)
        self.assertIsNone(hits[0])
        for k in range(4):
            proto, L, verified = hits[k + 1]
            self.assertEqual(proto, "proto")
            self.assertTrue(verified)
            # every vertex, not only the samples, lands where the copy's vertex is
            for p, m in zip(pts["proto"], pts[f"copy{k}"]):
                q = o.apply(L, p)
                for i in range(3):
                    self.assertAlmostEqual(q[i], m[i], places=6)

    def test_a_different_shape_of_the_same_size_is_kept(self):
        base = _mesh(2)
        other = [list(p) for p in base]
        mid = len(other) // 2
        other[mid] = [other[mid][0] + 0.5, other[mid][1], other[mid][2]]   # one vertex moved 5 mm, box unchanged
        strip = lambda d: {k: v for k, v in d.items() if k != "pts"}  # noqa: E731
        sh = o.Sharer(lambda m: {"a": base, "b": other}[m])               # reader returns every vertex
        self.assertIsNone(sh.add(strip(self._info("a", base))))
        self.assertIsNone(sh.add(strip(self._info("b", other))))

    def test_different_materials_never_share(self):
        base = _mesh(3)
        hits, _, _ = self._run([self._info("a", base, ("steel",)), self._info("b", _copy(base, 0, [500, 0, 0]), ("glass",))])
        self.assertEqual(hits, [None, None])

    def test_unreadable_vertices_need_trust_size(self):
        base = _mesh(4)
        mk = lambda: [self._info("a", base), self._info("b", _copy(base, 0, [300, 0, 0]))]  # noqa: E731
        hits, _, _ = self._run(mk(), unreadable={"a", "b"})
        self.assertEqual(hits, [None, None])
        hits, _, sh = self._run(mk(), trust=True, unreadable={"a", "b"})
        self.assertEqual(hits[1][0], "a")
        self.assertFalse(hits[1][2])
        self.assertEqual(sh.checked_by_size_only, 1)

    def test_trust_size_never_accepts_a_turn(self):
        base = _mesh(5)
        hits, _, _ = self._run([self._info("a", base), self._info("b", _copy(base, 1, [0, 0, 0]))],
                               trust=True, unreadable={"a", "b"})
        self.assertEqual(hits, [None, None])

    def test_samples(self):
        self.assertEqual(o.sample_indices(5), [0, 1, 2, 3, 4])
        idx = o.sample_indices(1000)
        self.assertEqual((idx[0], idx[-1]), (0, 999))
        self.assertLessEqual(len(idx), o.SAMPLES)


class Planning(unittest.TestCase):
    def test_drops_by_largest_side(self):
        items = [{"box": {"min": [0, 0, 0], "max": [3, 2, 1]}}, {"box": {"min": [0, 0, 0], "max": [3, 2, 40]}}]
        self.assertEqual(o.plan_drops(items, 5), [0])
        self.assertEqual(o.plan_drops(items, 0), [])

    def test_pack_groups_need_mesh_and_materials_to_agree(self):
        e = [{"mesh": "/m/a", "materials": ["x"]}, {"mesh": "/m/a", "materials": ["x"]},
             {"mesh": "/m/a", "materials": ["y"]}, {"mesh": "/m/b", "materials": ["x"]}]
        self.assertEqual(o.pack_groups(e), {("", "/m/a", ("x",)): [0, 1]})

    def test_pack_groups_stay_under_their_parent_in_the_tree(self):
        e = [{"parent": "Hall A", "mesh": "/m/r", "materials": []}, {"parent": "Hall A", "mesh": "/m/r", "materials": []},
             {"parent": "Hall B", "mesh": "/m/r", "materials": []}, {"parent": "Hall B", "mesh": "/m/r", "materials": []},
             {"parent": "Hall B", "mesh": "/m/r", "materials": []}]
        self.assertEqual(o.pack_groups(e), {("Hall A", "/m/r", ()): [0, 1], ("Hall B", "/m/r", ()): [2, 3, 4]})

    def test_counts_and_summary(self):
        before = o.counts(["a", "b", "c"], {"a": 100, "b": 100, "c": 5})
        after = o.counts(["a", "a"], {"a": 100})
        self.assertEqual(before, {"mesh_actors": 3, "unique_meshes": 3, "triangles_placed": 205, "triangles_stored": 205})
        self.assertEqual(after["triangles_stored"], 100)
        text = o.summary(before, after, 1, 1, o.options({"preset": "light"}))
        self.assertIn("1 items under 5 cm left out (hidden, reversible)", text)


class Inspector(unittest.TestCase):
    def test_counts_shared_meshes_sizes_and_hashes(self):
        xml = """<?xml version="1.0"?>
<DatasmithUnrealScene>
 <Version>8</Version><SDKVersion>5.9.0</SDKVersion><Host>Navisworks</Host>
 <StaticMesh name="m1" label="Rack"><file path="M_files/m1.udsmesh"/><Size a="1" x="60" y="120" z="220"/><Hash value="aa"/><Material id="0" name="s"/></StaticMesh>
 <StaticMesh name="m2" label="Rack"><file path="M_files/m2.udsmesh"/><Size a="1" x="60" y="120" z="220"/><Hash value="aa"/></StaticMesh>
 <StaticMesh name="m3" label="Bolt"><file path="M_files/m3.udsmesh"/><Size a="1" x="1" y="1" z="3"/><Hash value="bb"/></StaticMesh>
 <ActorMesh name="a1" label="Rack 1"><mesh name="m1"/></ActorMesh>
 <ActorMesh name="a2" label="Rack 2"><mesh name="m1"/></ActorMesh>
 <ActorMesh name="a3" label="Rack 3"><mesh name="m2"/></ActorMesh>
 <Actor name="g" label="Group"><children><ActorMesh name="a4" label="Bolt"><mesh name="m3"/></ActorMesh></children></Actor>
 <MetaData name="md1" reference="Actor.a1"><KeyValueProperty name="Item_Name" type="String" val="Rack"/></MetaData>
</DatasmithUnrealScene>"""
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "Sample.udatasmith")
            with open(p, "w") as f:
                f.write(xml)
            os.makedirs(os.path.join(d, "M_files"))
            with open(os.path.join(d, "M_files", "m1.udsmesh"), "wb") as f:
                f.write(b"x" * 1000)
            out = subprocess.run([sys.executable, "-I", os.path.join(HERE, "..", "scripts", "inspect_datasmith.py"),
                                  p, "--json"], capture_output=True, text=True, check=True).stdout
        import json
        r = json.loads(out)
        self.assertEqual((r["static_meshes"], r["mesh_actors"]), (3, 4))
        self.assertEqual(r["actors_on_a_shared_mesh"], 2)
        self.assertEqual(r["meshes_with_identical_content"], 2)
        self.assertEqual((r["meshes_under_5_cm"], r["meshes_under_15_cm"]), (1, 1))
        self.assertEqual(r["mesh_files_missing"], 2)
        self.assertEqual(r["metadata_blocks"], 1)
        self.assertTrue(any("share a mesh" in line or "shares meshes" in line for line in r["reading"]))
        t = r["selection_tree"]
        self.assertEqual((t["depth"], t["top_level_count"]), (2, 4))
        self.assertEqual(t["levels"][1], {"depth": 2, "nodes": 1, "mesh_actors": 1})


class Tree(unittest.TestCase):
    XML = """<?xml version="1.0"?>
<DatasmithUnrealScene>
 <Host>Navisworks</Host>
 <StaticMesh name="m1" label="Rack"><file path="m1.udsmesh"/></StaticMesh>
 <Actor name="site" label="Site">
  <children>
   <Actor name="hall" label="Data Hall 1">
    <children>
     <ActorMesh name="r1" label="Rack A01"><mesh name="m1"/></ActorMesh>
     <ActorMesh name="r2" label="Rack A02"><mesh name="m1"/></ActorMesh>
    </children>
   </Actor>
   <ActorMesh name="gen" label="Generator 1"><mesh name="m1"/></ActorMesh>
  </children>
 </Actor>
 <Actor name="roads" label="Roads"/>
 <MetaData name="md" reference="Actor.r1"><KeyValueProperty name="Item_Name" val="Rack"/></MetaData>
</DatasmithUnrealScene>"""

    def test_tree_from_file(self):
        from bimja_unreal.core import tree
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "T.udatasmith")
            with open(p, "w") as f:
                f.write(self.XML)
            t = tree.from_udatasmith(p)
        self.assertEqual(t["top_level"], ["Site", "Roads"])
        self.assertEqual((t["depth"], t["nodes"], t["mesh_actors"]), (3, 6, 3))
        self.assertEqual([lv["nodes"] for lv in t["levels"]], [2, 2, 2])

    def test_compare(self):
        from bimja_unreal.core import tree
        a = {"depth": 3, "top_level_count": 2, "mesh_actors": 3}
        self.assertEqual(tree.compare(a, dict(a)), [])
        notes = tree.compare(a, {"depth": 1, "top_level_count": 3, "mesh_actors": 3})
        self.assertEqual(len(notes), 2)
        self.assertIn("depth: 3 in the export, 1 in Unreal", notes)


if __name__ == "__main__":
    unittest.main()
