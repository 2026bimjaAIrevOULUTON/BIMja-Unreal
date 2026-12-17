"""One function per tool. Arguments and results are JSON-friendly, so the same functions serve
the Unreal MCP toolset (toolset.py) and the Remote Control bridge (bridge/)."""
import json

import unreal

from .core import presets, datacentre, shots as core_shots, select as core_select
from .ue import util, importer, scene, materials, lighting, cameras, render, pipeline, optimise, tree
from .core import tree as core_tree

def _obj(v, name):
    if v in (None, ""):
        return None
    if isinstance(v, (dict, list)):
        return v
    try:
        return json.loads(v)
    except json.JSONDecodeError as e:
        raise ValueError(f"{name} must be JSON: {e}") from None


def status():
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    actors = scene.mesh_actors()
    return {"engine": unreal.SystemLibrary.get_engine_version(),
            "project": unreal.Paths.get_project_file_path(),
            "level": world.get_path_name() if world else None,
            "mesh_actors": len(actors),
            "jobs": util.job_status(),
            "lighting_presets": sorted(presets.LIGHTING), "render_presets": sorted(presets.RENDER),
            "shot_types": sorted(core_shots.BUILDERS)}


def archviz_from_datasmith(datasmith_path, options=None):
    return pipeline.start(datasmith_path, _obj(options, "options"))


def job_status(job_id=""):
    return util.job_status(job_id or None)


def import_datasmith(datasmith_path, destination="/Game/BIMja/Imports", include_lights=False, include_cameras=True):
    return importer.import_datasmith(datasmith_path, destination, include_lights, include_cameras)


def reimport_datasmith(scene_asset):
    return importer.reimport_datasmith(scene_asset)


def import_gltf(file_path, destination="/Game/BIMja/Samples"):
    return importer.import_gltf(file_path, destination)


def enable_nanite(folder):
    return importer.enable_nanite(folder)


def _report_dir():
    import os
    return os.path.join(unreal.Paths.project_saved_dir(), "BIMja", "Optimise")


def optimise_scene(options=None, content_folder=""):
    return optimise.run(_obj(options, "options") if options not in (None, "") else None, _report_dir(),
                        content_folder or None)


def restore_left_out():
    return optimise.restore_left_out()


def pack_instances(force=False):
    return optimise.pack(_report_dir(), force=True if force else None)


def selection_tree(datasmith_path=""):
    """The Navisworks selection tree as Unreal holds it, compared with the export when a path is given."""
    out = tree.report()
    if datasmith_path:
        in_file = core_tree.from_udatasmith(datasmith_path)
        out["in_export"] = in_file
        out["differences"] = core_tree.compare(in_file, out["trees"][0]) if out["trees"] else \
            ["no Datasmith scene actor found in the level"]
    return out


def metadata_keys(limit=60):
    return scene.metadata_keys()[:int(limit)]


def classify_model():
    _, items = scene.items()
    _, summary = datacentre.classify(items)
    return {"mesh_actors": len(items), "categories": summary}


def find_actors(select, limit=50):
    sel = _obj(select, "select")
    actors, items = scene.items()
    idx = core_select.filter_items(items, sel)
    out = []
    for i in idx[:int(limit)]:
        out.append({"label": items[i]["label"], "bounds_cm": util.bounds_of(actors[i]),
                    "materials": items[i]["materials"][:3]})
    return {"matched": len(idx), "shown": len(out), "actors": out,
            "bounds_cm": scene.model_bounds([actors[i] for i in idx], False) if idx else None}


def create_material_library(folder="/Game/BIMja/Materials", overwrite=False):
    return materials.create_library(folder, overwrite)


def apply_material_rules(rules="datacentre", dry_run=False):
    return materials.apply_rules(rules, dry_run)


def export_material_rules(path):
    return materials.export_rules(path)


def setup_lighting(preset="exterior_day", overrides=None, interior_select=None):
    hall = None
    sel = _obj(interior_select, "interior_select")
    if sel:
        found = find_actors(sel, 0)
        hall = found["bounds_cm"]
    return lighting.setup(preset, _obj(overrides, "overrides"), hall, interior=True if hall else None)


def create_shot(spec):
    s = _obj(spec, "spec")
    if s.get("type") in ("hero", "aerial", "orbit") and "bounds" not in s:
        s["bounds"] = scene.model_bounds()
    if s.get("type") in ("aisle_walk", "aisle_end_still") and "boxes" not in s:
        sel = s.pop("select", None) or {"any": [{"label": r"\brack|cabinet"}, {"meta": {".": r"\brack|cabinet"}}]}
        actors, items = scene.items()
        s["boxes"] = [util.bounds_of(actors[i]) for i in core_select.filter_items(items, sel)]
    return cameras.build_from_spec(s)


def data_centre_shots():
    actors, items = scene.items()
    cats, _ = datacentre.classify(items)
    specs, skipped = datacentre.plan_shots(cats, scene.boxes(actors), scene.model_bounds(actors))
    built = [cameras.build_from_spec(s) for s in specs]
    return {"built": built, "skipped": skipped}


def render_sequences(sequences, preset="preview", output_dir="", overrides=None):
    seqs = _obj(sequences, "sequences") if str(sequences).lstrip().startswith("[") else [sequences]
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    level = world.get_path_name()
    return render.render(seqs, level, preset, output_dir, _obj(overrides, "overrides"))


def render_status(output_dir=""):
    return render.status(output_dir)


def save_all():
    util.level_sub().save_current_level()
    unreal.EditorAssetLibrary.save_directory("/Game/BIMja", only_if_is_dirty=True, recursive=True)
    return {"saved": True}


TOOLS = {f.__name__: f for f in [
    status, archviz_from_datasmith, job_status, import_datasmith, reimport_datasmith, import_gltf,
    enable_nanite, optimise_scene, restore_left_out, pack_instances, selection_tree, metadata_keys, classify_model, find_actors, create_material_library,
    apply_material_rules, export_material_rules, setup_lighting, create_shot, data_centre_shots,
    render_sequences, render_status, save_all]}


def call(name, args=None):
    """Entry point for the Remote Control bridge."""
    if name not in TOOLS:
        raise ValueError(f"unknown tool {name}")
    return TOOLS[name](**(args or {}))
