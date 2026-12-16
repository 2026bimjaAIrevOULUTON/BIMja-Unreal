"""Choosing actors with a `select` object.

An item is a plain dict describing one mesh actor:
    {"label": str, "mesh": str, "materials": [str], "path": str, "meta": {str: str}}

A select object (all given fields must match; regexes are case-insensitive searches):
    {"all": true}
    {"label": "^Rack"}                     actor label in the Outliner
    {"mesh": "rack"}                       static mesh asset name
    {"material": "steel|metal"}            any current material (slot or asset name)
    {"path": "Mechanical/"}                outliner folder and parent labels, joined with "/"
    {"meta": {"Item_Type|Element_Category": "Cable Tray"}}
                                           metadata: key regex -> value regex; every pair must match
    {"any": [select, ...]}                 at least one sub-select matches
    {"not": select}                        the sub-select does not match

Datasmith stores Navisworks properties as "<Tab>_<Property>" (for example "Item_Name").
Run the `metadata_keys` tool on a real import to see which keys a model has.
"""
import re

_FIELDS = ("label", "mesh", "path")
_KNOWN = set(_FIELDS) | {"all", "material", "meta", "any", "not"}


class SelectError(ValueError):
    pass


def _rx(pattern):
    try:
        return re.compile(pattern, re.IGNORECASE)
    except re.error as e:
        raise SelectError(f"bad regex {pattern!r}: {e}") from None


def compile_select(sel):
    """Validate a select object and return a predicate item -> bool."""
    if sel is None:
        raise SelectError("select is required")
    if not isinstance(sel, dict) or not sel:
        raise SelectError("select must be a non-empty object")
    unknown = set(sel) - _KNOWN
    if unknown:
        raise SelectError(f"unknown select fields: {sorted(unknown)}")
    tests = []
    if sel.get("all"):
        tests.append(lambda it: True)
    for f in _FIELDS:
        if f in sel:
            rx = _rx(sel[f])
            tests.append(lambda it, rx=rx, f=f: bool(rx.search(it.get(f) or "")))
    if "material" in sel:
        rx = _rx(sel["material"])
        tests.append(lambda it, rx=rx: any(rx.search(m or "") for m in it.get("materials") or []))
    if "meta" in sel:
        if not isinstance(sel["meta"], dict) or not sel["meta"]:
            raise SelectError("meta must be an object of key regex -> value regex")
        pairs = [(_rx(k), _rx(v)) for k, v in sel["meta"].items()]

        def meta_test(it, pairs=pairs):
            meta = it.get("meta") or {}
            return all(any(kr.search(k) and vr.search(str(v)) for k, v in meta.items()) for kr, vr in pairs)

        tests.append(meta_test)
    if "any" in sel:
        subs = [compile_select(s) for s in sel["any"]]
        tests.append(lambda it, subs=subs: any(s(it) for s in subs))
    if "not" in sel:
        sub = compile_select(sel["not"])
        tests.append(lambda it, sub=sub: not sub(it))
    if not tests:
        raise SelectError("select has no tests")
    return lambda it: all(t(it) for t in tests)


def filter_items(items, sel):
    pred = compile_select(sel)
    return [i for i, it in enumerate(items) if pred(it)]
