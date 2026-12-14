"""Shared deterministic helpers for the editable relationship schematic Skill.

Every function here is side-effect free except load_json/save_json, which
operate only on explicitly passed paths. Nothing depends on the process
working directory, so the package can be installed anywhere under
/skills/weekly-skill and still resolve its own resources by relative path.
"""
from __future__ import annotations

import json
import re
from pathlib import Path


def load_json(path):
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"missing file: {p}")
    # utf-8-sig transparently strips a leading BOM, which Windows tools often add.
    with open(p, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def save_json(obj, path, indent=2):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, ensure_ascii=False, indent=indent)
        f.write("\n")
    return str(p)


def slugify(s):
    s = re.sub(r"[^0-9A-Za-z_.-]+", "-", str(s)).strip(".-")
    return s or "item"


def is_hex_color(s):
    return isinstance(s, str) and bool(re.fullmatch(r"#[0-9a-fA-F]{6}", s))


def mm_to_in(mm):
    return float(mm) / 25.4


def first(items, default=None):
    for it in items:
        return it
    return default


def ensure_list(value):
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]
