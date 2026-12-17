"""Camera shots as keyframes, worked out from bounds and points (Unreal cm).

A shot is a dict that the `ue.cameras` module turns into a Cine Camera and a Level Sequence:
    {"name": str, "fps": int, "frames": int, "focal_mm": float,
     "keys": [{"frame": int, "location": [x, y, z], "rotation": {...}}]}
A still is a shot with one key and frames == 1.

Shot specs accepted by build_shot():
    {"type": "hero",    "bounds": B, "view_yaw": 225, "focal_mm": 24}
    {"type": "aerial",  "bounds": B, "view_yaw": 225, "elevation_deg": 35}
    {"type": "orbit",   "bounds": B, "seconds": 20, "elevation_deg": 30}
    {"type": "walkthrough", "points": [[x, y, z?], ...], "floor_z": z, "eye_height_cm": 160,
                        "speed_mps": 1.2, "holds": {"2": 1.5}}
    {"type": "still_at", "location": [x, y, z], "target": [x, y, z]}   ("still" also works)
    {"type": "aisle_walk" | "aisle_end_still", "boxes": [...], "aisle": index or "widest"}
"""
import math
from . import geom

DEFAULT_FPS = 30


def _key(frame, loc, rot):
    return {"frame": int(frame), "location": [round(v, 2) for v in loc], "rotation": rot}


def _distance_for(bounds, focal_mm, margin=1.15):
    sx, sy, sz = geom.bounds_size(bounds)
    radius = 0.5 * math.sqrt(sx * sx + sy * sy + sz * sz)
    half = math.radians(geom.hfov_deg(focal_mm) / 2)
    return margin * radius / math.tan(half)


def hero(bounds, view_yaw=225.0, focal_mm=24.0, eye_height_cm=170.0, name="Hero", **_):
    c = geom.bounds_center(bounds)
    d = _distance_for(bounds, focal_mm)
    a = math.radians(view_yaw)
    eye = [c[0] + d * math.cos(a), c[1] + d * math.sin(a), bounds["min"][2] + eye_height_cm]
    target = [c[0], c[1], bounds["min"][2] + 0.35 * geom.bounds_size(bounds)[2]]
    return still_at(eye, target, focal_mm, name)


def aerial(bounds, view_yaw=225.0, elevation_deg=35.0, focal_mm=28.0, name="Aerial", **_):
    c = geom.bounds_center(bounds)
    d = _distance_for(bounds, focal_mm, 1.25)
    a, e = math.radians(view_yaw), math.radians(elevation_deg)
    eye = [c[0] + d * math.cos(e) * math.cos(a), c[1] + d * math.cos(e) * math.sin(a), c[2] + d * math.sin(e)]
    return still_at(eye, c, focal_mm, name)


def still_at(location, target, focal_mm=24.0, name="Still", **_):
    return {"name": name, "fps": DEFAULT_FPS, "frames": 1, "focal_mm": focal_mm,
            "keys": [_key(0, location, geom.look_at(location, target))]}


def orbit(bounds, seconds=20.0, elevation_deg=30.0, focal_mm=28.0, start_yaw=225.0,
          fps=DEFAULT_FPS, step_deg=15.0, name="Orbit", **_):
    c = geom.bounds_center(bounds)
    d = _distance_for(bounds, focal_mm, 1.2)
    e = math.radians(elevation_deg)
    frames = max(2, int(round(seconds * fps)))
    steps = int(round(360 / step_deg))
    keys, yaws = [], []
    for k in range(steps + 1):
        a = math.radians(start_yaw + k * step_deg)
        eye = [c[0] + d * math.cos(e) * math.cos(a), c[1] + d * math.cos(e) * math.sin(a), c[2] + d * math.sin(e)]
        rot = geom.look_at(eye, c)
        yaws.append(rot["yaw"])
        keys.append(_key(round(k * (frames - 1) / steps), eye, rot))
    for key, y in zip(keys, geom.unwrap_yaws(yaws)):
        key["rotation"]["yaw"] = round(y, 4)
    return {"name": name, "fps": fps, "frames": frames, "focal_mm": focal_mm, "keys": keys}


def walkthrough(points, floor_z=None, eye_height_cm=160.0, speed_mps=1.2, fps=DEFAULT_FPS,
                focal_mm=20.0, holds=None, name="Walkthrough", **_):
    """Camera at eye height along points, at walking speed, facing the way it moves.

    At each corner the camera faces halfway between the incoming and outgoing directions,
    so turns start before the corner and finish after it. holds maps a point index to seconds
    to pause there.
    """
    if len(points) < 2:
        raise ValueError("a walkthrough needs at least two points")
    holds = {int(k): float(v) for k, v in (holds or {}).items()}
    pts = []
    for p in points:
        z = (p[2] if len(p) > 2 else floor_z)
        if z is None:
            raise ValueError("give floor_z or a z for every point")
        pts.append([float(p[0]), float(p[1]), float(z) + eye_height_cm])
    dirs = []
    for i in range(len(pts)):
        a = pts[max(i - 1, 0)]
        b = pts[min(i + 1, len(pts) - 1)]
        if i == 0:
            a = pts[0]
        dirs.append(math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])))
    yaws = geom.unwrap_yaws(dirs)
    cm_per_frame = speed_mps * 100.0 / fps
    keys, frame = [], 0.0
    for i, p in enumerate(pts):
        if i:
            frame += math.dist(pts[i - 1][:2], pts[i][:2]) / cm_per_frame
        rot = {"pitch": -2.0, "yaw": round(yaws[i], 4), "roll": 0.0}
        keys.append(_key(round(frame), p, rot))
        if holds.get(i):
            frame += holds[i] * fps
            keys.append(_key(round(frame), p, dict(rot)))
    return {"name": name, "fps": fps, "frames": int(round(frame)) + 1, "focal_mm": focal_mm, "keys": keys}


# ---- data centre aisles -------------------------------------------------------------

def _cluster(values, tol):
    order = sorted(range(len(values)), key=lambda i: values[i])
    groups, cur = [], [order[0]]
    for i in order[1:]:
        if values[i] - values[cur[-1]] <= tol:
            cur.append(i)
        else:
            groups.append(cur)
            cur = [i]
    groups.append(cur)
    return groups


def find_aisles(boxes, row_tolerance_cm=60.0, min_aisle_cm=80.0, max_aisle_cm=400.0, min_row_items=3):
    """Find rows of equipment (racks) and the aisles between them.

    boxes: [{"min": [x, y, z], "max": [x, y, z]}] for the items that form rows.
    Returns {"row_axis": "x"|"y", "rows": [...], "aisles": [...]}; each aisle has
    "start", "end" (on the floor, cm), "width_cm" and "between" (row indices).
    """
    if len(boxes) < 2 * min_row_items:
        raise ValueError("not enough items to find rows")
    centres = [geom.bounds_center(b) for b in boxes]
    best = None
    for perp in (0, 1):
        vals = [c[perp] for c in centres]
        # A real row has its items side by side, so their centres barely differ across the row.
        # Items placed along a row chain into one long cluster instead; drop those.
        groups = [g for g in _cluster(vals, row_tolerance_cm)
                  if len(g) >= min_row_items and max(vals[i] for i in g) - min(vals[i] for i in g) <= 2 * row_tolerance_cm]
        score = sum(len(g) for g in groups)
        if groups and (best is None or score > best[0]):
            best = (score, perp, groups)
    if best is None:
        raise ValueError("no rows found")
    _, perp, groups = best
    along = 1 - perp
    rows = []
    for g in groups:
        rows.append({"items": len(g),
                     "perp_min": min(boxes[i]["min"][perp] for i in g),
                     "perp_max": max(boxes[i]["max"][perp] for i in g),
                     "along_min": min(boxes[i]["min"][along] for i in g),
                     "along_max": max(boxes[i]["max"][along] for i in g)})
    rows.sort(key=lambda r: r["perp_min"])
    floor_z = min(b["min"][2] for b in boxes)
    aisles = []
    for i in range(len(rows) - 1):
        a, b = rows[i], rows[i + 1]
        gap = b["perp_min"] - a["perp_max"]
        if not (min_aisle_cm <= gap <= max_aisle_cm):
            continue
        mid = (a["perp_max"] + b["perp_min"]) / 2
        lo, hi = max(a["along_min"], b["along_min"]), min(a["along_max"], b["along_max"])
        if hi <= lo:
            continue
        start, end = [0.0, 0.0, floor_z], [0.0, 0.0, floor_z]
        start[perp] = end[perp] = round(mid, 2)
        start[along], end[along] = round(lo - 150, 2), round(hi + 150, 2)
        aisles.append({"between": [i, i + 1], "width_cm": round(gap, 2), "start": start, "end": end,
                       "length_cm": round(hi - lo, 2)})
    return {"row_axis": "xy"[along], "rows": rows, "aisles": aisles}


def _pick_aisle(found, which):
    aisles = found["aisles"]
    if not aisles:
        raise ValueError("no aisles found between rows")
    if which in (None, "widest"):
        return max(aisles, key=lambda a: (a["width_cm"], a["length_cm"]))
    return aisles[int(which)]


def aisle_walk(boxes, aisle="widest", speed_mps=1.0, eye_height_cm=160.0, name="Aisle walk", **kw):
    a = _pick_aisle(find_aisles(boxes), aisle)
    return walkthrough([a["start"], a["end"]], eye_height_cm=eye_height_cm, speed_mps=speed_mps,
                       name=name, focal_mm=kw.get("focal_mm", 20.0))


def aisle_end_still(boxes, aisle="widest", eye_height_cm=160.0, focal_mm=24.0, name="Aisle", **_):
    a = _pick_aisle(find_aisles(boxes), aisle)
    eye = [a["start"][0], a["start"][1], a["start"][2] + eye_height_cm]
    far = [a["end"][0], a["end"][1], a["end"][2] + eye_height_cm * 0.9]
    return still_at(eye, far, focal_mm, name)


BUILDERS = {"hero": hero, "aerial": aerial, "orbit": orbit, "walkthrough": walkthrough,
            "still": lambda **kw: still_at(kw.pop("location"), kw.pop("target"), **kw),
            "still_at": lambda **kw: still_at(kw.pop("location"), kw.pop("target"), **kw),
            "aisle_walk": aisle_walk, "aisle_end_still": aisle_end_still}


def build_shot(spec):
    spec = dict(spec)
    kind = spec.pop("type", None)
    if kind not in BUILDERS:
        raise ValueError(f"unknown shot type {kind!r}; use one of {sorted(BUILDERS)}")
    shot = BUILDERS[kind](**spec)
    if spec.get("name"):
        shot["name"] = spec["name"]
    return shot
