# MCP connection

## Unreal Engine 5.9 (recommended) and 5.8
Epic's Unreal MCP plugin (`ModelContextProtocol`) runs an MCP server inside the editor at
`http://127.0.0.1:8000/mcp` (Streamable HTTP, this PC only, no authentication). The BIMja plugin
registers **BIMjaArchVizToolset** with it through Python on editor start.

- Claude Code: `.mcp.json` in this repo.
- VS Code / GitHub Copilot: `.vscode/mcp.json`:
  `{"servers": {"unreal": {"type": "http", "url": "http://127.0.0.1:8000/mcp"}}}`
- Others: Editor Preferences > Agentic Workflows > Model Context Protocol > Generate Client Config,
  or the console command `ModelContextProtocol.GenerateClientConfig ClaudeCode`.

Changes from 5.8 to 5.9 that matter here (from Epic's 5.9 docs and release notes): the plugin is
enabled by default; the address, transport and Python toolset pattern are unchanged; tools can
declare Read, Write or Execute access (read-only BIMja tools are marked Read); long calls can send
progress heartbeats if the client passes a `progressToken`; and the editor's Python is 3.13.
Many of Epic's own toolsets are still marked experimental.

The server exposes meta-tools: `list_toolsets`, `describe_toolsets`, `describe_tools`,
`call_tool`. Calls run one at a time on the editor's main thread, and some clients give up after
about two minutes, which is why the long flow runs as a background job with `job_status`.
After changing the Python toolset, run `ModelContextProtocol.RefreshTools` or restart the editor.

## Unreal Engine 5.4 to 5.7
`bridge/bimja_unreal_bridge.py` is a stdio MCP server. It sends each call to the editor's Remote
Control API (`PUT http://127.0.0.1:30010/remote/object/call`, function `ExecutePythonCommandEx`)
and runs the same BIMja Python API. Enable the Remote Control API plugin, then start its web
server: in the Output Log's Cmd bar run `WebControl.StartServer` (once per session), or
`WebControl.EnableServerOnStartup` so it starts whenever the project opens. Enabling the plugin
alone does not start the server. Check the connection:
```powershell
bridge\.venv\Scripts\python.exe bridge\bimja_unreal_bridge.py --check
```
The bridge refuses any host other than this PC.
