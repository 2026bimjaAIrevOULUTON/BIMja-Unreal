# BIMja Unreal

Arch viz for BIM models in Unreal Engine, built for data centre projects. Export a model from
Navisworks with Datasmith, give your agent (Claude Code, GitHub Copilot or another MCP client)
the path of the `.udatasmith` file, and it sets up the Unreal scene: import, Nanite, materials
by data centre rules, sun and sky or interior lighting, cameras and walkthrough sequences, and
Movie Render Queue renders when you ask for them.

Part of BIMja, alongside [BIMja Render](https://github.com/2026bimjaAIrevOULUTON/BIMja-Rendering-And-viz-platform-),
which renders in the browser.

**Status:** first version. The Python core and the bridge are unit tested; the editor side has not
yet been run in Unreal. See [docs/TESTING-STATUS.md](docs/TESTING-STATUS.md).

## How it works

```
Navisworks  --Datasmith exporter-->  Hall.udatasmith + Hall_Assets/
                                          |
agent  --MCP-->  Unreal Editor (BIMjaViz project, BIMja Arch Viz plugin)
                  archviz_from_datasmith("D:\Exports\Hall.udatasmith")
                  level > import > optimise > Nanite > material library > classify
                  > materials > pack > lighting > shots and sequences > save > (render on request)
```

- **Heavy models (hundreds of millions of triangles):** the optimise stage shares repeated
  geometry, leaves out very small parts and reports before and after counts. See
  `docs/HEAVY-MODELS.md`.
- **Unreal 5.9 (recommended) or 5.8:** Epic's built-in Unreal MCP server; the plugin registers the
  `BIMjaArchVizToolset`.
- **Unreal 5.4 to 5.7:** a small stdio MCP bridge talks to the editor through the Remote Control API.

## Quick start (Windows)

1. Install Unreal Engine 5.9 from the Epic Games Launcher, and the matching Datasmith Exporter for
   Navisworks. Twinmotion's bundled engine cannot be used.
2. `powershell -ExecutionPolicy Bypass -File scripts\setup.ps1 -CheckOnly`, then without
   `-CheckOnly` to install what is missing (it asks first).
3. Open `unreal\BIMjaViz\BIMjaViz.uproject`.
4. Start your agent in this folder and give it the `.udatasmith` path.

Details: [docs/SETUP-WINDOWS.md](docs/SETUP-WINDOWS.md). For agents: [AGENTS.md](AGENTS.md).

## Repository

| Path | What it is |
|---|---|
| `unreal/BIMjaViz/` | Unreal project template with render-ready settings |
| `unreal/BIMjaViz/Plugins/BIMjaArchViz/` | The plugin: Python toolset and pipeline |
| `.../bimja_unreal/core/` | Engine-free logic: selectors, material rules, data centre classifier, shot maths, sun position, presets |
| `.../bimja_unreal/ue/` | Editor code: import, Nanite, materials, lighting, cameras, sequences, Movie Render Queue |
| `bridge/` | stdio MCP bridge for Unreal 5.4 to 5.7 |
| `scripts/` | Full-stack setup, MP4 encoding, project data guard |
| `samples/` | Public synthetic data centre generator (glTF) |
| `config/` | Example material rules and job options |
| `docs/` | Setup, workflow, data centre defaults, Datasmith notes, MCP, testing status |
| `tests/` | Unit tests (`python -m unittest discover -s tests`) |

## Project data

Client and employer models, exports and renders never go into this repository. The `.gitignore`
blocks model and render formats, and `scripts/check_no_project_data.py` runs in CI. Use the
synthetic sample for anything shared.
