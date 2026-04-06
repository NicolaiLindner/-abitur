"""
Stufenweise Zuordnung einer Aufgabe zu Blättern der Hierarchie (OpenAI API).
"""

from __future__ import annotations

import json
import os
from typing import Any

from openai import OpenAI

from abitur_mathe.hierarchy import children_of, is_leaf


def _client() -> OpenAI:
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        raise RuntimeError("OPENAI_API_KEY fehlt (z. B. in .env via python-dotenv).")
    return OpenAI(api_key=key)


def _model_name() -> str:
    return os.environ.get("OPENAI_MODEL", "gpt-4o-mini")


SYSTEM_PROMPT = """Du ordnest bayerische Abituraufgaben Mathematik Themen aus einer festen Hierarchie zu.
Wähle genau eine der vorgegebenen Optionen (per Index). Nur JSON ausgeben, kein Fließtext."""


def choose_child(
    client: OpenAI,
    task_text: str,
    path_so_far: list[str],
    options: list[str],
    *,
    model: str | None = None,
) -> int | None:
    m = model or _model_name()
    if not options:
        return None
    hi = max(len(options) - 1, 0)
    numbered = "\n".join(f"{i}. {name}" for i, name in enumerate(options))
    path_s = " > ".join(path_so_far) if path_so_far else "(Anfang)"
    user = f"""Bereits gewählter Themenpfad: {path_s}

Aufgabe (Text aus PDF-Extrakt, ggf. unvollständig):
---
{task_text[:12000]}
---

Mögliche nächste Themen (wähle genau eines):
{numbered}

Antwort als JSON: {{"choice_index": <integer 0..{hi}>}}
Wenn keine Option sinnvoll passt: {{"choice_index": null}}"""

    resp = client.chat.completions.create(
        model=m,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user},
        ],
        response_format={"type": "json_object"},
        temperature=0.2,
    )
    raw = (resp.choices[0].message.content or "").strip()
    data = json.loads(raw)
    idx = data.get("choice_index")
    if idx is None:
        return None
    if not isinstance(idx, int) or idx < 0 or idx >= len(options):
        return None
    return idx


def classify_hierarchical(
    task_text: str,
    root: dict[str, Any],
    *,
    client: OpenAI | None = None,
    model: str | None = None,
) -> tuple[list[str], list[dict[str, Any]]]:
    """
    Läuft von der Wurzel der Hierarchie bis zu einem Blatt (oder bricht bei null ab).

    Returns:
        (themenpfad, protokoll_pro_stufe)
    """
    cli = client or _client()
    chain: list[str] = []
    node = root
    steps: list[dict[str, Any]] = []

    while not is_leaf(node):
        kids = children_of(node)
        opts = [k.get("name", "") for k in kids]
        if not opts:
            break
        idx = choose_child(cli, task_text, chain, opts, model=model)
        step: dict[str, Any] = {
            "parent": node.get("name"),
            "options": opts,
            "choice_index": idx,
        }
        if idx is None:
            step["chosen"] = None
            steps.append(step)
            return chain, steps
        chosen = kids[idx]
        name = chosen.get("name", "")
        step["chosen"] = name
        steps.append(step)
        chain.append(name)
        node = chosen

    return chain, steps


def classify_record(
    rec: dict[str, Any],
    hierarchy: dict[str, Any],
    *,
    client: OpenAI | None = None,
    model: str | None = None,
) -> dict[str, Any]:
    text = rec.get("text", "")
    path, steps = classify_hierarchical(text, hierarchy, client=client, model=model)
    out = dict(rec)
    out["hierarchy_path"] = path
    out["hierarchy_steps"] = steps
    return out
