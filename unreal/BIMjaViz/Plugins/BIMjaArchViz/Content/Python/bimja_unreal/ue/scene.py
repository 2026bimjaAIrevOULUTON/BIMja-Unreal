"""Reading the imported scene: mesh actors as `select` items, metadata, bounds."""
import unreal

from . import util


def mesh_actors(folder_prefix=None):
    out = []
    for a in util.actors_sub().get_all_level_actors():
        if not isinstance(a, unreal.StaticMeshActor) or util.tagged(a, util.TAG):
            continue
        if folder_prefix and not str(a.get_folder_path()).startswith(folder_prefix):
            continue
        out.append(a)
    return out


def _component(actor):
    return actor.get_component_by_class(unreal.StaticMeshComponent)


def _metadata_by_actor():
    """All Datasmith metadata in one pass: {actor path name: {key: value}}."""
    out = {}
    try:
        for ud in unreal.DatasmithContentLibrary.get_all_datasmith_user_data(unreal.StaticMeshComponent):
            comp = ud.get_outer()
            owner = comp.get_owner() if comp else None
            if owner is None:
                continue
            meta = ud.get_editor_property("metadata")
            out[owner.get_path_name()] = {str(k): str(v) for k, v in meta.items()}
    except Exception as e:
        util.warn(f"bulk metadata read failed ({e}); reading per actor")
    return out


def items(actors=None, with_meta=True):
    """Describe actors for core.select. Returns (actors, items)."""
    actors = actors if actors is not None else mesh_actors()
    meta_all = _metadata_by_actor() if with_meta else {}
    result = []
    for a in actors:
        comp = _component(a)
        mesh = comp.get_editor_property("static_mesh") if comp else None
        mats = []
        if comp:
            for i in range(comp.get_num_materials()):
                m = comp.get_material(i)
                if m:
                    mats.append(m.get_name())
            mats += [str(n) for n in comp.get_material_slot_names()]
        parents, p = [], a.get_attach_parent_actor()
        while p:
            parents.insert(0, p.get_actor_label())
            p = p.get_attach_parent_actor()
        meta = meta_all.get(a.get_path_name())
        if meta is None and with_meta:
            ud = unreal.DatasmithContentLibrary.get_datasmith_user_data(a)
            meta = {str(k): str(v) for k, v in ud.get_editor_property("metadata").items()} if ud else {}
        result.append({"label": a.get_actor_label(), "mesh": mesh.get_name() if mesh else "",
                       "materials": mats, "path": "/".join([str(a.get_folder_path())] + parents),
                       "meta": meta or {}})
    return actors, result


def metadata_keys(limit_values=3):
    keys = {}
    for meta in _metadata_by_actor().values():
        for k, v in meta.items():
            e = keys.setdefault(k, {"key": k, "count": 0, "examples": []})
            e["count"] += 1
            if v and v not in e["examples"] and len(e["examples"]) < limit_values:
                e["examples"].append(v[:80])
    return sorted(keys.values(), key=lambda e: -e["count"])


def boxes(actors):
    return [util.bounds_of(a) for a in actors]


def model_bounds(actors=None, ignore_far=True):
    """Bounds of the model. Very distant outliers (stray survey points) are dropped."""
    from ..core import geom
    actors = actors if actors is not None else mesh_actors()
    bs = boxes(actors)
    if not bs:
        raise RuntimeError("the level has no mesh actors")
    if ignore_far and len(bs) > 20:
        cs = sorted(geom.bounds_center(b)[0] for b in bs), sorted(geom.bounds_center(b)[1] for b in bs)
        lo = [c[int(len(c) * 0.01)] for c in cs]
        hi = [c[int(len(c) * 0.99)] for c in cs]
        span = [max(hi[i] - lo[i], 1000.0) for i in range(2)]
        keep = [b for b in bs if all(lo[i] - span[i] <= geom.bounds_center(b)[i] <= hi[i] + span[i] for i in range(2))]
        bs = keep or bs
    return geom.union_bounds(bs)
