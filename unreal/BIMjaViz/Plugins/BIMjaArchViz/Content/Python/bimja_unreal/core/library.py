"""The BIMja material library: neutral, presentation-grade finishes made from one master material.

Colours are linear RGB. `ue.materials.create_library` turns each entry into a Material Instance
named MI_<Name without spaces> under /Game/BIMja/Materials. Swap any entry for a richer asset
(for example a scanned material from Fab) by changing the library path in a rules file.
"""
FOLDER = "/Game/BIMja/Materials"

# name: (base colour, roughness, metallic, kind)   kind: surface | glass | emissive
LIBRARY = {
    "Painted steel white":   ((0.78, 0.78, 0.76), 0.45, 0.0, "surface"),
    "Painted steel grey":    ((0.30, 0.31, 0.32), 0.45, 0.0, "surface"),
    "Galvanised steel":      ((0.56, 0.57, 0.58), 0.38, 1.0, "surface"),
    "Brushed aluminium":     ((0.91, 0.92, 0.92), 0.30, 1.0, "surface"),
    "Rack powder coat":      ((0.018, 0.019, 0.021), 0.55, 0.0, "surface"),
    "Containment panel":     ((0.05, 0.05, 0.055), 0.40, 0.0, "surface"),
    "Copper":                ((0.95, 0.64, 0.54), 0.32, 1.0, "surface"),
    "Busway grey":           ((0.42, 0.43, 0.44), 0.40, 0.0, "surface"),
    "Equipment white":       ((0.82, 0.83, 0.84), 0.40, 0.0, "surface"),
    "Plant green":           ((0.16, 0.30, 0.20), 0.45, 0.0, "surface"),
    "Chilled water blue":    ((0.06, 0.20, 0.50), 0.40, 0.0, "surface"),
    "Condenser water green": ((0.10, 0.38, 0.18), 0.40, 0.0, "surface"),
    "Pipe insulation":       ((0.80, 0.80, 0.78), 0.70, 0.0, "surface"),
    "Fire red":              ((0.55, 0.03, 0.02), 0.40, 0.0, "surface"),
    "Raised floor tile":     ((0.62, 0.63, 0.64), 0.60, 0.0, "surface"),
    "Epoxy floor":           ((0.30, 0.31, 0.32), 0.25, 0.0, "surface"),
    "Concrete":              ((0.48, 0.47, 0.45), 0.85, 0.0, "surface"),
    "Plasterboard":          ((0.80, 0.80, 0.78), 0.90, 0.0, "surface"),
    "Ceiling tile":          ((0.85, 0.85, 0.84), 0.90, 0.0, "surface"),
    "Metal cladding":        ((0.40, 0.42, 0.45), 0.35, 1.0, "surface"),
    "Louvre dark grey":      ((0.08, 0.085, 0.09), 0.45, 1.0, "surface"),
    "Door":                  ((0.25, 0.26, 0.27), 0.40, 0.0, "surface"),
    "Asphalt":               ((0.05, 0.05, 0.05), 0.90, 0.0, "surface"),
    "Paving":                ((0.40, 0.39, 0.37), 0.85, 0.0, "surface"),
    "Grass":                 ((0.07, 0.15, 0.04), 0.95, 0.0, "surface"),
    "Fence":                 ((0.12, 0.14, 0.13), 0.50, 1.0, "surface"),
    "Clear glass":           ((0.90, 0.95, 0.95), 0.02, 0.0, "glass"),
    "Light panel":           ((1.0, 0.97, 0.92), 0.50, 0.0, "emissive"),
}


def asset_name(name):
    return "MI_" + "".join(w[:1].upper() + w[1:] for w in name.replace("-", " ").split())


def library_paths(folder=FOLDER):
    return {name: f"{folder}/{asset_name(name)}.{asset_name(name)}" for name in LIBRARY}
