# AGENTS.md: driving BIMja Unreal

This repo turns a BIM model exported from Navisworks with Datasmith into a lit, materialled,
camera-ready Unreal Engine scene for data centre presentations. Any coding agent (Claude Code,
GitHub Copilot, Codex, Cursor) can drive it through MCP. Read this file first.

## The one-input flow

The user gives you **one thing: the path of a `.udatasmith` file** on their PC, for example
`D:\Exports\Hall.udatasmith`. From that you set everything up:

1. **Check the setup.** If this PC has not been set up yet (no `unreal/BIMjaViz/Saved/bimja-setup.json`),
   run the full-stack setup check first:
   `powershell -ExecutionPolicy Bypass -File scripts\setup.ps1 -CheckOnly`
   Show the user the "Steps for you" list. Run it again without `-CheckOnly` only after the user
   says yes, because it can install FFmpeg, Python and the bridge environment and edits the
   `.uproject`. Steps marked as theirs (Epic Games Launcher sign-in, engine download, the Navisworks
   Datasmith exporter) stay theirs.
2. **Open the editor.** Unreal Engine 5.9 is the target (5.8 works the same; 5.4 to 5.7 use the
   bridge). Ask the user to open `unreal/BIMjaViz/BIMjaViz.uproject` (or launch it with
   `UnrealEditor.exe <path to .uproject>`). Wait until the MCP server answers: `bimja_status`.
3. **Run the flow:** `archviz_from_datasmith` with `datasmith_path` set to the user's path. Leave
   `options` empty unless the user asked for something (see `config/job-options.example.json`).
   It returns a `job_id` straight away and works in the background so the MCP call does not time out.
4. **Follow progress:** call `job_status` every 20 to 60 seconds. Stages, in order:
   `level, import, optimise, nanite, library, classify, materials, pack, lighting, shots, save, render`.
   A large export (several hundred MB) can take a long time at `import`; that is normal.
5. **Report** to the user from the job result: the optimise summary (before and after counts, items
   left out), items imported, what the data centre classifier
   found (racks, generators, chillers...), how many items got a material and how many fell to the
   default, the shots created and any skipped (with the reason), and the level path.
6. **Tune if asked:** `metadata_keys` and `find_actors` to see what the model holds; a rules file
   for `apply_material_rules`; `setup_lighting` with another preset or a real site location and
   date; `create_shot` for an extra camera.
7. **Render only when the user asks**, with `render_sequences`. Start with `preview`, then
   `final_lumen`, `final_4k_lumen` or `stills_path_tracer`. Poll `render_status`. Frames land in
   `unreal/BIMjaViz/Saved/BIMjaRenders/<name>/<shot>/`; `scripts\encode-video.ps1` makes an MP4.

## Connecting

| Engine | MCP route | Client config |
|---|---|---|
| 5.9 (recommended) or 5.8 | Epic's built-in Unreal MCP plugin, HTTP `http://127.0.0.1:8000/mcp` | `.mcp.json` in this repo |
| 5.4 to 5.7 | `bridge/bimja_unreal_bridge.py` (stdio) over the Remote Control API on port 30010; start its server with `WebControl.StartServer` (or `WebControl.EnableServerOnStartup`) in the editor console | written by `scripts/setup.ps1` to `.mcp.local.json` |

With Unreal MCP, tools are found through the meta-tools `list_toolsets`, `describe_toolsets`,
`describe_tools` and `call_tool`. Our toolset is **BIMjaArchVizToolset**. See `docs/MCP.md`.

## Tools

All tools return JSON. Object arguments (`options`, `spec`, `overrides`, `select`, `rules`) are
passed as JSON strings.

| Tool | What it does |
|---|---|
| `archviz_from_datasmith(datasmith_path, options)` | The whole flow in one call; returns a job id |
| `job_status(job_id)` | Progress and result of a job (empty id = latest) |
| `bimja_status()` | Engine version, level, mesh actor count, jobs, presets |
| `import_datasmith(datasmith_path, destination, include_lights, include_cameras)` | Import only |
| `reimport_datasmith(scene_asset)` | Reimport after a new export; rerun materials afterwards |
| `import_gltf(file_path, destination)` | Import a glTF, used for the public synthetic sample |
| `metadata_keys(limit)` | Datasmith metadata keys found on the model, with examples |
| `classify_model()` | Count items per data centre category |
| `find_actors(select, limit)` | Actors matching a select object |
| `create_material_library(folder, overwrite)` | Build the BIMja material instances |
| `apply_material_rules(rules, dry_run)` | `"datacentre"`, a rules file path or JSON; try `dry_run` first |
| `export_material_rules(path)` | Write the default data centre rules to a file to edit |
| `setup_lighting(preset, overrides, interior_select)` | `exterior_day`, `exterior_overcast`, `exterior_dusk`, `interior_data_hall` |
| `create_shot(spec)` | One camera and Level Sequence: `hero`, `aerial`, `orbit`, `still_at`, `walkthrough`, `aisle_walk`, `aisle_end_still` |
| `data_centre_shots()` | The standard data centre shot list for the current model |
| `render_sequences(sequences, preset, output_dir, overrides)` | Queue Movie Render Queue jobs |
| `render_status(output_dir)` | Render progress |
| `save_all()` | Save dirty levels and assets |
| `optimise_scene(options, content_folder)` | Share repeated geometry and leave out small parts on the open level; writes `optimise.json` |
| `restore_left_out()` | Show every item the optimise step hid |
| `pack_instances(force)` | Turn repeated actors into instanced components (auto above 100,000 mesh actors), grouped under their parent in the selection tree; writes `instances.json` |
| `selection_tree(datasmith_path)` | Check the Navisworks selection tree in the Outliner; with the path, compare it with the export |

Select objects, rule files and shot specs are documented in `docs/ARCHVIZ-WORKFLOW.md`.

## Selection tree

Datasmith brings the Navisworks selection tree into the level as actors attached under one
Datasmith scene actor, so the Outliner shows the same tree, down to the Merge level chosen at export
(below it, items are combined into one mesh). The flow keeps that tree: the import asks for one actor
per node, left-out parts stay hidden in place, and packing groups only items under the same parent and
attaches each group there. The `import` stage result has `selection_tree` with the depth and
top-level count in the export and in Unreal, and any differences; report those to the user.

## Heavy models

For a very large export, the flow's `optimise` stage runs by default (`"auto"`): it shares repeated
geometry, hides parts under 5 cm once the model has more than 50,000 items, and reports before and
after counts. Tell the user what was left out; `restore_left_out` brings it back. Use
`"optimise": "strong"` only if the user asks for a lighter scene, and `"optimise": "off"` to skip it.
Before a second export, `python scripts/inspect_datasmith.py <file>` shows whether copies already
share a mesh. Details: `docs/HEAVY-MODELS.md`.

## Data centre defaults

The classifier and material rules know these categories by Navisworks/Revit names and metadata:
racks and cabinets, aisle containment and glass, CRAH/CRAC and fan walls, AHUs, chillers,
generators, UPS/switchgear/PDUs/batteries, busway, cable tray, conduit, fire protection,
chilled and condenser water pipes, ductwork, raised floor, ceilings, lights, doors, louvres,
cladding, roof, structure, floors, walls, roads, paving, landscape and fences. The shot list is:
approach, aerial, orbit, plant yard, data hall aisle, aisle walk, electrical room and cooling.
Shots whose content is missing are skipped and reported. See `docs/DATA-CENTRE-SHOWCASE.md`.

## Licence

The Unreal Engine EULA (version last updated December 10, 2026) counts use through an AI agent
that the user sets up or starts as the user's own use, bound by the same agreement. An agent
working in this repo therefore acts under the user's Unreal Engine licence and its terms.
Accepting the EULA, and any other Epic terms, is the user's step, never the agent's.

## Rules

- **Client or employer project data never goes into this repository** or anywhere public:
  no models, Datasmith exports, renders, screenshots, project names or metadata values. Use the
  synthetic sample (`samples/make_synthetic_datacentre.py`) for anything shared. Run
  `python scripts/check_no_project_data.py` before every commit; keep protected names in a
  local, untracked `.nda-terms` file.
- Ask the user before installing anything on their PC or changing their engine install.
  Epic account sign-in, engine downloads, licence terms and the Navisworks exporter are the user's
  to do.
- Do not render without being asked; a 4K Path Tracer pass can take hours.
- Rerunning a stage is safe: BIMja lights and cameras are tagged `BIMja` and replaced, imported
  geometry is left alone.
- Work on a branch and open a draft pull request. Merge pull requests only when the owner asks.
- Mark anything you could not test in an editor as untested.
