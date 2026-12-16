"""Runs when the editor starts with the BIMja Arch Viz plugin enabled.

Registers the BIMja toolset with Unreal MCP (Unreal 5.8+). On older engines the Python API
still loads, and the bridge in bridge/ reaches it through the Remote Control API.
"""
import unreal

try:
    from toolset_registry.registration import Registration
except ImportError:
    Registration = None

if Registration is None:
    unreal.log("[BIMja] Unreal MCP toolset registry not available (needs Unreal 5.8+ with the Unreal MCP "
               "plugin). The BIMja Python API is loaded; use the Remote Control bridge.")
else:
    from bimja_unreal.toolset import BIMjaArchVizToolset

    _registration = Registration([BIMjaArchVizToolset])
    _registration.register()
    if unreal.ToolsetRegistry.is_toolset_class_registered(BIMjaArchVizToolset):
        unreal.log("[BIMja] Registered BIMjaArchVizToolset with Unreal MCP.")
    else:
        unreal.log_warning("[BIMja] BIMjaArchVizToolset was not registered.")
