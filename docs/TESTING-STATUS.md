# Testing status

Written without access to Unreal Engine. What has and has not been run:

| Part | Status |
|---|---|
| `core/` (selectors, rules, classifier, shot maths, sun position, presets, job plan, optimise planner) | Unit tested |
| `scripts/inspect_datasmith.py` | Tested on a small synthetic `.udatasmith` |
| Bridge request and result handling | Tested against a fake Remote Control server |
| Synthetic sample GLB | Generated and checked; classifier finds every category it should |
| Editor modules (`ue/`, `api.py`, `toolset.py`) | Import-tested with a stand-in `unreal` module only. **Not run in an editor.** |
| Toolset registration with Unreal MCP 5.9 / 5.8 | **Untested.** Follows Epic's documented Python toolset pattern, unchanged in 5.9 |
| Datasmith import, optimise (mesh sharing, small parts, LODs, packing), Nanite, materials, lighting, sequences, Movie Render Queue | **Untested in an editor** |
| `scripts/setup.ps1`, `scripts/encode-video.ps1` | **Not run**; PowerShell was not available |

## First run checklist
1. `scripts\setup.ps1 -CheckOnly` runs to the end and finds the engine.
2. The editor log shows "[BIMja] Registered BIMjaArchVizToolset with Unreal MCP." (5.8+).
3. `bimja_status` answers through MCP.
4. The synthetic sample imports with `import_gltf` and `data_centre_shots` builds shots.
5. A real `.udatasmith` runs (an export from an older, 5.6-era exporter may need re-exporting if
   5.9 refuses it) through `archviz_from_datasmith` to `save`.
6. `render_sequences` with `preview` writes frames.

## Selection tree check
1. After import, the `import` stage result's `selection_tree.differences` should be empty, and
   `mesh_actors_outside_tree` 0.
2. In the Outliner, expand the Datasmith scene actor and compare the top levels with the Navisworks
   selection tree.
3. If the tree is flat, check the Merge level used at export, and that the project's Datasmith import
   settings were not changed to a single actor or a Blueprint.

## First heavy-model run
1. Run `python scripts/inspect_datasmith.py <file>` first and keep its output.
2. After the flow, open `Saved/BIMja/<name>/optimise.json`:
   - `result.before` and `result.after`: mesh actors, unique meshes, triangles placed and stored,
     mesh size on disk.
   - `result.share.reverted` should be 0 or close to it; each revert is a swap whose bounds moved more
     than 5 mm, so it was undone. Many reverts mean the transform maths needs a fix.
   - `result.share.vertex_read_error`: if set, vertex sampling failed on this engine version and no
     meshes were shared (unless `trust_size` was on).
   - `left_out`: every item left out, with its label, folder and size. Check nothing needed is there.
3. In the level, hide and show a few shared items and compare with the export in Navisworks.
4. Check glass and other translucent items still render (they get LODs instead of Nanite).
5. If `pack` ran, check `instances.json` and that a packed item's name can still be found.

Expect fixes at steps 2 to 6: Unreal's Python API names differ between versions, and these
paths have fallbacks but have not been exercised.
