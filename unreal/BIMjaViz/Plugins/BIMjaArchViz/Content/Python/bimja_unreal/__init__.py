"""BIMja Unreal: arch viz workflow for BIM models in Unreal Engine.

core/  pure Python (no `unreal` import), unit tested outside the editor.
ue/    editor operations; imported only inside Unreal.
api.py one JSON-friendly function per tool, shared by the MCP toolset and the bridge.
"""
__version__ = "0.1.0"
