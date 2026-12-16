# Testing status

Written without access to Unreal Engine. What has and has not been run:

| Part | Status |
|---|---|
| `core/` (selectors, rules, classifier, shot maths, sun position, presets, job plan) | Unit tested, 29 tests |
| Bridge request and result handling | Tested against a fake Remote Control server |
| Synthetic sample GLB | Generated and checked; classifier finds every category it should |
| Editor modules (`ue/`, `api.py`, `toolset.py`) | Import-tested with a stand-in `unreal` module only. **Not run in an editor.** |
| Toolset registration with Unreal MCP 5.9 / 5.8 | **Untested.** Follows Epic's documented Python toolset pattern, unchanged in 5.9 |
| Datasmith import, Nanite, materials, lighting, sequences, Movie Render Queue | **Untested in an editor** |
| `scripts/setup.ps1`, `scripts/encode-video.ps1` | **Not run**; PowerShell was not available |

## First run checklist
1. `scripts\setup.ps1 -CheckOnly` runs to the end and finds the engine.
2. The editor log shows "[BIMja] Registered BIMjaArchVizToolset with Unreal MCP." (5.8+).
3. `bimja_status` answers through MCP.
4. The synthetic sample imports with `import_gltf` and `data_centre_shots` builds shots.
5. A real `.udatasmith` runs (an export from an older, 5.6-era exporter may need re-exporting if
   5.9 refuses it) through `archviz_from_datasmith` to `save`.
6. `render_sequences` with `preview` writes frames.

Expect fixes at steps 2 to 6: Unreal's Python API names differ between versions, and these
paths have fallbacks but have not been exercised.
