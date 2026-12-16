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


def enable_nanite(folder):
    """Turn on Nanite for every opaque static mesh under folder. Heavy models need it."""
    reg = unreal.AssetRegistryHelpers.get_asset_registry()
    flt = unreal.ARFilter(package_paths=[unreal.Name(folder)], recursive_paths=True,
                          class_paths=[unreal.TopLevelAssetPath("/Script/Engine", "StaticMesh")])
    changed, skipped = 0, 0
    try:
        sms = unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem)
    except Exception:
        sms = None
    for data in reg.get_assets(flt):
        mesh = data.get_asset()
        translucent = False
        for sm in mesh.get_editor_property("static_materials"):
            mi = sm.get_editor_property("material_interface")
            if mi and mi.get_base_material() and \
                    mi.get_base_material().get_editor_property("blend_mode") == unreal.BlendMode.BLEND_TRANSLUCENT:
                translucent = True
        if translucent:
            skipped += 1
            continue
        ns = mesh.get_editor_property("nanite_settings")
        if not ns.get_editor_property("enabled"):
            ns.set_editor_property("enabled", True)
            if sms is not None:
                sms.set_nanite_settings(mesh, ns, apply_changes=True)   # rebuilds the mesh
            else:
                mesh.set_editor_property("nanite_settings", ns)
            changed += 1
    unreal.EditorAssetLibrary.save_directory(folder, only_if_is_dirty=True, recursive=True)
    return {"nanite_enabled": changed, "skipped_translucent": skipped}
