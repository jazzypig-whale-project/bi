"""YAML <-> API payload conversion: key slugs and ref-sugar resolution."""
from __future__ import annotations

import re

KEY_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")

# Keys are Russian letters, escaped to keep the source free of Cyrillic.
RU_LAT = {
    "\u0430": "a", "\u0431": "b", "\u0432": "v", "\u0433": "g", "\u0434": "d", "\u0435": "e", "\u0451": "e", "\u0436": "zh",
    "\u0437": "z", "\u0438": "i", "\u0439": "y", "\u043a": "k", "\u043b": "l", "\u043c": "m", "\u043d": "n", "\u043e": "o",
    "\u043f": "p", "\u0440": "r", "\u0441": "s", "\u0442": "t", "\u0443": "u", "\u0444": "f", "\u0445": "kh", "\u0446": "ts",
    "\u0447": "ch", "\u0448": "sh", "\u0449": "shch", "\u044a": "", "\u044b": "y", "\u044c": "", "\u044d": "e",
    "\u044e": "yu", "\u044f": "ya",
}

DOC_ONLY_KEYS = ("kind", "key", "collection")


def slugify(name: str) -> str:
    chars = []
    for ch in str(name).lower():
        if ch in RU_LAT:
            chars.append(RU_LAT[ch])
            continue
        if ch.isascii() and ch.isalnum():
            chars.append(ch)
            continue
        chars.append("-")
    slug = re.sub("-+", "-", "".join(chars)).strip("-")
    return slug or "item"


def unique_slug(name: str, taken) -> str:
    base = slugify(name)
    if base not in taken:
        return base
    n = 2
    while f"{base}-{n}" in taken:
        n += 1
    return f"{base}-{n}"


class Resolver:
    """Resolve logical keys to instance ids via the state file.

    Unknown refs (entities not created yet) resolve to '<new:kind:key>' placeholders;
    they only ever appear in diff/dry-run output, never in a real HTTP body.
    """

    def __init__(self, state):
        self.state = state

    def collection_id(self, key):
        if key in (None, "root"):
            return None
        return self.state.collection_id(key) or f"<new:collection:{key}>"

    def card_id(self, key):
        return self.state.card_id(key) or f"<new:card:{key}>"

    def tab_id(self, dashboard_key, tab_key):
        tabs = self.state.dashboard_entry(dashboard_key)["tabs"]
        return tabs.get(tab_key) or f"<new:tab:{tab_key}>"


def desired_collection(doc: dict, resolver: Resolver) -> dict:
    return {
        "name": doc.get("name"),
        "description": doc.get("description"),
        "parent_id": resolver.collection_id(doc.get("parent")),
        "archived": bool(doc.get("archived", False)),
    }


def desired_card(doc: dict, resolver: Resolver) -> dict:
    payload = {k: v for k, v in doc.items() if k not in DOC_ONLY_KEYS}
    payload["collection_id"] = resolver.collection_id(doc.get("collection"))
    payload.setdefault("type", "question")
    payload.setdefault("archived", False)
    return payload


def desired_dashboard_scalars(doc: dict, resolver: Resolver) -> dict:
    skip = DOC_ONLY_KEYS + ("tabs", "dashcards")
    payload = {k: v for k, v in doc.items() if k not in skip}
    payload["collection_id"] = resolver.collection_id(doc.get("collection"))
    payload.setdefault("archived", False)
    return payload


def desired_tabs(doc: dict, resolver: Resolver) -> list:
    """[(tab_key, {'id': real-or-placeholder, 'name': ...}), ...] in YAML order."""
    return [
        (tab["key"], {"id": resolver.tab_id(doc["key"], tab["key"]), "name": tab.get("name")})
        for tab in doc.get("tabs") or []
    ]


def resolved_parameter_mappings(dc: dict, card_id, card_id_of=None) -> list:
    """dc's `parameter_mappings`, each entry's `card_id` filled in from the dashcard's
    already-resolved `card_id` when the entry omits it (or carries it as None); an entry
    with an explicit `card_id` is left exactly as written. An entry with `card: <key>`
    (a mapping that targets one of the dashcard's `series` cards) gets `card_id_of(key)`
    in its place.

    Metabase's dashcard-query endpoint silently falls back to a card's default template-tag
    value when a mapping omits `card_id`, so `mbc` must inject it on every write. YAML source
    stays id-free (matching the rest of this repo's server-ids-live-in-.state/ convention);
    `card_id` may be a real id, a '<new:card:...>' placeholder (dry-run), or None (the
    dashcard has no `card`), in which case entries are returned unchanged.
    """
    mappings = dc.get("parameter_mappings") or []
    if card_id is None:
        return mappings
    return [_resolved_mapping(mapping, card_id, card_id_of) for mapping in mappings]


def _resolved_mapping(mapping: dict, card_id, card_id_of) -> dict:
    if "card" in mapping:
        rest = {k: v for k, v in mapping.items() if k != "card"}
        return {**rest, "card_id": card_id_of(mapping["card"])}
    if mapping.get("card_id") is not None:
        return mapping
    return {**mapping, "card_id": card_id}


def desired_dashcards(doc: dict, resolver: Resolver) -> list:
    """[(dashcard_key, write-shape dict without 'id'), ...] in YAML order."""
    out = []
    for dc in doc.get("dashcards") or []:
        card_id = resolver.card_id(dc["card"]) if "card" in dc else None
        tab_id = resolver.tab_id(doc["key"], dc["tab"]) if "tab" in dc else None
        out.append((dc["key"], {
            "card_id": card_id,
            "dashboard_tab_id": tab_id,
            "row": dc.get("row"),
            "col": dc.get("col"),
            "size_x": dc.get("size_x"),
            "size_y": dc.get("size_y"),
            "visualization_settings": dc.get("visualization_settings") or {},
            "parameter_mappings": resolved_parameter_mappings(dc, card_id, resolver.card_id),
            "series": [{"id": resolver.card_id(k)} for k in dc.get("series") or []],
            "inline_parameters": dc.get("inline_parameters") or [],
        }))
    return out
