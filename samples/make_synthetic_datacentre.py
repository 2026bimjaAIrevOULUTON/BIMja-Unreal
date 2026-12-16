#!/usr/bin/env python3
"""Write a public, synthetic one-hall data centre as a binary glTF (.glb).

Use it to try the BIMja Unreal flow without any real project data:
    python samples/make_synthetic_datacentre.py samples/out/synthetic_dc.glb
then in Unreal call import_gltf (or the bridge) and run the same material rules, lighting and
shots. Names follow the patterns the data centre rules look for (Rack 42U, CRAH, Generator...).
Geometry is boxes only; units are metres, Y up (glTF convention).
"""
import json
import struct
import sys


def box_mesh():
    # unit cube centred at origin, 24 vertices with normals
    faces = [((1, 0, 0), [(1, -1, -1), (1, 1, -1), (1, 1, 1), (1, -1, 1)]),
             ((-1, 0, 0), [(-1, -1, 1), (-1, 1, 1), (-1, 1, -1), (-1, -1, -1)]),
             ((0, 1, 0), [(-1, 1, -1), (-1, 1, 1), (1, 1, 1), (1, 1, -1)]),
             ((0, -1, 0), [(-1, -1, 1), (-1, -1, -1), (1, -1, -1), (1, -1, 1)]),
             ((0, 0, 1), [(-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)]),
             ((0, 0, -1), [(1, -1, -1), (-1, -1, -1), (-1, 1, -1), (1, 1, -1)])]
    pos, nrm, idx = [], [], []
    for n, quad in faces:
        b = len(pos)
        for v in quad:
            pos.append(tuple(c * 0.5 for c in v))
            nrm.append(n)
        idx += [b, b + 1, b + 2, b, b + 2, b + 3]
    return pos, nrm, idx


# (category, display colour, roughness, metallic)
MATS = {
    "Concrete": ((0.55, 0.55, 0.53), 0.9, 0.0),
    "Rack": ((0.05, 0.05, 0.06), 0.5, 0.6),
    "Containment glass": ((0.7, 0.8, 0.85), 0.05, 0.0),
    "Plant": ((0.75, 0.76, 0.78), 0.4, 0.8),
    "Cable tray": ((0.8, 0.8, 0.8), 0.35, 1.0),
    "Cladding": ((0.6, 0.62, 0.65), 0.5, 0.7),
    "Asphalt": ((0.12, 0.12, 0.12), 0.95, 0.0),
    "Grass": ((0.15, 0.35, 0.1), 0.9, 0.0),
}


def build():
    nodes = []

    def add(name, mat, size, centre, props):
        nodes.append({"name": name, "mat": mat, "scale": size, "translation": centre,
                      "extras": props})

    # building shell 60 x 36 m, 6 m high
    add("Floor Slab L00", "Concrete", (60, 0.3, 36), (0, -0.15, 0), {"Element_Category": "Floors"})
    add("Raised Floor Hall 1", "Concrete", (40, 0.6, 24), (-6, 0.3, 0), {"Element_Category": "Floors"})
    add("Ceiling Hall 1", "Concrete", (40, 0.1, 24), (-6, 4.5, 0), {"Element_Category": "Ceilings"})
    add("Roof Main", "Cladding", (60, 0.4, 36), (0, 6.2, 0), {"Element_Category": "Roofs"})
    for i, (sz, c) in enumerate([((60, 6, 0.3), (0, 3, 18)), ((60, 6, 0.3), (0, 3, -18)),
                                 ((0.3, 6, 36), (30, 3, 0)), ((0.3, 6, 36), (-30, 3, 0))]):
        add(f"Wall Cladding Panel W{i+1}", "Cladding", sz, c, {"Element_Category": "Walls"})
    # data hall: 6 rows x 14 racks, hot aisle containment every second pair
    for r in range(6):
        z = -9 + r * 3.6
        for k in range(14):
            x = -20 + k * 0.6
            add(f"Rack 42U H1-R{r+1}-{k+1}", "Rack", (0.6, 2.0, 1.2), (x + 6, 1.6, z),
                {"Element_Category": "Specialty Equipment", "Identity Data_Mark": f"R{r+1}-{k+1}"})
        if r % 2 == 0:
            add(f"Hot Aisle Containment Glass H1-A{r//2+1}", "Containment glass", (8.4, 1.6, 0.05),
                (-11.8 + 6 + 3.9, 3.4, z + 1.8), {"Element_Category": "Generic Models"})
        add(f"Cable Tray Ladder H1-R{r+1}", "Cable tray", (8.4, 0.1, 0.45), (-2.1, 4.0, z),
            {"Element_Category": "Cable Trays"})
    for k in range(4):
        add(f"CRAH Unit H1-{k+1}", "Plant", (2.5, 2.2, 0.9), (-24, 1.7, -9 + k * 6),
            {"Element_Category": "Mechanical Equipment"})
    # electrical room
    for k in range(6):
        add(f"UPS Cabinet E1-{k+1}", "Plant", (1.2, 2.0, 0.8), (20, 1.0, -12 + k * 1.4),
            {"Element_Category": "Electrical Equipment"})
        add(f"Switchboard LV E1-{k+1}", "Plant", (1.0, 2.2, 0.6), (24, 1.1, -12 + k * 1.4),
            {"Element_Category": "Electrical Equipment"})
    # plant yard
    for k in range(4):
        add(f"Generator Set GEN-{k+1}", "Plant", (12, 3.5, 3), (-20 + k * 14, 1.75, 30),
            {"Element_Category": "Electrical Equipment"})
        add(f"Chiller Air Cooled CH-{k+1}", "Plant", (10, 2.5, 2.4), (-20 + k * 14, 7.5, -10 + (k % 2) * 8),
            {"Element_Category": "Mechanical Equipment"})
    add("Site Road Asphalt", "Asphalt", (140, 0.1, 10), (0, -0.05, 45), {"Element_Category": "Topography"})
    add("Landscape Grass", "Grass", (160, 0.05, 140), (0, -0.2, 0), {"Element_Category": "Topography"})
    return nodes


def write_glb(path, nodes):
    pos, nrm, idx = box_mesh()
    vb = b"".join(struct.pack("<3f", *p) for p in pos)
    nb = b"".join(struct.pack("<3f", *n) for n in nrm)
    ib = b"".join(struct.pack("<H", i) for i in idx)
    blob = vb + nb + ib
    blob += b"\0" * ((4 - len(blob) % 4) % 4)
    mat_names = list(MATS)
    gltf = {
        "asset": {"version": "2.0", "generator": "BIMja Unreal synthetic sample"},
        "scene": 0,
        "buffers": [{"byteLength": len(blob)}],
        "bufferViews": [
            {"buffer": 0, "byteOffset": 0, "byteLength": len(vb), "target": 34962},
            {"buffer": 0, "byteOffset": len(vb), "byteLength": len(nb), "target": 34962},
            {"buffer": 0, "byteOffset": len(vb) + len(nb), "byteLength": len(ib), "target": 34963}],
        "accessors": [
            {"bufferView": 0, "componentType": 5126, "count": len(pos), "type": "VEC3",
             "min": [-0.5] * 3, "max": [0.5] * 3},
            {"bufferView": 1, "componentType": 5126, "count": len(nrm), "type": "VEC3"},
            {"bufferView": 2, "componentType": 5123, "count": len(idx), "type": "SCALAR"}],
        "materials": [{"name": m, "pbrMetallicRoughness": {
            "baseColorFactor": list(MATS[m][0]) + [0.35 if "glass" in m else 1.0],
            "roughnessFactor": MATS[m][1], "metallicFactor": MATS[m][2]},
            **({"alphaMode": "BLEND"} if "glass" in m else {})} for m in mat_names],
        "meshes": [{"name": f"Box {m}", "primitives": [{"attributes": {"POSITION": 0, "NORMAL": 1},
                                                        "indices": 2, "material": i}]}
                   for i, m in enumerate(mat_names)],
        "nodes": [], "scenes": [{"name": "Synthetic data centre", "nodes": []}],
    }
    for n in nodes:
        gltf["nodes"].append({"name": n["name"], "mesh": mat_names.index(n["mat"]),
                              "scale": list(n["scale"]), "translation": list(n["translation"]),
                              "extras": n["extras"]})
    gltf["scenes"][0]["nodes"] = list(range(len(nodes)))
    js = json.dumps(gltf, separators=(",", ":")).encode()
    js += b" " * ((4 - len(js) % 4) % 4)
    total = 12 + 8 + len(js) + 8 + len(blob)
    with open(path, "wb") as f:
        f.write(struct.pack("<4sII", b"glTF", 2, total))
        f.write(struct.pack("<I4s", len(js), b"JSON") + js)
        f.write(struct.pack("<I4s", len(blob), b"BIN\0") + blob)
    return len(nodes)


if __name__ == "__main__":
    import os
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "out", "synthetic_dc.glb")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    print(f"wrote {write_glb(out, build())} items to {out}")
