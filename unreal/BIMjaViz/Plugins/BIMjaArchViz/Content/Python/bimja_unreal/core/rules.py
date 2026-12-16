"""Material rules: which library material goes on which actors.

Rules file (JSON):
{
  "version": 1,
  "library": {"Painted steel": "/Game/BIMja/Materials/MI_PaintedSteel", ...},
  "rules": [
    {"name": "Racks", "select": {"label": "rack"}, "material": "Rack powder coat"},
    {"name": "Glass", "select": {"material": "glass|glazing"}, "material": "Clear glass"}
  ],
  "default": "Painted steel"            optional, for actors no rule matched
}

Rules are checked in order and the first rule that matches an actor wins, so put specific
rules before general ones. Materials are set on the actor's mesh component (an override),
never on the imported mesh asset, so a Datasmith reimport does not lose the source data.
Run the rules again after a reimport.
"""
from .select import compile_select, SelectError


class RulesError(ValueError):
    pass


def validate_rules(doc):
    if not isinstance(doc, dict):
        raise RulesError("rules document must be an object")
    library = doc.get("library") or {}
    rules = doc.get("rules")
    if not isinstance(rules, list) or not rules:
        raise RulesError("rules must be a non-empty list")
    compiled = []
    for n, r in enumerate(rules):
        name = r.get("name") or f"rule {n + 1}"
        mat = r.get("material")
        if not mat:
            raise RulesError(f"{name}: material is required")
        if not mat.startswith("/") and mat not in library:
            raise RulesError(f"{name}: material {mat!r} is not in the library and is not an asset path")
        try:
            pred = compile_select(r.get("select"))
        except SelectError as e:
            raise RulesError(f"{name}: {e}") from None
        compiled.append((name, pred, resolve_material(mat, library)))
    default = doc.get("default")
    if default and not default.startswith("/") and default not in library:
        raise RulesError(f"default material {default!r} is not in the library")
    return compiled, (resolve_material(default, library) if default else None)


def resolve_material(name, library):
    return name if name.startswith("/") else library[name]


def plan_assignments(items, doc):
    """Return (assignments, report). assignments: [(item_index, material_path)]."""
    compiled, default = validate_rules(doc)
    out, counts, unmatched = [], {name: 0 for name, _, _ in compiled}, []
    for i, it in enumerate(items):
        for name, pred, mat in compiled:
            if pred(it):
                out.append((i, mat))
                counts[name] += 1
                break
        else:
            if default:
                out.append((i, default))
                counts["(default)"] = counts.get("(default)", 0) + 1
            else:
                unmatched.append(it.get("label", f"#{i}"))
    report = {"items": len(items), "assigned": len(out), "per_rule": counts,
              "unmatched": len(unmatched), "unmatched_sample": unmatched[:20]}
    return out, report
