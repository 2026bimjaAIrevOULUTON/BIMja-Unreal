"""The selection tree as Unreal shows it: actors attached under the Datasmith scene actor."""
import unreal

from . import util
from ..core import tree as core


def roots():
    """Datasmith scene actors; if the class is not exposed, top-level actors that have children
    and are not BIMja's own."""
    actors = util.actors_sub().get_all_level_actors()
    cls = getattr(unreal, "DatasmithSceneActor", None)
    if cls is not None:
        found = [a for a in actors if isinstance(a, cls)]
        if found:
            return found
    return [a for a in actors if a.get_attach_parent_actor() is None and a.get_attached_actors()
            and not util.tagged(a, util.TAG)]


def _walk(actor, depth, nodes):
    for child in actor.get_attached_actors():
        nodes.append({"depth": depth, "mesh": isinstance(child, unreal.StaticMeshActor), "actor": child})
        _walk(child, depth + 1, nodes)


def report(include_hidden=True):
    """Tree under each Datasmith scene actor, plus mesh actors that sit outside any tree."""
    out, in_tree = [], set()
    for r in roots():
        nodes = []
        _walk(r, 1, nodes)
        for n in nodes:
            in_tree.add(n["actor"].get_path_name())
        top = [c.get_actor_label() for c in r.get_attached_actors()]
        s = core.summarise(nodes, top)
        s["root"] = r.get_actor_label()
        s["hidden_left_out"] = sum(1 for n in nodes if util.tagged(n["actor"], "BIMjaLeftOut"))
        s["packed_groups"] = sum(1 for n in nodes if util.tagged(n["actor"], "BIMjaPacked"))
        out.append(s)
    outside = [a.get_actor_label() for a in util.actors_sub().get_all_level_actors()
               if isinstance(a, unreal.StaticMeshActor) and not util.tagged(a, util.TAG)
               and a.get_path_name() not in in_tree]
    return {"trees": out, "mesh_actors_outside_tree": len(outside), "outside_examples": outside[:10]}
