"""Datasmith (and glTF) import into the current level."""
import os

import unreal

from . import util


def new_level(level_path):
    """Create (or open) the arch viz level. An empty level: lighting is added by ue.lighting."""
    if unreal.EditorAssetLibrary.does_asset_exist(level_path):
        util.level_sub().load_level(level_path)
        return {"level": level_path, "created": False}
    util.ensure_folder(level_path.rsplit("/", 1)[0])
    if not util.level_sub().new_level(level_path):
        raise RuntimeError(f"could not create level {level_path}")
    return {"level": level_path, "created": True}


def import_datasmith(file_path, destination, include_lights=False, include_cameras=True, lightmap_uvs=False):
    if not os.path.isfile(file_path):
        raise FileNotFoundError(f"{file_path} not found on this PC")
    util.ensure_folder(destination)
    scene = unreal.DatasmithSceneElement.construct_datasmith_scene_from_file(file_path)
    if scene is None:
        raise RuntimeError("Datasmith could not open the file. Is the Datasmith Importer plugin enabled, "
                           "and was the file exported for this Unreal version?")
    opts = scene.get_options(unreal.DatasmithImportOptions)
    if opts is not None:
        base = opts.get_editor_property("base_options")
        util.setp(base, "scene_handling", unreal.DatasmithImportScene.CURRENT_LEVEL)
        util.setp(base, "include_geometry", True)
        util.setp(base, "include_material", True)
        util.setp(base, "include_light", bool(include_lights))
        util.setp(base, "include_camera", bool(include_cameras))
        util.setp(base, "include_animation", False)
        smo = base.get_editor_property("static_mesh_options")
        util.setp(smo, "generate_lightmap_u_vs", bool(lightmap_uvs))
        base.set_editor_property("static_mesh_options", smo)
        opts.set_editor_property("base_options", base)
        # One actor per node of the Navisworks selection tree (the default; set it in case a
        # project default flattened the hierarchy to a single actor or a Blueprint).
        hier = getattr(unreal, "DatasmithImportHierarchy", None)
        if hier is not None and hasattr(hier, "USE_MULTIPLE_ACTORS"):
            util.setp(opts, "hierarchy_handling", hier.USE_MULTIPLE_ACTORS)
    else:
        util.warn("no DatasmithImportOptions for this file; importing with defaults")
    result = scene.import_scene(destination)
    ok = result.get_editor_property("import_succeed") if result else False
    if not ok:
        raise RuntimeError("Datasmith import failed; see the Output Log")
    scene_asset = None
    for prop in ("scene", "imported_object"):   # "scene" in UE 5.x; older names as a fallback
        try:
            scene_asset = result.get_editor_property(prop)
            break
        except Exception:
            continue
    return {"actors": len(result.get_editor_property("imported_actors")),
            "meshes": len(result.get_editor_property("imported_meshes")),
            "scene_asset": scene_asset.get_path_name() if scene_asset else None,
            "destination": destination}


def reimport_datasmith(scene_asset_path):
    """Update geometry after a new export over the same .udatasmith path."""
    scene = unreal.DatasmithSceneElement.get_existing_datasmith_scene(scene_asset_path)
    if scene is None:
        raise RuntimeError(f"{scene_asset_path} is not a Datasmith scene asset")
    result = scene.reimport_scene()
    if not (result and result.get_editor_property("import_succeed")):
        raise RuntimeError("reimport failed; see the Output Log")
    return {"reimported": scene_asset_path,
            "note": "run apply_material_rules again: material overrides on new actors start empty"}


def import_gltf(file_path, destination):
    """Import a glTF/GLB into the current level through Interchange (used for the synthetic sample)."""
    if not os.path.isfile(file_path):
        raise FileNotFoundError(file_path)
    util.ensure_folder(destination)
    try:
        mgr = unreal.InterchangeManager.get_interchange_manager_scripted()
        source = unreal.InterchangeManager.create_source_data(file_path)
        params = unreal.ImportAssetParameters()
        params.is_automated = True
        mgr.import_scene(destination, source, params)
        return {"imported": file_path, "into": destination, "method": "interchange import_scene"}
    except Exception as e:
        util.warn(f"Interchange scene import failed ({e}); importing assets and placing them")
    task = unreal.AssetImportTask()
    for k, v in (("filename", file_path), ("destination_path", destination), ("automated", True),
                 ("save", True), ("replace_existing", True)):
        util.setp(task, k, v)
    util.asset_tools().import_asset_tasks([task])
    placed = 0
    for p in task.get_editor_property("imported_object_paths"):
        asset = unreal.load_asset(p)
        if isinstance(asset, unreal.StaticMesh):
            util.actors_sub().spawn_actor_from_object(asset, unreal.Vector(0, 0, 0))
            placed += 1
    return {"imported": file_path, "into": destination, "method": "asset import", "placed": placed}


def _translucent(mesh):
    for sm in mesh.get_editor_property("static_materials"):
        mi = sm.get_editor_property("material_interface")
        base = mi.get_base_material() if mi else None
        if base and base.get_editor_property("blend_mode") == unreal.BlendMode.BLEND_TRANSLUCENT:
            return True
    return False


def _lods(sms, mesh):
    """Distance detail for meshes Nanite does not take (translucent): LOD 1 to 3 at half, a
    quarter and an eighth of the triangles."""
    opts = unreal.EditorScriptingMeshReductionOptions()
    util.setp(opts, "auto_compute_lod_screen_size", True)
    steps = []
    for pct, screen in ((1.0, 1.0), (0.5, 0.5), (0.25, 0.25), (0.125, 0.12)):
        r = unreal.EditorScriptingMeshReductionSettings()
        util.setp(r, "percent_triangles", pct)
        util.setp(r, "screen_size", screen)
        steps.append(r)
    util.setp(opts, "reduction_settings", steps)
    return sms.set_lods(mesh, opts) > 0


def enable_nanite(folder, keep_percent=None, keep_above_tris=50000, lods_min_tris=2000):
    """Turn on Nanite for every opaque static mesh under folder. Heavy models need it.

    keep_percent (0 to 1) keeps that share of the triangles of meshes above keep_above_tris
    (the optimise step's strong preset uses 0.5). Translucent meshes, which Nanite does not take,
    get LODs instead when they have more than lods_min_tris triangles."""
    reg = unreal.AssetRegistryHelpers.get_asset_registry()
    flt = unreal.ARFilter(package_paths=[unreal.Name(folder)], recursive_paths=True,
                          class_paths=[unreal.TopLevelAssetPath("/Script/Engine", "StaticMesh")])
    changed, skipped, reduced, lods = 0, 0, 0, 0
    try:
        sms = unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem)
    except Exception:
        sms = None
    for data in reg.get_assets(flt):
        mesh = data.get_asset()
        tris = -1
        try:
            tris = int(mesh.get_num_triangles(0))
        except Exception:
            pass
        if _translucent(mesh):
            skipped += 1
            if sms is not None and tris > lods_min_tris:
                try:
                    lods += 1 if _lods(sms, mesh) else 0
                except Exception as e:
                    util.warn(f"LODs for {mesh.get_name()}: {e}")
            continue
        ns = mesh.get_editor_property("nanite_settings")
        dirty = False
        if not ns.get_editor_property("enabled"):
            ns.set_editor_property("enabled", True)
            dirty = True
            changed += 1
        if keep_percent and tris > keep_above_tris:
            if util.setp(ns, "keep_percent_triangles", float(keep_percent)):
                dirty = True
                reduced += 1
        if dirty:
            if sms is not None:
                sms.set_nanite_settings(mesh, ns, apply_changes=True)   # rebuilds the mesh
            else:
                mesh.set_editor_property("nanite_settings", ns)
    unreal.EditorAssetLibrary.save_directory(folder, only_if_is_dirty=True, recursive=True)
    return {"nanite_enabled": changed, "skipped_translucent": skipped, "translucent_with_lods": lods,
            "nanite_triangles_reduced": reduced}
