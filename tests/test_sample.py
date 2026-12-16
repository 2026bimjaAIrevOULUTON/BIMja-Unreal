import json
import os
import struct
import sys
import tempfile
import unittest

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "samples"))
sys.path.insert(0, os.path.join(HERE, "..", "unreal", "BIMjaViz", "Plugins", "BIMjaArchViz", "Content", "Python"))
import make_synthetic_datacentre as sample  # noqa: E402
from bimja_unreal.core import datacentre  # noqa: E402


class SampleTests(unittest.TestCase):
    def test_glb_is_valid_and_classifies(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "dc.glb")
            n = sample.write_glb(path, sample.build())
            data = open(path, "rb").read()
        magic, ver, total = struct.unpack("<4sII", data[:12])
        self.assertEqual((magic, ver, total), (b"glTF", 2, len(data)))
        jlen, jtype = struct.unpack("<I4s", data[12:20])
        gltf = json.loads(data[20:20 + jlen])
        self.assertEqual(len(gltf["nodes"]), n)
        items = [{"label": nd["name"], "mesh": "", "path": "", "materials": [],
                  "meta": nd.get("extras", {})} for nd in gltf["nodes"]]
        cats, _ = datacentre.classify(items)
        for need in ("rack", "generator", "chiller", "cooling_unit", "glass", "cable_tray", "electrical"):
            self.assertTrue(cats.get(need), f"{need} not found in sample")


if __name__ == "__main__":
    unittest.main()
