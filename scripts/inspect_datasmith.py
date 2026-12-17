#!/usr/bin/env python3
"""Look inside a Navisworks Datasmith export before importing it, without Unreal.

Reads only the .udatasmith scene file (XML) and the sizes of the files next to it, and prints
counts. Nothing is uploaded or copied. Answers the questions that decide the optimise settings:

  - Did the exporter already share meshes between copies (several actors pointing at one
    static mesh)? If not, the optimise step's sharing has the most to gain.
  - How many meshes were written with identical content (same mesh file hash)?
  - How many meshes are small (largest side under 5 cm or 15 cm), where the file records a size?
  - How much the mesh files weigh, and how many metadata blocks came across.
  - How deep the Navisworks selection tree came across, level by level.

Usage:  python -I scripts/inspect_datasmith.py "D:\\Exports\\Model.udatasmith" [--json]
"""
import json
import os
import sys
import xml.etree.ElementTree as ET
from collections import Counter

SMALL_CM = (5.0, 15.0)

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "unreal", "BIMjaViz",
                                "Plugins", "BIMjaArchViz", "Content", "Python"))
from bimja_unreal.core import tree as tree_core  # noqa: E402  (pure Python, no Unreal needed)


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def inspect(path):
    base = os.path.dirname(os.path.abspath(path))
    meshes, actors = {}, []
    host = sdk = None
    metadata = 0
    hashes = Counter()
    depth = 0
    for event, el in ET.iterparse(path, events=("start", "end")):
        tag = el.tag
        if event == "start":
            depth += 1
            continue
        depth -= 1
        if tag == "Host":
            host = (el.text or "").strip()
        elif tag == "SDKVersion":
            sdk = (el.text or "").strip()
        elif tag == "StaticMesh":
            name = el.get("name", "")
            info = {"file": None, "size": None, "hash": None, "materials": 0}
            f = el.find("file")
            if f is not None:
                info["file"] = f.get("path")
            s = el.find("Size")
            if s is not None:
                dims = [_f(s.get(k)) for k in ("x", "y", "z")]
                if all(d is not None for d in dims):
                    info["size"] = dims
            h = el.find("Hash")
            if h is not None and h.get("value"):
                info["hash"] = h.get("value")
                hashes[info["hash"]] += 1
            info["materials"] = len(el.findall("Material"))
            meshes[name] = info
            el.clear()
        elif tag == "ActorMesh":
            m = el.find("mesh")
            actors.append(m.get("name") if m is not None else None)
            # children stay attached to the parent element until the parent ends
        elif tag == "MetaData":
            metadata += 1
            el.clear()
    uses = Counter(a for a in actors if a)
    shared_actors = sum(n for n in uses.values() if n > 1)
    files_bytes, missing = 0, 0
    for info in meshes.values():
        if info["file"]:
            p = os.path.join(base, info["file"].replace("\\", "/"))
            if os.path.isfile(p):
                files_bytes += os.path.getsize(p)
            else:
                missing += 1
    sized = [max(i["size"]) for i in meshes.values() if i["size"]]
    dup_hash_meshes = sum(n for n in hashes.values() if n > 1)
    r = {
        "file": os.path.basename(path),
        "exporter": host, "sdk_version": sdk,
        "static_meshes": len(meshes),
        "mesh_actors": len(actors),
        "meshes_used_by_more_than_one_actor": sum(1 for n in uses.values() if n > 1),
        "actors_on_a_shared_mesh": shared_actors,
        "meshes_with_a_size": len(sized),
        "meshes_with_identical_content": dup_hash_meshes if hashes else None,
        "metadata_blocks": metadata,
        "mesh_files_mb": round(files_bytes / 1e6, 1),
        "mesh_files_missing": missing,
    }
    for cm in SMALL_CM:
        r[f"meshes_under_{int(cm)}_cm"] = sum(1 for s in sized if s < cm) if sized else None
    t = tree_core.from_udatasmith(path)
    r["selection_tree"] = {"depth": t["depth"], "top_level_count": t.get("top_level_count", 0),
                           "top_level": t.get("top_level", [])[:10], "levels": t["levels"]}
    r["reading"] = advice(r)
    return r


def advice(r):
    out = []
    if r["mesh_actors"]:
        share = r["actors_on_a_shared_mesh"] / float(r["mesh_actors"])
        if share >= 0.5:
            out.append(f"The exporter already shares meshes: {share:.0%} of mesh actors use a mesh another "
                       "actor also uses. Sharing in Unreal will find little more.")
        else:
            out.append(f"Only {share:.0%} of mesh actors share a mesh, so repeated items were written as "
                       "separate meshes. The optimise step's sharing should help.")
    if r["meshes_with_identical_content"]:
        out.append(f"{r['meshes_with_identical_content']:,} meshes have the same content as another mesh "
                   "(same file hash), so they are exact copies.")
    if r["meshes_with_a_size"] and r["meshes_under_5_cm"] is not None:
        out.append(f"{r['meshes_under_5_cm']:,} meshes are under 5 cm and {r['meshes_under_15_cm']:,} under 15 cm. "
                   "Meshes are often several items merged, so small parts inside them stay.")
    elif r["static_meshes"]:
        out.append("The file records no mesh sizes; the optimise step measures them after import.")
    t = r.get("selection_tree") or {}
    if t.get("depth"):
        out.append(f"The selection tree came across {t['depth']} levels deep with {t['top_level_count']:,} "
                   "items at the top. Datasmith keeps this tree in Unreal's Outliner; levels below the "
                   "Merge level chosen at export were combined into single meshes.")
    if r["mesh_actors"] > 50000:
        out.append(f"{r['mesh_actors']:,} mesh actors: the optimise step's auto preset will use light "
                   "(small parts under 5 cm left out).")
    if r["mesh_actors"] > 100000:
        out.append("Above 100,000 mesh actors the pipeline also packs repeated items into instanced components.")
    return out


def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    if len(args) != 1 or not args[0].lower().endswith(".udatasmith"):
        print(__doc__)
        return 2
    r = inspect(args[0])
    if "--json" in argv:
        print(json.dumps(r, indent=1))
    else:
        for k, v in r.items():
            if k != "reading":
                print(f"{k}: {v}")
        print()
        for line in r["reading"]:
            print("- " + line)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
