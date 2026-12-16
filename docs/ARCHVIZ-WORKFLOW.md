# The arch viz workflow

`archviz_from_datasmith` runs these stages. Each is also a tool of its own.

## 1. Level and import
A new level `/Game/BIMja/Projects/<name>/Maps/<name>_ArchViz`, then a Datasmith import into
`/Game/BIMja/Projects/<name>/Datasmith`. Datasmith lights are not imported (the lighting stage
replaces them); Datasmith cameras are. Lightmap UVs are not generated because lighting is fully
dynamic (Lumen).

## 2. Nanite
Nanite is turned on for every imported static mesh except translucent ones. Data centre models
have many dense parts (racks, cable tray, pipe fittings); Nanite keeps them cheap to draw.

## 3. Materials
Navisworks materials arrive as instances of Datasmith masters, usually flat colours. The
material stage builds the BIMja library (28 neutral finishes in `/Game/BIMja/Materials`) and
assigns them by rules. The first rule that matches an item wins; unmatched items get the default.

Rules file (see `config/material-rules.example.json`):
```json
{"default": "Painted steel grey",
 "rules": [{"name": "Racks", "select": {"label": "rack|cabinet"}, "material": "Rack powder coat"}]}
```
`material` is a library name or a full asset path (`/Game/...`). Use `dry_run` to see counts
per rule before changing anything, and `export_material_rules` to start from the data centre rules.

Select objects (regexes, case-insensitive):
```
{"label": "^Rack"}                       Outliner label
{"mesh": "rack"}                         static mesh name
{"material": "steel"}                    current material
{"path": "Mechanical/"}                  parent labels joined with "/"
{"meta": {"Element_Category": "Cable Tray"}}   Datasmith metadata, key regex -> value regex
{"any": [select, ...]}  {"not": select}  {"all": true}
```

### Richer materials from Fab (optional)
The default library is built from engine content alone, so the flow needs no downloads. For
closer-up shots you can swap in scanned materials (Megascans) through the **Fab** plugin in the
editor (Window > Fab). Quixel Bridge is not used. Add the material to the project from Fab, then
point a rule at its asset path:
```json
{"name": "Floors", "select": {"meta": {"Element_Category": "Floors"}}, "material": "/Game/Fab/Megascans/Surfaces/Polished_Concrete/MI_Polished_Concrete.MI_Polished_Concrete"}
```
or replace a library entry for every rule that uses it:
`{"library": {"Concrete": "/Game/Fab/.../MI_Polished_Concrete.MI_Polished_Concrete"}}`.
Fab content is under Fab's licence; keep downloaded assets out of this repository (the
`.gitignore` already excludes `Content/`). Check the real asset path in the Content Browser, as
Fab's folder layout can change.

## 4. Lighting
Presets: `exterior_day`, `exterior_overcast`, `exterior_dusk`, `interior_data_hall`. Each places
a sun (directional light driving the sky atmosphere), sky light with real-time capture, height
fog, clouds, and an unbound post process volume with fixed exposure in EV100, so frames match
across a sequence. Over the rack area it adds a grid of ceiling rect lights in lumens.

Overrides: `{"ev100": 12}`, `{"north_yaw_deg": 30}` (rotate if the model's north is not +X), or
a real sun position: `{"location": {"lat": 51.5, "lon": -0.12}, "datetime": "2026-06-21T14:00:00+01:00"}`.

## 5. Cameras and sequences
Each shot is a Cine Camera and a Level Sequence in `/Game/BIMja/Sequences` with a camera cut
track, 30 fps, 36 x 20.25 mm filmback.

| Type | Main settings |
|---|---|
| `hero` | `view_yaw` (225), `focal_mm` (24), `eye_height_cm` (170) |
| `aerial` | `view_yaw`, `elevation_deg` (35), `focal_mm` (28) |
| `orbit` | `seconds` (20), `elevation_deg` (30), `start_yaw` |
| `still_at` | `location`, `target` in cm |
| `walkthrough` | `points` (cm), `speed_mps` (1.2), `eye_height_cm` (160), `holds` |
| `aisle_walk` / `aisle_end_still` | finds rack rows and walks or looks down the widest aisle; `select` to choose the racks |

Example: `create_shot('{"type": "walkthrough", "name": "Entry", "points": [[0,0,0],[1200,0,0],[1200,800,0]]}')`.

## 6. Rendering
Movie Render Queue, launched in the editor (PIE executor). Presets:

| Preset | Renderer | Output |
|---|---|---|
| `preview` | Lumen | 1280x720 JPG, 4 temporal samples |
| `final_lumen` | Lumen | 1920x1080 PNG, 16 temporal samples |
| `final_4k_lumen` | Lumen | 3840x2160 PNG |
| `stills_path_tracer` | Path Tracer | 3840x2160 EXR, 256 samples, for stills |

Lumen is the default for walkthroughs: fast and stable. Use the Path Tracer for hero stills
where reflections in containment glass and polished floors matter; it is far slower.
