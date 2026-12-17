"""The one-input flow: everything the pipeline does with a single .udatasmith path.

plan_job() checks the path and fills in defaults; the editor side (ue/pipeline.py) runs the
stages in order and records progress. Names come from the file name, so nothing about the
project is typed into the repository.
"""
import os
import re

STAGES = ["level", "import", "optimise", "nanite", "library", "classify", "materials", "pack", "lighting",
          "shots", "save", "render"]


def safe_name(path):
    base = os.path.splitext(os.path.basename(path.replace("\\", "/")))[0]
    name = re.sub(r"[^A-Za-z0-9_]+", "_", base).strip("_")
    if not name:
        raise ValueError(f"cannot make a name from {path!r}")
    if name[0].isdigit():
        name = "M_" + name
    return name[:48]


def _optimise(v):
    if v in (None, False, "off"):
        return {"preset": "none", "share": False, "pack": False}
    if isinstance(v, str):
        return {"preset": v}
    if isinstance(v, dict):
        return dict(v)
    raise ValueError("optimise must be a preset name or an object of options")


def plan_job(datasmith_path, options=None):
    o = dict(options or {})
    p = datasmith_path.strip().strip('"')
    if not p.lower().endswith(".udatasmith"):
        raise ValueError("give the path of a .udatasmith file (the folder next to it holds the meshes)")
    name = o.get("name") or safe_name(p)
    return {
        "datasmith": p,
        "name": name,
        "content_folder": o.get("content_folder", f"/Game/BIMja/Projects/{name}"),
        "level": o.get("level", f"/Game/BIMja/Projects/{name}/Maps/{name}_ArchViz"),
        "import": {"lights": bool(o.get("import_lights", False)),
                   "cameras": bool(o.get("import_cameras", True)),
                   "lightmap_uvs": False},
        "nanite": bool(o.get("nanite", True)),
        # optimise: a preset name ("auto", "none", "light", "strong") or a dict of core.optimise
        # options, e.g. {"preset": "light", "min_size_cm": 8, "pack": false}
        "optimise": _optimise(o.get("optimise", "auto")),
        "materials": o.get("materials", "datacentre"),       # "datacentre", "keep", or a rules file path
        "lighting": o.get("lighting", "exterior_day"),
        "lighting_overrides": o.get("lighting_overrides", {}),
        "interior_lighting": bool(o.get("interior_lighting", True)),
        "shots": o.get("shots", "datacentre"),               # "datacentre" or a list of shot specs
        "render": o.get("render", None),                     # None = do not render; else a preset name
        "output_dir": o.get("output_dir", ""),               # default: <project>/Saved/BIMjaRenders/<name>
        "stages": [s for s in STAGES if s not in set(o.get("skip", []))],
    }
