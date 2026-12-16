#!/usr/bin/env python3
"""BIMja Unreal bridge: a stdio MCP server for engines without Unreal MCP (5.4 to 5.7), or for
clients that only speak stdio.

It reaches the editor through the Remote Control API (plugin "Remote Control API", HTTP on
127.0.0.1:30010) and runs the BIMja Python API inside the editor with
PythonScriptLibrary.ExecutePythonCommandEx. The editor must be running with the BIMjaViz project.

    python bridge/bimja_unreal_bridge.py            # MCP over stdio
    python bridge/bimja_unreal_bridge.py --check    # is the editor reachable?

Environment: BIMJA_UNREAL_RC (default http://127.0.0.1:30010).
"""
import json
import os
import sys
import urllib.error
import urllib.request

RC = os.environ.get("BIMJA_UNREAL_RC", "http://127.0.0.1:30010").rstrip("/")
MARK = "BIMJA_RESULT:"
TIMEOUT = float(os.environ.get("BIMJA_UNREAL_TIMEOUT", "110"))


class BridgeError(RuntimeError):
    pass


def _put(path, body, timeout=TIMEOUT):
    if not RC.startswith(("http://127.0.0.1", "http://localhost", "http://[::1]")):
        raise BridgeError("the bridge only talks to an editor on this PC (127.0.0.1)")
    req = urllib.request.Request(RC + path, data=json.dumps(body).encode(), method="PUT",
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode() or "{}")
    except urllib.error.URLError as e:
        raise BridgeError(f"Unreal Editor is not reachable at {RC} ({e}). Open the BIMjaViz project "
                          "enable the Remote Control API plugin, and run WebControl.StartServer in the editor's "
                          "Output Log Cmd bar (or WebControl.EnableServerOnStartup to keep it on).") from None


def python_command(code):
    return {"objectPath": "/Script/PythonScriptPlugin.Default__PythonScriptLibrary",
            "functionName": "ExecutePythonCommandEx",
            "parameters": {"PythonCommand": code, "ExecutionMode": "ExecuteFile",
                           "FileExecutionScope": "Public"},
            "generateTransaction": False}


def tool_code(name, args):
    payload = json.dumps({"name": name, "args": args or {}})
    return ("import json\n"
            "import bimja_unreal.api as _bimja\n"
            f"_req = json.loads({payload!r})\n"
            "try:\n"
            "    _res = {'ok': True, 'result': _bimja.call(_req['name'], _req['args'])}\n"
            "except Exception as _e:\n"
            "    _res = {'ok': False, 'error': str(_e)}\n"
            f"print({MARK!r} + json.dumps(_res, default=str))\n")


def parse_result(resp):
    for entry in resp.get("LogOutput") or []:
        out = entry.get("Output", "")
        if out.startswith(MARK):
            data = json.loads(out[len(MARK):])
            if not data.get("ok"):
                raise BridgeError(data.get("error", "tool failed"))
            return data["result"]
    raise BridgeError("no result from the editor. Is the BIMja Arch Viz plugin enabled? Editor said: "
                      + json.dumps(resp)[:500])


def call(name, args=None):
    return parse_result(_put("/remote/object/call", python_command(tool_code(name, args))))


def check():
    return call("status")


def serve():
    from mcp.server.fastmcp import FastMCP

    mcp = FastMCP("bimja-unreal")

    @mcp.tool()
    def archviz_from_datasmith(datasmith_path: str, options: dict | None = None) -> dict:
        """Run the whole data centre arch viz flow on one .udatasmith file: level, import, Nanite,
        materials, lighting, cameras and sequences. Returns a job id; poll job_status."""
        return call("archviz_from_datasmith", {"datasmith_path": datasmith_path, "options": options})

    @mcp.tool()
    def job_status(job_id: str = "") -> dict:
        """Progress of a job started by archviz_from_datasmith."""
        return call("job_status", {"job_id": job_id})

    @mcp.tool()
    def bimja_status() -> dict:
        """Engine version, level, mesh actors, jobs and presets."""
        return call("status")

    @mcp.tool()
    def bimja_tool(tool: str, args: dict | None = None) -> dict:
        """Call any other BIMja tool by name: import_datasmith, reimport_datasmith, import_gltf,
        enable_nanite, metadata_keys, classify_model, find_actors, create_material_library,
        apply_material_rules, export_material_rules, setup_lighting, create_shot,
        data_centre_shots, render_sequences, render_status, save_all. Arguments as in AGENTS.md."""
        return call(tool, args or {})

    mcp.run()


if __name__ == "__main__":
    if "--check" in sys.argv:
        try:
            print(json.dumps(check(), indent=2))
        except BridgeError as e:
            print(f"not ready: {e}")
            sys.exit(1)
    else:
        serve()
