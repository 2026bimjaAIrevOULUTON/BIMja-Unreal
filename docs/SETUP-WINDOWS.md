# Setting up BIMja Unreal on Windows

## What you need

| Item | Version | Who installs it |
|---|---|---|
| Unreal Engine | **5.9 recommended** (5.8 also has built-in MCP); 5.4 to 5.7, including 5.6, work through the bridge | You, from the Epic Games Launcher |
| Datasmith Exporter for Navisworks | Same version as your Unreal Engine | You, from Epic's exporter page |
| GPU | NVIDIA RTX 20-series or later, AMD RX 6000 or later, 8 GB video memory or more | Already in the PC |
| FFmpeg | Any recent build (optional, for MP4) | `scripts/setup.ps1`, after you say yes |
| Python 3.10+ | Only for the 5.4 to 5.7 bridge | `scripts/setup.ps1`, after you say yes |

Twinmotion is not enough. Twinmotion installs its own copy of Unreal Engine (shown in the launcher
as "Internal, Installed separately, Editor not built"), and that copy has no editor you can open.
Install the full Unreal Engine separately.

## Steps

1. **Install Unreal Engine.** Epic Games Launcher > Unreal Engine > Library > Engine Versions > `+`,
   pick 5.9, review and accept Epic's licence agreement yourself, then Install. In Options you can leave out platforms you do not need (Android,
   iOS, Linux) and "Editor symbols for debugging" to save disk space. Allow 60 GB or more.
   The Fab plugin is optional (for scanned materials); Quixel Bridge is not needed.
2. **Install the Navisworks exporter** that matches the engine version (5.9 exporter for 5.9) if
   Epic offers it; otherwise use the newest one available. Close Navisworks first.
   An export made with an older exporter usually imports into a newer engine; if it does not,
   export again with the matching exporter.
3. **Clone this repo** and run the setup check:
   ```powershell
   git clone https://github.com/2026bimjaAIrevOULUTON/BIMja-Unreal
   cd BIMja-Unreal
   powershell -ExecutionPolicy Bypass -File scripts\setup.ps1 -CheckOnly
   ```
   Then run it without `-CheckOnly` to fix what it found. It asks before every install.
4. **Open the project:** double-click `unreal\BIMjaViz\BIMjaViz.uproject`. The first open compiles
   shaders and can take 10 to 30 minutes.
5. **Check the plugins** in Edit > Plugins: Datasmith Importer, Python Editor Script Plugin, Editor
   Scripting Utilities, Movie Render Queue, Sun Position Calculator, Remote Control API, BIMja Arch
   Viz, and on 5.8+ Unreal MCP (Model Context Protocol; enabled by default in 5.9). Restart if you enable any.
6. **Connect your agent.**
   - 5.8+: Edit > Editor Preferences > Agentic Workflows > Model Context Protocol, make sure the
     server is running on port 8000. Claude Code reads `.mcp.json` in this repo. For other clients
     use "Generate Client Config" there or see `docs/MCP.md`.
   - 5.4 to 5.7: in the Output Log's Cmd bar run `WebControl.EnableServerOnStartup` once (or
     `WebControl.StartServer` each session) to start the Remote Control server, then point your
     client at `.mcp.local.json`, which the setup script writes for the bridge.
7. **Try the public sample first:**
   ```powershell
   python samples\make_synthetic_datacentre.py
   ```
   and ask your agent to `import_gltf` the file in `samples\out\`, then `classify_model`,
   `apply_material_rules`, `setup_lighting` and `data_centre_shots`.
8. **Run your model:** give your agent the `.udatasmith` path. See AGENTS.md.

## Project settings this repo sets

`unreal/BIMjaViz/Config/DefaultEngine.ini` sets DirectX 12, Lumen global illumination and
reflections with hardware ray tracing, Virtual Shadow Maps, Nanite, Path Tracer support,
extended luminance range (so exposure is set in EV100), motion blur off and a 2 cm near clip
plane for interiors. Python remote execution stays off.
