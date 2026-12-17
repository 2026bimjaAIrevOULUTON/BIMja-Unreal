"""Summaries of the selection tree, in Unreal (from actor attachment) and in a .udatasmith file.

Navisworks' Datasmith exporter writes its selection tree as nested actors, combined below the
Merge level chosen at export. Datasmith imports those as actors attached to one Datasmith scene
actor, so the Unreal Outliner shows the same tree."""

def summarise(nodes, top_names=None, limit=25):
    """nodes: [{"depth": 1 for children of the root, "mesh": bool}]. Returns counts by depth."""
    by_depth = {}
    for n in nodes:
        d = by_depth.setdefault(int(n["depth"]), {"depth": int(n["depth"]), "nodes": 0, "mesh_actors": 0})
        d["nodes"] += 1
        d["mesh_actors"] += 1 if n.get("mesh") else 0
    levels = [by_depth[k] for k in sorted(by_depth)]
    out = {"nodes": len(nodes), "mesh_actors": sum(1 for n in nodes if n.get("mesh")),
           "depth": max(by_depth) if by_depth else 0, "levels": levels}
    if top_names is not None:
        out["top_level"] = list(top_names)[:limit]
        out["top_level_count"] = len(top_names)
    return out


def compare(file_tree, level_tree):
    """Plain-language differences between the export's tree and the level's tree."""
    notes = []
    if not file_tree or not level_tree:
        return notes
    if file_tree.get("top_level_count") != level_tree.get("top_level_count"):
        notes.append(f"top level: {file_tree.get('top_level_count')} in the export, "
                     f"{level_tree.get('top_level_count')} in Unreal")
    if file_tree.get("depth") != level_tree.get("depth"):
        notes.append(f"depth: {file_tree.get('depth')} in the export, {level_tree.get('depth')} in Unreal")
    fm, lm = file_tree.get("mesh_actors", 0), level_tree.get("mesh_actors", 0)
    if fm != lm:
        notes.append(f"mesh actors: {fm} in the export, {lm} in Unreal (left-out, packed or merged items "
                     f"explain a difference after the optimise step)")
    return notes


ACTOR_TAGS = ("Actor", "ActorMesh", "Light", "Camera", "CustomActor")


def from_udatasmith(path):
    """The selection tree written in a .udatasmith file (XML), read without Unreal.

    Actors nest through <children>; actors directly under the scene are the top level."""
    import xml.etree.ElementTree as ET
    nodes, top, stack = [], [], []
    for event, el in ET.iterparse(path, events=("start", "end")):
        if el.tag not in ACTOR_TAGS:
            if event == "end" and el.tag in ("StaticMesh", "MetaData", "Material", "MasterMaterial",
                                             "UEPbrMaterial", "Texture"):
                el.clear()
            continue
        if event == "start":
            depth = len(stack) + 1
            nodes.append({"depth": depth, "mesh": el.tag == "ActorMesh"})
            if depth == 1:
                top.append(el.get("label") or el.get("name") or "")
            stack.append(el.tag)
        else:
            stack.pop()
            if not stack:
                el.clear()
    return summarise(nodes, top)
