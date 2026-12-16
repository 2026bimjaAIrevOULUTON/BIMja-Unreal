# Datasmith notes for Navisworks models

- **Metadata.** The Navisworks exporter writes properties as `<Tab>_<Property>` (for example
  `Item_Name`, `Element_Category`). Values are strings. Metadata sits on geometry actors only.
  `metadata_keys` lists what a model has.
- **Merge depth.** The exporter merges subtrees into one mesh to keep the actor count down. A
  shallow merge depth gives fewer, bigger meshes: faster, but a whole rack row may become one
  mesh and take one material. For per-item materials, export with a deeper merge.
- **Origin.** Large site coordinates cause jitter. Use the exporter's origin option to export
  around a point near the building.
- **North.** Unreal's +X is treated as north unless you pass `north_yaw_deg` to lighting. Check
  the first render's shadows against the site plan.
- **Versions.** Match the exporter to the engine. A newer engine usually reads an older export;
  an older engine cannot read a newer one.
- **Reimport.** After a new export, `reimport_datasmith`, then run `apply_material_rules` again,
  because reimport restores the imported materials.
- **Size.** The `.udatasmith` file is small; the meshes are in the `_Assets` folder next to it.
  Keep the two together.
