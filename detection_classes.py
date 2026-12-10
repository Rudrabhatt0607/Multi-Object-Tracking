"""Friendly names for everyday objects in the COCO model."""

ALIASES = {
    "phone": ("cell phone",),
    "mobile": ("cell phone",),
    "smartphone": ("cell phone",),
    "bag": ("backpack", "handbag", "suitcase"),
    "backpack": ("backpack",),
    "purse": ("handbag",),
    "water bottle": ("bottle",),
    "notebook computer": ("laptop",),
}


def resolve_filters(requested: list[str], names: dict[int, str]):
    lookup = {name.lower(): index for index, name in names.items()}
    selected = set()
    unknown = []
    watch = False
    for name in requested:
        name = name.strip().lower()
        if name in ("watch", "wristwatch", "smartwatch"):
            watch = True
            continue
        targets = ALIASES.get(name, (name,))
        if not all(target in lookup for target in targets):
            unknown.append(name)
            continue
        selected.update(lookup[target] for target in targets)
    return (sorted(selected) if requested else None), watch, unknown
