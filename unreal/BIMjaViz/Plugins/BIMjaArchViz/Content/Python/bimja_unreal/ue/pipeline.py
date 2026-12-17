"""The one-input flow: a .udatasmith path in, a dressed arch viz level with cameras out.

Stages (see core.job.STAGES): level, import, optimise, nanite, library, classify, materials,
pack, lighting, shots, save, render. They run as a deferred job so an MCP call returns at once; follow it with
job_status. Rendering only starts when a render preset is given.
"""
import json
import os

import unreal

from ..core import job as core_job, datacentre, geom, tree as core_tree
from . import util, importer, scene, materials, lighting, cameras, render, optimise, tree


def _hall_bounds(boxes, cats):
    racks = [boxes[i] for i in cats.get("rack", [])]
    if not racks:
        return None
    b = geom.union_bounds(racks)
    return {"min": [b["min"][0] - 300, b["min"][1] - 300, b["min"][2]],
            "max": [b["max"][0] + 300, b["max"][1] + 300, b["max"][2] + 150]}


def start(datasmith_path, options=None):
    plan = core_job.plan_job(datasmith_path, options)
    if not os.path.isfile(plan["datasmith"]):
        raise FileNotFoundError(f"{plan['datasmith']} not found on this PC")
    ctx = {"plan": plan}
    report_dir = os.path.join(unreal.Paths.project_saved_dir(), "BIMja", plan["name"])

    def s_level(j):
        return importer.new_level(plan["level"])

    def _tree_check(result):
        """Compare the level's selection tree with the one in the export file."""
        try:
            in_file = ctx.get("tree_in_export") or core_tree.from_udatasmith(plan["datasmith"])
            ctx["tree_in_export"] = in_file
            in_level = tree.report()
            result["selection_tree"] = {"in_export": {k: in_file.get(k) for k in ("depth", "top_level_count", "mesh_actors")},
                                        "in_unreal": in_level}
            first = in_level["trees"][0] if in_level["trees"] else None
            result["selection_tree"]["differences"] = core_tree.compare(in_file, first) if first else \
                ["no Datasmith scene actor found in the level"]
            if in_level["mesh_actors_outside_tree"]:
                result["selection_tree"]["differences"].append(
                    f"{in_level['mesh_actors_outside_tree']} mesh actors sit outside the tree")
        except Exception as e:
            util.warn(f"selection tree check failed: {e}")
            result["selection_tree"] = {"error": str(e)}
        return result

    def s_import(j):
        result = importer.import_datasmith(plan["datasmith"], f"{plan['content_folder']}/Datasmith",
                                           plan["import"]["lights"], plan["import"]["cameras"],
                                           plan["import"]["lightmap_uvs"])
        return _tree_check(result)

    def s_optimise(j):
        result = optimise.run(plan["optimise"], report_dir, plan["content_folder"])
        ctx["optimise"] = result
        return result

    def s_nanite(j):
        keep = ctx.get("optimise", {}).get("options", {}).get("nanite_keep_percent")
        return importer.enable_nanite(plan["content_folder"], keep_percent=keep)

    def s_library(j):
        return materials.create_library()

    def s_classify(j):
        actors, items = scene.items()
        cats, summary = datacentre.classify(items)
        ctx["actors"], ctx["items"], ctx["cats"] = actors, items, cats
        ctx["boxes"] = scene.boxes(actors)
        ctx["bounds"] = scene.model_bounds(actors)
        return {"mesh_actors": len(actors), "categories": summary[:20], "bounds_cm": ctx["bounds"]}

    def s_materials(j):
        if plan["materials"] == "keep":
            return {"skipped": "keeping the exported materials"}
        return materials.apply_rules(plan["materials"], actors=ctx.get("actors"))

    def s_pack(j):
        mode = ctx.get("optimise", {}).get("options", {}).get("pack", plan["optimise"].get("pack", "auto"))
        if mode in (False, "off"):
            return {"skipped": "pack is off"}
        result = optimise.pack(report_dir, force=True if mode in (True, "on") else None)
        if result.get("packed_items"):
            ctx.pop("actors", None)     # packed actors are gone; later stages use the saved boxes
            _tree_check(result)
        return result

    def s_lighting(j):
        hall = _hall_bounds(ctx["boxes"], ctx["cats"]) if plan["interior_lighting"] else None
        result = lighting.setup(plan["lighting"], plan["lighting_overrides"], hall, interior=bool(hall))
        result["interior_lights_over"] = "rack area" if hall else "none (no racks found)"
        return result

    def s_shots(j):
        if plan["shots"] == "datacentre":
            specs, skipped = datacentre.plan_shots(ctx["cats"], ctx["boxes"], ctx["bounds"])
        else:
            specs, skipped = plan["shots"], []
        built, failed = [], []
        for spec in specs:
            try:
                built.append(cameras.build_from_spec(spec, f"{plan['content_folder']}/Sequences"))
            except Exception as e:
                failed.append({"name": spec.get("name"), "error": str(e)})
        ctx["sequences"] = [b["sequence"] for b in built]
        return {"built": built, "skipped": skipped, "failed": failed}

    def s_save(j):
        util.level_sub().save_current_level()
        unreal.EditorAssetLibrary.save_directory(plan["content_folder"], only_if_is_dirty=True, recursive=True)
        report = os.path.join(report_dir, "run.json")
        os.makedirs(os.path.dirname(report), exist_ok=True)
        with open(report, "w", encoding="utf-8") as f:
            json.dump({"plan": plan, "stages": j["stages"]}, f, indent=2, default=str)
        return {"saved": plan["level"], "report": report.replace("\\", "/")}

    def s_render(j):
        if not plan["render"]:
            return {"skipped": "no render preset given; call render when the shots are reviewed"}
        return render.render(ctx.get("sequences", []), plan["level"], plan["render"], plan["output_dir"])

    fns = {"level": s_level, "import": s_import, "optimise": s_optimise, "nanite": s_nanite, "pack": s_pack,
           "library": s_library,
           "classify": s_classify, "materials": s_materials, "lighting": s_lighting,
           "shots": s_shots, "save": s_save, "render": s_render}
    if not plan["nanite"]:
        plan["stages"] = [s for s in plan["stages"] if s != "nanite"]
    job_id = util.run_deferred("archviz", [(s, fns[s]) for s in plan["stages"]], {"plan": plan})
    return {"job_id": job_id, "plan": plan,
            "next": "call job_status with this job_id until state is done; large files take minutes to import"}
