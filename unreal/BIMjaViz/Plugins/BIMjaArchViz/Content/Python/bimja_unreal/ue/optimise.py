"""The optimise step in the editor: shared meshes, small parts left out, packing, measurements.

Runs on the mesh actors of the current level (the Datasmith import). Every change is checked:
after an item is pointed at a shared mesh, its world bounds must match what they were to 5 mm,
or the change is undone. What was left out is listed in Saved/BIMja/<name>/optimise.json.
"""
import json
import os

import unreal

from ..core import optimise as core
from . import util, scene

LEFT_OUT_TAG = "BIMjaLeftOut"
PACKED_TAG = "BIMjaPacked"
BOUNDS_TOL_CM = 0.5


def _sms():
    try:
        return unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem)
    except Exception:
        return None


def _num(mesh, what):
    """Triangles or vertices of LOD 0; the call names differ between engine versions."""
    calls = {"tris": ("get_num_triangles",), "verts": ("get_num_vertices",)}[what]
    for c in calls:
        fn = getattr(mesh, c, None)
        if fn:
            try:
                return int(fn(0))
            except Exception:
                pass
    sms = _sms()
    if sms is not None and what == "verts":
        try:
            return int(sms.get_number_verts(mesh, 0))
        except Exception:
            pass
    return -1


def _box(b):
    return {"min": [b.min.x, b.min.y, b.min.z], "max": [b.max.x, b.max.y, b.max.z]}


def _local_box(mesh):
    try:
        return _box(mesh.get_bounding_box())
    except Exception:
        return None


def _materials(mesh):
    out = []
    for sm in mesh.get_editor_property("static_materials"):
        mi = sm.get_editor_property("material_interface")
        out.append(mi.get_path_name() if mi else "")
    return out


def _vid(i):
    for make in (lambda: unreal.VertexID(i), lambda: unreal.VertexID(value=i)):
        try:
            return make()
        except Exception:
            continue
    v = unreal.VertexID()
    v.set_editor_property("value", i)
    return v


def _sampler(meshes):
    """points(mesh_path) -> sampled local vertices (cm) or None when they cannot be read."""
    state = {"failed": None}

    def points(path):
        if state["failed"]:
            return None
        mesh = meshes[path]
        try:
            desc = mesh.get_static_mesh_description(0)
            n = int(desc.get_vertex_count())
            out = []
            for i in core.sample_indices(n):
                p = desc.get_vertex_position(_vid(i))
                out.append([p.x, p.y, p.z])
            return out
        except Exception as e:
            state["failed"] = str(e)
            util.warn(f"cannot read mesh vertices ({e}); shared meshes need trust_size to go ahead")
            return None
    return points, state


def _actor_entries(actors):
    entries = []
    for a in actors:
        comp = a.get_component_by_class(unreal.StaticMeshComponent)
        mesh = comp.get_editor_property("static_mesh") if comp else None
        entries.append((a, comp, mesh))
    return entries


def _mesh_tris(meshes):
    return {p: max(_num(m, "tris"), 0) for p, m in meshes.items()}


def _content_bytes(paths):
    """On-disk size of the given asset packages (saved ones only)."""
    root = unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_content_dir())
    total = 0
    for p in paths:
        if not p.startswith("/Game/"):
            continue
        f = os.path.join(root, p[len("/Game/"):].split(".")[0] + ".uasset")
        if os.path.isfile(f):
            total += os.path.getsize(f)
            ubulk = f[:-len(".uasset")] + ".ubulk"
            if os.path.isfile(ubulk):
                total += os.path.getsize(ubulk)
    return total


def _close(a, b, tol=BOUNDS_TOL_CM):
    return all(abs(a["min"][i] - b["min"][i]) <= tol and abs(a["max"][i] - b["max"][i]) <= tol for i in range(3))


def _xf(L):
    return unreal.Transform(location=unreal.Vector(*L["translation"]),
                            rotation=unreal.Rotator(roll=0.0, pitch=0.0, yaw=L["yaw"]),
                            scale=unreal.Vector(1.0, 1.0, 1.0))


def _share(entries, meshes, opts, log):
    points, state = _sampler(meshes)
    sharer = core.Sharer(points, trust_size=opts["trust_size"])
    proto_of, L_of = {}, {}
    order = sorted(meshes)          # stable: the first mesh (by path) of a set becomes the prototype
    for path in order:
        mesh = meshes[path]
        box = _local_box(mesh)
        verts, tris = _num(mesh, "verts"), _num(mesh, "tris")
        if box is None or verts <= 0 or tris <= 0 or not core.is_finite_box(box):
            continue
        hit = sharer.add({"id": path, "verts": verts, "tris": tris, "materials": _materials(mesh), "box": box})
        if hit:
            proto_of[path], L_of[path] = hit[0], hit[1]
    shared, reverted, skipped_children = 0, 0, 0
    for a, comp, mesh in entries:
        if mesh is None:
            continue
        path = mesh.get_path_name()
        if path not in proto_of:
            continue
        if a.get_attached_actors():
            skipped_children += 1        # moving its root would move the children too
            continue
        before = util.bounds_of(a)
        old_xf = comp.get_world_transform()
        proto = meshes[proto_of[path]]
        comp.set_static_mesh(proto)
        comp.set_world_transform(unreal.MathLibrary.compose_transforms(_xf(L_of[path]), old_xf), False, False)
        if _close(util.bounds_of(a), before):
            shared += 1
        else:
            comp.set_static_mesh(mesh)
            comp.set_world_transform(old_xf, False, False)
            reverted += 1
    if reverted:
        log["reverted_shares"] = reverted
    log["_replaced"] = sorted(proto_of)
    return {"meshes_matched": len(proto_of), "items_shared": shared, "reverted": reverted,
            "skipped_with_children": skipped_children,
            "checked_by_vertices": sharer.checked_by_samples, "checked_by_size_only": sharer.checked_by_size_only,
            "vertex_read_error": state["failed"]}


def _drop(entries, opts, log):
    if not opts["min_size_cm"]:
        return {"left_out": 0}
    items = [{"box": util.bounds_of(a)} for a, _, _ in entries]
    idx = core.plan_drops(items, opts["min_size_cm"])
    sub = util.actors_sub()
    out = []
    for i in idx:
        a, comp, mesh = entries[i]
        out.append({"label": a.get_actor_label(), "folder": str(a.get_folder_path()),
                    "size_cm": round(core.size(items[i]["box"]), 2), "mesh": mesh.get_name() if mesh else ""})
        if opts["drop"] == "delete" and not a.get_attached_actors():
            sub.destroy_actor(a)
        else:
            if comp:
                comp.set_visibility(False, True)
            a.set_actor_hidden_in_game(True)
            util.add_tag(a, LEFT_OUT_TAG)
    log["left_out"] = out
    return {"left_out": len(idx), "how": opts["drop"], "under_cm": opts["min_size_cm"]}


def _referenced():
    """Mesh paths used by any mesh actor in the level, hidden ones included."""
    out = set()
    for a in util.actors_sub().get_all_level_actors():
        if not isinstance(a, unreal.StaticMeshActor):
            continue
        comp = a.get_component_by_class(unreal.StaticMeshComponent)
        m = comp.get_editor_property("static_mesh") if comp else None
        if m is not None:
            out.add(m.get_path_name())
    return out


def _delete_unused(replaced, log):
    """Delete the duplicate meshes that no actor uses any more (only ones this step replaced)."""
    gone, used = [], _referenced()
    for p in sorted(set(replaced) - used):
        if unreal.EditorAssetLibrary.delete_asset(p.split(".")[0]):
            gone.append(p)
    log["deleted_meshes"] = gone
    return len(gone)


def _scan(folder_prefix=None):
    # scene.mesh_actors() leaves out BIMja-tagged actors: lights, packed hosts and left-out items
    actors = scene.mesh_actors(folder_prefix)
    entries = _actor_entries(actors)
    meshes = {}
    for _, _, m in entries:
        if m is not None:
            meshes[m.get_path_name()] = m
    return entries, meshes


def run(options=None, report_dir=None, content_folder=None):
    """The optimise stage. options as in core.optimise.options()."""
    entries, meshes = _scan()
    opts = core.options(options, mesh_actors=len(entries))
    if content_folder:
        unreal.EditorAssetLibrary.save_directory(content_folder, only_if_is_dirty=True, recursive=True)
    tris = _mesh_tris(meshes)
    before = core.counts([m.get_path_name() for _, _, m in entries if m], tris)
    before["mesh_package_mb"] = round(_content_bytes(meshes) / 1e6, 1)
    log = {"options": opts}
    result = {"options": opts, "before": before}

    with unreal.ScopedSlowTask(3, "BIMja: optimising the scene") as task:
        task.make_dialog(True)
        task.enter_progress_frame(1, "Sharing repeated meshes")
        result["share"] = _share(entries, meshes, opts, log) if opts["share"] else {"skipped": True}
        task.enter_progress_frame(1, "Leaving out small parts")
        result["small_parts"] = _drop(entries, opts, log)
        task.enter_progress_frame(1, "Cleaning up")
        entries2, meshes2 = _scan()
        if opts["share"] and opts["delete_unused"]:
            result["deleted_unused_meshes"] = _delete_unused(log.pop("_replaced", []), log)
        if content_folder:
            unreal.EditorAssetLibrary.save_directory(content_folder, only_if_is_dirty=True, recursive=True)

    after = core.counts([m.get_path_name() for _, _, m in entries2 if m], {p: tris.get(p, 0) for p in meshes2})
    after["mesh_package_mb"] = round(_content_bytes(meshes2) / 1e6, 1)
    before["estimated_geometry_mb"] = core.estimate_mb(before["triangles_stored"])
    after["estimated_geometry_mb"] = core.estimate_mb(after["triangles_stored"])
    result["after"] = after
    result["pack_next"] = core.should_pack(opts["pack"], after["mesh_actors"])
    result["summary"] = core.summary(before, after, result["small_parts"]["left_out"],
                                     result["share"].get("items_shared", 0), opts)
    if report_dir:
        os.makedirs(report_dir, exist_ok=True)
        path = os.path.join(report_dir, "optimise.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({**log, "result": result}, f, indent=1, default=str)
        result["log"] = path.replace("\\", "/")
    return result


def restore_left_out():
    """Show again every item the optimise step hid."""
    n = 0
    for a in util.actors_sub().get_all_level_actors():
        if util.tagged(a, LEFT_OUT_TAG):
            comp = a.get_component_by_class(unreal.StaticMeshComponent)
            if comp:
                comp.set_visibility(True, True)
            a.set_actor_hidden_in_game(False)
            # add_tag also set the shared BIMja tag, which keeps an actor out of scene.mesh_actors()
            a.set_editor_property("tags", [t for t in a.tags if str(t) not in (LEFT_OUT_TAG, util.TAG)])
            n += 1
    return {"shown_again": n}


def _new_ism(label, mesh, mats, parent=None):
    host = util.spawn(unreal.StaticMeshActor, label=label, tag=PACKED_TAG, folder=None if parent else "BIMja/Instances")
    if parent is not None:
        # stays where its items were in the selection tree; the host sits at the world origin
        host.attach_to_actor(parent, unreal.Name(""), unreal.AttachmentRule.KEEP_WORLD,
                             unreal.AttachmentRule.KEEP_WORLD, unreal.AttachmentRule.KEEP_WORLD, False)
    sds = unreal.get_engine_subsystem(unreal.SubobjectDataSubsystem)
    handles = sds.k2_gather_subobject_data_for_instance(host)
    params = unreal.AddNewSubobjectParams(parent_handle=handles[0], new_class=unreal.InstancedStaticMeshComponent)
    handle, fail = sds.add_new_subobject(params)
    if not handle or str(fail):
        raise RuntimeError(f"could not add an instanced component: {fail}")
    data = unreal.SubobjectDataBlueprintFunctionLibrary.get_data(handle)
    comp = unreal.SubobjectDataBlueprintFunctionLibrary.get_object(data)
    comp.set_editor_property("static_mesh", mesh)
    for i, m in enumerate(mats):
        if m:
            comp.set_material(i, m)
    return host, comp


def pack(report_dir=None, force=None):
    """Turn repeated mesh actors into one instanced component per mesh and material set.

    Only items under the same parent in the selection tree are grouped, and each group's host is
    attached to that parent, so the Outliner keeps the Navisworks tree. Each item's label, outliner
    folder and Datasmith metadata go to instances.json, because instances have no actor of their
    own. Items with child actors stay as they are."""
    entries, _ = _scan()
    if force is None and not core.should_pack("auto", len(entries)):
        return {"skipped": f"{len(entries):,} mesh actors; packing starts above {core.AUTO_PACK_ACTORS:,}"}
    meta = scene._metadata_by_actor()
    keyed, keep = [], []
    for a, comp, mesh in entries:
        if comp is None or mesh is None or a.get_attached_actors():
            continue
        mats = [comp.get_material(i) for i in range(comp.get_num_materials())]
        parent = a.get_attach_parent_actor()
        keyed.append({"actor": a, "comp": comp, "mesh_obj": mesh, "mats_obj": mats, "parent_obj": parent,
                      "parent": parent.get_path_name() if parent else "",
                      "mesh": mesh.get_path_name(), "materials": [m.get_path_name() if m else "" for m in mats]})
    groups = core.pack_groups(keyed)
    sidecar, sub, packed_items = {}, util.actors_sub(), 0
    for n, ((_, mesh_path, _), idx) in enumerate(sorted(groups.items(), key=lambda kv: -len(kv[1]))):
        first = keyed[idx[0]]
        label = f"{first['actor'].get_actor_label()} x{len(idx)} (instanced)"
        host, ism = _new_ism(label, first["mesh_obj"], first["mats_obj"], first["parent_obj"])
        xfs = [keyed[i]["comp"].get_world_transform() for i in idx]
        ism.add_instances(xfs, False, True)
        sidecar[host.get_path_name()] = {"label": label, "parent": first["parent_obj"].get_actor_label() if first["parent_obj"] else "",
                          "mesh": mesh_path, "materials": first["materials"], "instances": [
            {"i": k, "label": keyed[i]["actor"].get_actor_label(), "folder": str(keyed[i]["actor"].get_folder_path()),
             "meta": meta.get(keyed[i]["actor"].get_path_name(), {})} for k, i in enumerate(idx)]}
        for i in idx:
            sub.destroy_actor(keyed[i]["actor"])
        packed_items += len(idx)
    result = {"packed_items": packed_items, "instanced_components": len(groups),
              "mesh_actors_left": len(entries) - packed_items}
    if report_dir:
        os.makedirs(report_dir, exist_ok=True)
        path = os.path.join(report_dir, "instances.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(sidecar, f)
        result["instances_file"] = path.replace("\\", "/")
    return result
