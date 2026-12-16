#!/usr/bin/env python3
"""Guard: stop client or employer project data from being committed.

Fails if a tracked or staged file has a model, export or render extension, or contains one of
the terms listed in a local, untracked `.nda-terms` file (one term per line, never committed).

    python scripts/check_no_project_data.py
"""
import os
import re
import subprocess
import sys

BLOCKED_EXT = {".udatasmith", ".udsmesh", ".nwd", ".nwc", ".nwf", ".rvt", ".rfa", ".ifc", ".fbx",
               ".glb", ".gltf", ".uasset", ".umap", ".exr", ".mp4", ".mov", ".dwg", ".usd", ".usdz"}
ALLOWED = {"unreal/BIMjaViz/Content/.gitkeep"}
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def tracked():
    out = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"],
                         cwd=ROOT, capture_output=True, text=True, check=True).stdout
    return [p for p in out.splitlines() if p]


def terms():
    path = os.path.join(ROOT, ".nda-terms")
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return [t.strip() for t in f if t.strip() and not t.startswith("#")]


def main():
    problems = []
    words = terms()
    rx = re.compile("|".join(re.escape(w) for w in words), re.IGNORECASE) if words else None
    for p in tracked():
        if p in ALLOWED or p == ".nda-terms":
            continue
        if os.path.splitext(p)[1].lower() in BLOCKED_EXT:
            problems.append(f"{p}: model, export or render file")
            continue
        if rx:
            if rx.search(p):
                problems.append(f"{p}: file name matches a protected term")
                continue
            full = os.path.join(ROOT, p)
            try:
                with open(full, encoding="utf-8", errors="ignore") as f:
                    if rx.search(f.read()):
                        problems.append(f"{p}: contains a protected term")
            except OSError:
                pass
    if problems:
        print("Project data check failed:\n  " + "\n  ".join(problems))
        return 1
    print(f"Project data check passed ({'with' if words else 'without'} a local .nda-terms list).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
