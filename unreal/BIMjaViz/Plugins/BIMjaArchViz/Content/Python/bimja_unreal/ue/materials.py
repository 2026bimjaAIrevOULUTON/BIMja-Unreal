"""The BIMja material library and rule-based material assignment."""
import json

import unreal

from ..core import library, rules as core_rules, datacentre
from . import util, scene

MEL = unreal.MaterialEditingLibrary


def _param(mat, cls, name, x, y, default):
    e = MEL.create_material_expression(mat, cls, x, y)
    e.set_editor_property("parameter_name", name)
    e.set_editor_property("default_value", default)
    return e


def _master(folder, name, kind):
    path = f"{folder}/{name}"
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        return unreal.load_asset(path)
    mat = util.asset_tools().create_asset(name, folder, unreal.Material, unreal.MaterialFactoryNew())
    bc = _param(mat, unreal.MaterialExpressionVectorParameter, "BaseColor", -500, -200, unreal.LinearColor(0.5, 0.5, 0.5, 1))
    rough = _param(mat, unreal.MaterialExpressionScalarParameter, "Roughness", -500, 50, 0.5)
    MEL.connect_material_property(bc, "", unreal.MaterialProperty.MP_BASE_COLOR)
    MEL.connect_material_property(rough, "", unreal.MaterialProperty.MP_ROUGHNESS)
    if kind == "surface":
        metal = _param(mat, unreal.MaterialExpressionScalarParameter, "Metallic", -500, 150, 0.0)
        MEL.connect_material_property(metal, "", unreal.MaterialProperty.MP_METALLIC)
    elif kind == "glass":
        mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
        util.setp(mat, "translucency_lighting_mode", unreal.TranslucencyLightingMode.TLM_SURFACE_FORWARD_SHADING)
        op = _param(mat, unreal.MaterialExpressionScalarParameter, "Opacity", -500, 250, 0.2)
        MEL.connect_material_property(op, "", unreal.MaterialProperty.MP_OPACITY)
        spec = _param(mat, unreal.MaterialExpressionScalarParameter, "Specular", -500, 350, 1.0)
        MEL.connect_material_property(spec, "", unreal.MaterialProperty.MP_SPECULAR)
    elif kind == "emissive":
        strength = _param(mat, unreal.MaterialExpressionScalarParameter, "EmissiveStrength", -700, 300, 20.0)
        mul = MEL.create_material_expression(mat, unreal.MaterialExpressionMultiply, -300, 300)
        MEL.connect_material_expressions(bc, "", mul, "A")
        MEL.connect_material_expressions(strength, "", mul, "B")
        MEL.connect_material_property(mul, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    MEL.recompile_material(mat)
    unreal.EditorAssetLibrary.save_loaded_asset(mat)
    return mat


def create_library(folder=library.FOLDER, overwrite=False):
    """Make the master materials and one Material Instance per library entry."""
    util.ensure_folder(folder)
    masters = {k: _master(folder, f"M_BIMja_{k.title()}", k) for k in ("surface", "glass", "emissive")}
    made, kept = [], []
    for name, (color, rough, metal, kind) in library.LIBRARY.items():
        an = library.asset_name(name)
        path = f"{folder}/{an}"
        if unreal.EditorAssetLibrary.does_asset_exist(path) and not overwrite:
            kept.append(an)
            continue
        mi = unreal.load_asset(path) if unreal.EditorAssetLibrary.does_asset_exist(path) else \
            util.asset_tools().create_asset(an, folder, unreal.MaterialInstanceConstant,
                                            unreal.MaterialInstanceConstantFactoryNew())
        MEL.set_material_instance_parent(mi, masters[kind])
        MEL.set_material_instance_vector_parameter_value(mi, "BaseColor", unreal.LinearColor(*color, 1.0))
        MEL.set_material_instance_scalar_parameter_value(mi, "Roughness", rough)
        if kind == "surface":
            MEL.set_material_instance_scalar_parameter_value(mi, "Metallic", metal)
        MEL.update_material_instance(mi)
        unreal.EditorAssetLibrary.save_loaded_asset(mi)
        made.append(an)
    return {"folder": folder, "created": len(made), "kept": len(kept), "materials": sorted(library.LIBRARY)}


def load_rules(rules):
    """rules: "datacentre", a path to a JSON file, a JSON string, or a dict."""
    if rules in (None, "", "datacentre"):
        return datacentre.default_rules()
    if isinstance(rules, dict):
        doc = dict(rules)
    else:
        text = rules
        if not rules.lstrip().startswith("{"):
            with open(rules, encoding="utf-8") as f:
                text = f.read()
        doc = json.loads(text)
    if "library" not in doc:
        doc["library"] = library.library_paths()
    else:
        doc["library"] = {**library.library_paths(), **doc["library"]}
    return doc


def apply_rules(rules="datacentre", dry_run=False, actors=None):
    actors, items = scene.items(actors)
    doc = load_rules(rules)
    assignments, report = core_rules.plan_assignments(items, doc)
    report["dry_run"] = bool(dry_run)
    if dry_run:
        return report
    cache, missing, changed = {}, set(), 0
    with unreal.ScopedSlowTask(len(assignments), "BIMja: applying materials") as task:
        task.make_dialog(True)
        for idx, path in assignments:
            if task.should_cancel():
                break
            task.enter_progress_frame(1)
            if path not in cache:
                cache[path] = unreal.load_asset(path)
                if cache[path] is None:
                    missing.add(path)
            mat = cache[path]
            if mat is None:
                continue
            comp = actors[idx].get_component_by_class(unreal.StaticMeshComponent)
            if comp is None:
                continue
            for slot in range(comp.get_num_materials()):
                comp.set_material(slot, mat)
            changed += 1
    report["actors_changed"] = changed
    if missing:
        report["missing_materials"] = sorted(missing)
        report["hint"] = "run create_material_library first, or fix the paths in the rules file"
    return report


def export_rules(path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(datacentre.default_rules(), f, indent=2)
    return {"written": path, "note": "edit it, then pass the path to apply_material_rules"}
