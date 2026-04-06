"""Laden und Navigation in der Themen-Hierarchie (hirarchy.json)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def load_hierarchy(path: str | Path) -> dict[str, Any]:
    p = Path(path)
    with p.open(encoding="utf-8") as f:
        return json.load(f)


def children_of(node: dict[str, Any]) -> list[dict[str, Any]]:
    ch = node.get("children")
    return list(ch) if isinstance(ch, list) else []


def is_leaf(node: dict[str, Any]) -> bool:
    return not children_of(node)


def child_names(node: dict[str, Any]) -> list[str]:
    return [c.get("name", "") for c in children_of(node)]


def find_child_by_name(node: dict[str, Any], name: str) -> dict[str, Any] | None:
    for c in children_of(node):
        if c.get("name") == name:
            return c
    return None
