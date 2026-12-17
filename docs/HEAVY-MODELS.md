# Heavy models

Data centre exports can reach hundreds of millions of triangles. Unreal can display that with
Nanite, but the import is faster, the project is smaller and the editor stays responsive when
repeated geometry is shared and very small parts are left out. The `optimise` stage of
`archviz_from_datasmith` does this, using the same rules as BIMja Render's simplify step
(`navisworks/src/Core/Simplifier.cs` in BIMja Render).

**Status:** written and unit tested on synthetic data only. Not yet run in Unreal.

## What runs, in order

| Stage | What it does |
|---|---|
| `optimise` | Shares repeated geometry, leaves out small parts, deletes meshes nothing uses any more, writes `optimise.json` |
| `nanite` | Nanite on for every opaque or masked static mesh; translucent meshes (glass) get four LODs instead, because Nanite does not take translucent materials |
| `pack` | Above 100,000 mesh actors, replaces actors that share a parent in the selection tree, a mesh and materials with one instanced component attached to that parent; writes `instances.json` so every item's name and metadata stay findable |

## Presets

Same names and sizes as BIMja Render:

| Preset | Leaves out parts smaller than | Nanite triangles kept |
|---|---|---|
| `none` | nothing | all |
| `light` | 5 cm (largest side) | all |
| `strong` | 15 cm | half, on meshes above 50,000 triangles |
| `auto` (default) | `light` above 50,000 items, otherwise `none` | all |

Repeated geometry is shared in every preset except when `"optimise": "off"`.

```json
{"optimise": "auto"}
{"optimise": "strong"}
{"optimise": {"preset": "light", "min_size_cm": 8, "drop": "hide", "pack": "on"}}
{"optimise": "off"}
```

Options: `preset`, `min_size_cm`, `nanite_keep_percent`, `share` (default true), `drop`
(`"hide"`, default, or `"delete"`), `pack` (`"auto"`, `"on"`, `"off"`), `delete_unused`
(default true), `trust_size` (default false).

## How repeats are found

The Navisworks exporter writes a separate mesh for many copies of the same item. The optimise
step groups meshes by vertex and triangle count, materials and size, then compares 32 sampled
vertex positions to 1 mm, including the copy turned a quarter, half or three-quarter turn about the
vertical. When they match, the actor is pointed at the first mesh with the right transform. After
each swap its world bounds are checked; if they moved more than 5 mm the swap is undone and counted
in `result.share.reverted`.

`trust_size: true` also shares meshes whose vertices could not be read, by size and counts alone,
without turning. It is off by default because two different shapes can have the same size.

## Left-out parts

By default left-out parts are hidden, tagged `BIMjaLeftOut`, and kept in the level.
`restore_left_out` shows them all again. With `"drop": "delete"` they are removed. Every left-out
part is listed under `left_out` in `optimise.json` with its label, folder, size and mesh.

A part merged into a larger mesh by the exporter cannot be left out on its own (see below).

## Report

`Saved/BIMja/<name>/optimise.json` holds `result.before` and `result.after`:

- `mesh_actors`, `unique_meshes`
- `triangles_placed` (what the scene shows) and `triangles_stored` (what the project keeps)
- `estimated_geometry_mb` (14 bytes a triangle, a rough guide) and `mesh_package_mb` (mesh assets
  measured on disk)

plus `result.share`, `result.small_parts`, the `left_out` and `deleted_meshes` lists and a
one-paragraph `result.summary`. The job result carries the same summary.

## Selection tree

The Navisworks selection tree arrives as nested actors under the Datasmith scene actor, and the
Outliner shows it as Navisworks does, down to the Merge level. Nothing in the optimise step moves an
item out of its place in the tree: shared meshes keep their actor, left-out parts stay hidden where
they were, and packed groups are attached to the parent their items had. `selection_tree` reports
the tree in the level and, given the `.udatasmith` path, compares it with the export.

## Before you export from Navisworks

Epic's documentation for the Navisworks Datasmith exporter describes two options, **Merge** and
**Origin**. Merge combines objects up the selection tree to the level you choose, keeping each mesh
under about one million triangles. The documentation does not say whether repeated items share one
mesh, so this repo cannot confirm it. To check an export you already have, on your own PC:

```
python scripts/inspect_datasmith.py D:\Exports\Hall.udatasmith
```

It reads only the `.udatasmith` file (no mesh data is opened or sent anywhere) and reports how many
actors already share a mesh, how many meshes have identical content, and how many meshes are under
5 cm and 15 cm.

What helps most, in order:

1. **Hide small items in Navisworks before export** when the Merge level is high. Fasteners,
   anchors, hangers and supports merged into a larger mesh cannot be left out later. Navisworks has
   no size filter, so use search sets or selection by category.
2. **Choose a deeper Merge level** when the optimise step should share and leave out per item. More
   actors result; the `pack` stage handles the count.
3. **Re-export after Navisworks changes**, then use `reimport_datasmith`. Run the optimise step again
   afterwards.
