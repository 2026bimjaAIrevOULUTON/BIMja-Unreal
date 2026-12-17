"""Plans the optimise step for very heavy BIM scenes (hundreds of millions of triangles).

Pure Python, so it is tested without Unreal. The editor side (ue/optimise.py) reads each mesh
actor into a MeshInfo, asks this module what to do, and carries it out.

What the step does, in the same terms as BIMja Render's simplify step (Navisworks add-in):
  1. Repeated geometry shares one mesh (lossless). Datasmith can write every copy of a rack as
     its own static mesh, often with the vertices already in place. Two meshes match when they
     have the same vertex and triangle counts, the same material slots, the same size to 1 mm
     (also turned by quarter turns about the vertical) and the same sampled vertices after the
     move and turn. Each copy then points at one mesh, placed with a transform.
  2. Small parts are left out by size: items whose largest side is under min_size_cm.
  3. Very many actors become instanced static mesh components (pack), one per mesh and
     material set, with each item's name and metadata kept in a sidecar file.
Presets: none (sharing only), light (leave out under 5 cm), strong (under 15 cm, and Nanite
keeps half the triangles of big meshes); auto is light above 50,000 mesh actors, else none.
"""
import math

PRESETS = {
    "none": {"min_size_cm": 0.0, "nanite_keep_percent": None},
    "light": {"min_size_cm": 5.0, "nanite_keep_percent": None},
    "strong": {"min_size_cm": 15.0, "nanite_keep_percent": 0.5},
}
AUTO_ITEMS = 50000          # same threshold as BIMja Render's simplify auto
AUTO_PACK_ACTORS = 100000   # above this many mesh actors, pack them into instanced components
QUANTUM_CM = 0.1            # 1 mm
SAMPLES = 32


def options(o=None, mesh_actors=0):
    """Resolve the optimise options. o: {"preset", "min_size_cm", "share", "drop", "pack",
    "nanite_keep_percent", "delete_unused", "trust_size"}. Explicit values win over the preset."""
    o = dict(o or {})
    preset = str(o.get("preset", "auto")).strip().lower()
    asked = preset
    if preset == "auto":
        preset = "light" if mesh_actors > AUTO_ITEMS else "none"
    if preset not in PRESETS:
        raise ValueError("optimise preset must be none, auto, light or strong")
    r = {"preset": preset, "asked": asked, **PRESETS[preset],
         "share": bool(o.get("share", True)),
         "drop": o.get("drop", "hide"),
         "pack": o.get("pack", "auto"),
         "delete_unused": bool(o.get("delete_unused", True)),
         "trust_size": bool(o.get("trust_size", False))}
    if "min_size_cm" in o:
        v = float(o["min_size_cm"])
        if not 0 <= v <= 1000:
            raise ValueError("min_size_cm must be 0 to 1000")
        r["min_size_cm"] = v
    if "nanite_keep_percent" in o:
        v = o["nanite_keep_percent"]
        if v is not None and not 0 < float(v) <= 1:
            raise ValueError("nanite_keep_percent must be above 0 and at most 1")
        r["nanite_keep_percent"] = None if v is None else float(v)
    if r["drop"] not in ("hide", "delete"):
        raise ValueError('drop must be "hide" (reversible) or "delete"')
    if r["pack"] not in ("auto", True, False, "on", "off"):
        raise ValueError('pack must be "auto", true or false')
    return r


def should_pack(pack, mesh_actors):
    if pack in (True, "on"):
        return True
    if pack in (False, "off"):
        return False
    return mesh_actors > AUTO_PACK_ACTORS


# ---------------------------------------------------------------- geometry helpers

def size(box):
    """Largest side of a box {"min": [x, y, z], "max": [x, y, z]} (cm)."""
    return max(box["max"][i] - box["min"][i] for i in range(3))


def turn(k, x, y):
    """(x, y) turned by k quarter turns, positive yaw (Unreal: from +X towards +Y)."""
    k &= 3
    if k == 1:
        return -y, x
    if k == 2:
        return -x, -y
    if k == 3:
        return y, -x
    return x, y


def turned_box(box, k):
    xs, ys = [], []
    for x in (box["min"][0], box["max"][0]):
        for y in (box["min"][1], box["max"][1]):
            tx, ty = turn(k, x, y)
            xs.append(tx)
            ys.append(ty)
    return {"min": [min(xs), min(ys), box["min"][2]], "max": [max(xs), max(ys), box["max"][2]]}


def _q(v):
    return int(round(v / QUANTUM_CM))


def extent(box):
    return [box["max"][i] - box["min"][i] for i in range(3)]


def bucket_key(m):
    """Meshes that could match, whatever their quarter turn, share this key."""
    e = extent(m["box"])
    xy = sorted((_q(e[0]), _q(e[1])))
    return (m["verts"], m["tris"], tuple(m["materials"]), xy[0], xy[1], _q(e[2]))


def local_transform(proto_box, mesh_box, k):
    """The placement L with mesh = L(proto): turn by k quarter turns, then move by t."""
    tb = turned_box(proto_box, k)
    t = [mesh_box["min"][i] - tb["min"][i] for i in range(3)]
    return {"yaw": 90.0 * (k & 3), "translation": t}


def apply(L, p):
    x, y = turn(int(round(L["yaw"] / 90.0)), p[0], p[1])
    t = L["translation"]
    return [x + t[0], y + t[1], p[2] + t[2]]


def same_size(proto_box, mesh_box, k, tol=QUANTUM_CM):
    a, b = extent(turned_box(proto_box, k)), extent(mesh_box)
    return all(abs(a[i] - b[i]) <= tol for i in range(3))


def samples_match(L, proto_pts, mesh_pts, tol=QUANTUM_CM):
    if not proto_pts or len(proto_pts) != len(mesh_pts):
        return False
    for p, m in zip(proto_pts, mesh_pts):
        q = apply(L, p)
        if any(abs(q[i] - m[i]) > tol for i in range(3)):
            return False
    return True


def sample_indices(verts, n=SAMPLES):
    """Evenly spread vertex indices, always including the first and last."""
    if verts <= 0:
        return []
    if verts <= n:
        return list(range(verts))
    step = (verts - 1) / float(n - 1)
    return sorted({int(round(i * step)) for i in range(n)})


class Sharer:
    """Finds, for each mesh, an earlier mesh it is a moved and turned copy of.

    add(mesh) takes {"id", "verts", "tris", "materials", "box"} (local box, cm) and a
    points(mesh_id) callback that returns the sampled vertices (local, cm, at sample_indices)
    or None when they cannot be read. Returns (proto_id, L, verified) or None when the mesh is
    new (it then becomes a prototype)."""

    def __init__(self, points, trust_size=False):
        self._points = points
        self._trust_size = trust_size
        self._buckets = {}
        self._pts = {}
        self.checked_by_samples = 0
        self.checked_by_size_only = 0

    def _get(self, mid):
        if mid not in self._pts:
            self._pts[mid] = self._points(mid)
        return self._pts[mid]

    def add(self, m):
        key = bucket_key(m)
        for proto in self._buckets.get(key, []):
            for k in range(4):
                if not same_size(proto["box"], m["box"], k):
                    continue
                L = local_transform(proto["box"], m["box"], k)
                pp, mp = self._get(proto["id"]), self._get(m["id"])
                if pp is None or mp is None:
                    # Vertices unreadable: counts, materials and size to 1 mm all agree. Trusted only
                    # when asked (trust_size), and only unturned, because a turned box can fit by
                    # symmetry. Off by default so sharing stays lossless.
                    if k == 0 and self._trust_size:
                        self.checked_by_size_only += 1
                        return proto["id"], L, False
                    continue
                if samples_match(L, pp, mp):
                    self.checked_by_samples += 1
                    return proto["id"], L, True
        self._buckets.setdefault(key, []).append(m)
        return None


# ---------------------------------------------------------------- planning and reporting

def plan_drops(items, min_size_cm):
    """items: [{"box": world box cm, "tris": int, "label": str}]. Indices of items to leave out."""
    if not min_size_cm:
        return []
    return [i for i, it in enumerate(items) if size(it["box"]) < min_size_cm]


def pack_groups(entries, min_count=2):
    """entries: [{"mesh": path, "materials": [paths], "parent": parent id or ""}]. Groups of 2 or
    more with the same parent in the selection tree, mesh and materials, as {key: [indices]};
    single items stay as actors. Grouping by parent keeps the Navisworks tree: each group becomes
    one instanced component attached where its items were."""
    groups = {}
    for i, e in enumerate(entries):
        groups.setdefault((e.get("parent", ""), e["mesh"], tuple(e["materials"])), []).append(i)
    return {k: v for k, v in groups.items() if len(v) >= min_count}


def counts(actor_meshes, mesh_tris):
    """actor_meshes: mesh id per actor; mesh_tris: {mesh id: triangles}."""
    used = set(actor_meshes)
    return {"mesh_actors": len(actor_meshes),
            "unique_meshes": len(used),
            "triangles_placed": int(sum(mesh_tris.get(m, 0) for m in actor_meshes)),
            "triangles_stored": int(sum(mesh_tris.get(m, 0) for m in used))}


def human(n):
    n = float(n)
    for unit, d in (("billion", 1e9), ("million", 1e6), ("thousand", 1e3)):
        if n >= d:
            return f"{n / d:.1f} {unit}"
    return str(int(n))


def summary(before, after, dropped, shared, opts):
    lines = [f"Mesh actors {before['mesh_actors']:,} to {after['mesh_actors']:,}; "
             f"unique meshes {before['unique_meshes']:,} to {after['unique_meshes']:,}.",
             f"Triangles stored {human(before['triangles_stored'])} to {human(after['triangles_stored'])}; "
             f"placed {human(before['triangles_placed'])} to {human(after['triangles_placed'])}."]
    if shared:
        lines.append(f"{shared:,} items now share a mesh with an identical item.")
    if dropped:
        lines.append(f"{dropped:,} items under {opts['min_size_cm']:g} cm left out "
                     f"({'hidden, reversible' if opts['drop'] == 'hide' else 'deleted'}).")
    return " ".join(lines)


def estimate_mb(triangles_stored, bytes_per_triangle=14.0):
    """A rough figure for Nanite geometry on disk and in memory (about 14 bytes a triangle)."""
    return round(triangles_stored * bytes_per_triangle / 1e6, 1)


def ratio(a, b):
    return None if not b else round(a / float(b), 3)


def is_finite_box(box):
    return all(math.isfinite(v) for v in box["min"] + box["max"])
