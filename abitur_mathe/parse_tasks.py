"""
Heuristisches Parsen von ISB-PDF-Text: Hauptaufgaben (1, 2, …) und Teile a–z.
PDF-Extraktion liefert oft zerstückelte Formeln; für die Klassifikation reicht der Rohtext meist.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterator


_TOPIC_LINE = re.compile(r"^\s*(Analysis|Stochastik|Geometrie)\s*$", re.MULTILINE)
_GROUP = re.compile(
    r"Aufgabengruppe\s+(\d+)(?:\s+und\s+Aufgabengruppe\s+(\d+))?",
    re.IGNORECASE,
)
_SUBPART = re.compile(r"(?:^|\n)\s*(\d+)\s+([a-z])\)\s*", re.IGNORECASE)
_MAIN_TWO = re.compile(
    r"(?:^|\n)\s*(\d+)\s+(\d+)\s+"
    r"(Gegeben|Betrachtet|Abbildung|Die\s|Für\s|Es\s|Zeigen|Berechnen|Ermitteln)",
    re.IGNORECASE,
)
_MAIN_ONE = re.compile(
    r"(?:^|\n)\s*(\d+)\s+"
    r"(Gegeben|Betrachtet|Abbildung|Die\s|Für\s|Es\s|Zeigen|Berechnen|Ermitteln)",
    re.IGNORECASE,
)


def _collapse_ws(s: str) -> str:
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n+", " ", s)
    return s.strip()


def _split_topic_blocks(text: str) -> list[tuple[str, str]]:
    matches = list(_TOPIC_LINE.finditer(text))
    if not matches:
        return [("Unbekannt", text)]
    out: list[tuple[str, str]] = []
    for i, m in enumerate(matches):
        start = m.start()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        out.append((m.group(1).strip(), text[start:end]))
    return out


def _split_groups(topic: str, block: str) -> list[tuple[str, str]]:
    matches = list(_GROUP.finditer(block))
    if not matches:
        return [(topic, block)]
    out: list[tuple[str, str]] = []
    for i, m in enumerate(matches):
        g1, g2 = m.group(1), m.group(2)
        label = f"{g1}+{g2}" if g2 else g1
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(block)
        out.append((f"{topic}|G{label}", block[start:end]))
    return out


@dataclass
class TaskPart:
    topic_group: str
    task_main: int
    sub: str
    text: str
    meta: dict = field(default_factory=dict)

    def to_json_dict(self) -> dict:
        d = {
            "topic_group": self.topic_group,
            "task_main": self.task_main,
            "sub": self.sub,
            "text": self.text,
        }
        d.update(self.meta)
        return d


def _next_main_task_number(segment: str, default: int) -> tuple[int, str]:
    m2 = _MAIN_TWO.search(segment)
    if m2:
        return int(m2.group(2)), segment[m2.end() :].lstrip()
    m1 = _MAIN_ONE.search(segment)
    if m1:
        return int(m1.group(1)), segment[m1.end() :].lstrip()
    return default, segment


def _update_main_from_between(work: str, start: int, end: int, main_num: int) -> int:
    between = work[start:end]
    m2 = _MAIN_TWO.search(between)
    if m2:
        return int(m2.group(2))
    m1 = _MAIN_ONE.search(between)
    if m1 and m1.group(1).isdigit():
        return int(m1.group(1))
    return main_num


def iter_task_parts(raw_text: str) -> Iterator[TaskPart]:
    for topic, tblock in _split_topic_blocks(raw_text):
        for topic_group, gtext in _split_groups(topic, tblock):
            cut = re.search(r"(?:^|\n)\s*BE\s*$", gtext, re.MULTILINE)
            work = gtext[cut.end() :] if cut else gtext
            work = re.sub(r"(?:^|\n)\s*BE\s*\n", "\n", work)

            main_num = 1
            matches = list(_SUBPART.finditer(work))
            if not matches:
                tail = _collapse_ws(work)
                if len(tail) > 30:
                    yield TaskPart(topic_group, main_num, "", tail, {})
                continue

            before_first = work[: matches[0].start()].strip()
            if before_first:
                mn, _rest = _next_main_task_number(before_first, main_num)
                main_num = mn
                body = _collapse_ws(_rest or before_first)
                if len(body) > 20:
                    yield TaskPart(topic_group, main_num, "", body, {})

            for i, m in enumerate(matches):
                if i > 0:
                    main_num = _update_main_from_between(
                        work, matches[i - 1].end(), m.start(), main_num
                    )
                letter = m.group(2).lower()
                start_c = m.end()
                end_c = matches[i + 1].start() if i + 1 < len(matches) else len(work)
                chunk = _collapse_ws(work[start_c:end_c])
                if chunk:
                    yield TaskPart(topic_group, main_num, letter, chunk, {})


def parse_exam_text(
    text: str,
    *,
    year: int,
    exam_part: str,
    variant: str,
    source_file: str = "",
) -> list[dict]:
    meta_base = {
        "year": year,
        "exam_part": exam_part,
        "variant": variant,
        "source_file": source_file,
    }
    out: list[dict] = []
    for tp in iter_task_parts(text):
        d = tp.to_json_dict()
        d.update(meta_base)
        out.append(d)
    return out


def format_task_line(rec: dict) -> str:
    """Eine kompakte Zeile für Export / Prompts: Jahr|Teil|Variante|Gruppe|Haupt|Sub|Text."""
    sub = rec.get("sub") or "-"
    return (
        f"{rec.get('year')}|{rec.get('exam_part')}|{rec.get('variant')}|"
        f"{rec.get('topic_group')}|{rec.get('task_main')}|{sub}|{rec.get('text', '')}"
    )
