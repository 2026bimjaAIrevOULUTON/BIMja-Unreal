"""Import the editor-side modules with a stand-in `unreal` module, to catch syntax and import
errors without Unreal. This does not prove they work in the editor."""
import os
import sys
import types
import unittest
from unittest import mock

PY = os.path.join(os.path.dirname(__file__), "..", "unreal", "BIMjaViz", "Plugins", "BIMjaArchViz", "Content", "Python")


class _Base:
    pass


def fake_unreal():
    m = mock.MagicMock(name="unreal")
    m.ToolsetDefinition = _Base
    m.uclass = lambda *a, **k: (lambda c: c)
    return m


class ImportSmoke(unittest.TestCase):
    def test_imports(self):
        tr = types.ModuleType("toolset_registry")
        tr.tool_call = lambda *a, **k: (a[0] if a and callable(a[0]) else (lambda f: f))
        with mock.patch.dict(sys.modules, {"unreal": fake_unreal(), "toolset_registry": tr}):
            sys.path.insert(0, PY)
            try:
                for name in [k for k in list(sys.modules) if k.startswith("bimja_unreal")]:
                    del sys.modules[name]
                import bimja_unreal.api as api
                import bimja_unreal.toolset as toolset
                import bimja_unreal.ue.pipeline  # noqa: F401
                import bimja_unreal.ue.optimise  # noqa: F401
                import bimja_unreal.ue.tree  # noqa: F401
                self.assertIn("archviz_from_datasmith", api.TOOLS)
                for t in ("optimise_scene", "restore_left_out", "pack_instances", "selection_tree"):
                    self.assertIn(t, api.TOOLS)
                    self.assertTrue(hasattr(toolset.BIMjaArchVizToolset, t))
                self.assertTrue(hasattr(toolset.BIMjaArchVizToolset, "archviz_from_datasmith"))
                for t in api.TOOLS:
                    self.assertTrue(callable(api.TOOLS[t]))
            finally:
                sys.path.remove(PY)


if __name__ == "__main__":
    unittest.main()
