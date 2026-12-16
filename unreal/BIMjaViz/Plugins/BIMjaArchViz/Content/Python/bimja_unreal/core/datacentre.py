"""Data centre knowledge: how to recognise each kind of element in a BIM export, which finish
it gets, and which shots a data centre walkthrough should show.

Recognition looks at the actor label and every metadata value (Navisworks properties arrive
as "<Tab>_<Property>", for example Item_Name, Item_Type, Element_Category, Element_Family).
Revit category names that pass through Navisworks (Specialty Equipment, Cable Trays, ...)
are matched too. Order matters: the first category whose pattern matches wins.
"""
from .library import library_paths

# key, title, pattern (case-insensitive regex), library material
CATEGORIES = [
    ("glass",        "Glazing",                    r"glass|glazing|curtain panel|window pane", "Clear glass"),
    ("containment",  "Aisle containment",          r"containment|aisle (door|roof|panel)|blanking|chimney", "Containment panel"),
    ("rack",         "Racks and cabinets",         r"\brack|cabinet|42u|45u|48u|\bserver|network enclosure", "Rack powder coat"),
    ("cooling_unit", "CRAH / CRAC / fan walls",    r"crah|crac|fan ?wall|in-?row cool|cooling unit|computer room air", "Equipment white"),
    ("ahu",          "Air handling units",         r"\bahu\b|air handl|\bdoas\b|\bmau\b", "Painted steel grey"),
    ("chiller",      "Chillers and dry coolers",   r"chiller|dry ?cooler|adiabatic|cooling tower|condenser unit", "Painted steel white"),
    ("generator",    "Generators",                 r"generator|\bgenset|\bdg ?set|diesel|fuel tank|day tank", "Plant green"),
    ("electrical",   "UPS, switchgear and PDUs",   r"\bups\b|switchgear|switchboard|\bmsb\b|\bpdu\b|\brpp\b|panelboard|transformer|\bsts\b|battery|\bbess\b|electrical equipment", "Equipment white"),
    ("busway",       "Busway",                     r"busway|bus ?duct|busbar|track ?bus", "Busway grey"),
    ("cable_tray",   "Cable tray and ladder",      r"cable ?tray|ladder|basket|wire ?mesh|fibre ?(tray|runner)|fiber ?(tray|runner)|cable trays", "Galvanised steel"),
    ("conduit",      "Conduit",                    r"conduit", "Galvanised steel"),
    ("fire",         "Fire protection",            r"sprinkler|fire|vesda|suppression|inergen|novec|fm-?200|hose reel", "Fire red"),
    ("chw_pipe",     "Chilled water pipework",     r"\bchw|chilled water|\bchws|\bchwr", "Chilled water blue"),
    ("cw_pipe",      "Condenser and process water",r"\bcws\b|\bcwr\b|condenser water|\bpcw\b|process cooling|\btcs\b", "Condenser water green"),
    ("pipe",         "Other pipework",             r"\bpipe|piping|valve|pump|insulation", "Pipe insulation"),
    ("duct",         "Ductwork",                   r"\bduct|diffuser|grille|damper", "Galvanised steel"),
    ("raised_floor", "Raised floor",               r"raised floor|access floor|floor tile|pedestal|perforated tile", "Raised floor tile"),
    ("ceiling",      "Ceilings",                   r"ceiling", "Ceiling tile"),
    ("lighting",     "Light fittings",             r"light(ing)? fixture|luminaire|light fitting|lighting fixtures", "Light panel"),
    ("door",         "Doors",                      r"\bdoor", "Door"),
    ("louvre",       "Louvres",                    r"louv(re|er)", "Louvre dark grey"),
    ("cladding",     "Facade cladding",            r"cladding|facade|façade|wall panel|insulated panel|curtain wall", "Metal cladding"),
    ("roof",         "Roofs",                      r"\broof", "Galvanised steel"),
    ("structure",    "Structure",                  r"structural|column|beam|framing|foundation|\bslab|footing|steel frame", "Concrete"),
    ("floor",        "Floors",                     r"\bfloor", "Epoxy floor"),
    ("wall",         "Walls and partitions",       r"\bwall|partition|blockwork|plasterboard", "Plasterboard"),
    ("site_road",    "Roads and hardstanding",     r"road|asphalt|hardstanding|parking|kerb|curb", "Asphalt"),
    ("site_paving",  "Paving",                     r"paving|footpath|pavement", "Paving"),
    ("landscape",    "Landscape",                  r"grass|landscap|planting|topograph|toposolid|terrain", "Grass"),
    ("fence",        "Fences and gates",           r"fence|gate|barrier|bollard", "Fence"),
]

DEFAULT_MATERIAL = "Painted steel grey"


def default_rules(folder=None):
    """The data centre material rules in the format of core.rules."""
    lib = library_paths(folder) if folder else library_paths()
    rules = [{"name": title, "category": key,
              "select": {"any": [{"label": pat}, {"meta": {".": pat}}]},
              "material": mat} for key, title, pat, mat in CATEGORIES]
    return {"version": 1, "library": lib, "rules": rules, "default": DEFAULT_MATERIAL}


def classify(items):
    """Count items per data centre category. Returns ({key: [item indices]}, summary list)."""
    import re
    compiled = [(k, t, re.compile(p, re.IGNORECASE)) for k, t, p, _ in CATEGORIES]
    out = {}
    for i, it in enumerate(items):
        text = " | ".join([it.get("label") or ""] + [str(v) for v in (it.get("meta") or {}).values()])
        for k, _, rx in compiled:
            if rx.search(text):
                out.setdefault(k, []).append(i)
                break
        else:
            out.setdefault("other", []).append(i)
    titles = {k: t for k, t, _, _ in CATEGORIES}
    titles["other"] = "Not recognised"
    summary = sorted(({"category": k, "title": titles[k], "count": len(v)} for k, v in out.items()),
                     key=lambda s: -s["count"])
    return out, summary


# What a data centre presentation should show, in order. Each entry names the categories
# it needs; plan_shots() keeps only those the model has.
SHOWCASE = [
    {"name": "01 Approach",        "type": "hero",            "needs": [],                 "why": "Building and site from eye level"},
    {"name": "02 Aerial",          "type": "aerial",          "needs": [],                 "why": "Campus layout, plant yard and roof plant"},
    {"name": "03 Orbit",           "type": "orbit",           "needs": [],                 "why": "Full context in one move"},
    {"name": "04 Plant yard",      "type": "aerial_subset",   "needs": ["generator", "chiller"], "why": "Generators, chillers, fuel and resilience"},
    {"name": "05 Data hall aisle", "type": "aisle_end_still", "needs": ["rack"],           "why": "Rack rows and containment, the classic hall view"},
    {"name": "06 Aisle walk",      "type": "aisle_walk",      "needs": ["rack"],           "why": "Walk down a contained aisle at eye height"},
    {"name": "07 Electrical room", "type": "subset_still",    "needs": ["electrical"],     "why": "UPS, switchgear and battery rooms"},
    {"name": "08 Cooling",         "type": "subset_still",    "needs": ["cooling_unit"],   "why": "CRAH units or fan walls serving the hall"},
]


def plan_shots(categories, item_boxes, site_bounds):
    """Turn the showcase list into concrete shot specs for this model.

    categories: output of classify(); item_boxes: list of bounds per item (same order as items);
    site_bounds: bounds of the whole model. Returns (specs, skipped).
    """
    from . import geom
    specs, skipped = [], []
    for s in SHOWCASE:
        have = [c for c in s["needs"] if categories.get(c)]
        if s["needs"] and not have:
            skipped.append({"name": s["name"], "reason": f"no {', '.join(s['needs'])} found"})
            continue
        base = {"name": s["name"]}
        if s["type"] in ("hero", "aerial", "orbit"):
            specs.append({**base, "type": s["type"], "bounds": site_bounds})
        elif s["type"] == "aerial_subset":
            boxes = [item_boxes[i] for c in have for i in categories[c]]
            specs.append({**base, "type": "aerial", "bounds": geom.union_bounds(boxes), "elevation_deg": 30})
        elif s["type"] in ("aisle_end_still", "aisle_walk"):
            boxes = [item_boxes[i] for i in categories["rack"]]
            specs.append({**base, "type": s["type"], "boxes": boxes})
        elif s["type"] == "subset_still":
            b = geom.union_bounds(item_boxes[i] for c in have for i in categories[c])
            c, size = geom.bounds_center(b), geom.bounds_size(b)
            eye = [b["min"][0] - 0.15 * size[0], b["min"][1] - 0.15 * size[1], b["min"][2] + 160]
            specs.append({**base, "type": "still", "location": eye, "target": [c[0], c[1], b["min"][2] + 120]})
    return specs, skipped
