"""
ISB Bayern: Abitur Mathematik – PDF-Links finden, herunterladen, Text extrahieren.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup
from pypdf import PdfReader

DEFAULT_ISB_PAGE = (
    "https://www.isb.bayern.de/gymnasium/leistungserhebungen/"
    "abiturpruefung-gymnasium/mathematik/"
)
USER_AGENT = (
    "abitur-mathe-scraper/0.1 (+https://www.isb.bayern.de; "
    "educational local dataset)"
)


@dataclass
class PdfLink:
    url: str
    label: str
    year: int | None
    exam_part: str | None
    variant: str

    def suggested_filename(self) -> str:
        y = self.year or 0
        part = (self.exam_part or "x").lower()
        return f"{y}_{self.variant}_{part}.pdf"


def _session() -> requests.Session:
    s = requests.Session()
    s.headers.update({"User-Agent": USER_AGENT})
    return s


def discover_pdf_links(
    page_url: str = DEFAULT_ISB_PAGE,
    *,
    session: requests.Session | None = None,
) -> list[PdfLink]:
    sess = session or _session()
    r = sess.get(page_url, timeout=60)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")
    base = f"{urlparse(page_url).scheme}://{urlparse(page_url).netloc}"
    out: list[PdfLink] = []
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if not href.lower().endswith(".pdf"):
            continue
        if "/Mathematik/" not in href and "/mathematik/" not in href.lower():
            continue
        full = urljoin(base, href)
        label = (a.get_text() or "").strip()
        low = full.lower()
        variant = "cas" if "cas" in Path(urlparse(full).path).name.lower() else "classic"
        year_m = re.search(r"/(\d{4})/", full)
        year = int(year_m.group(1)) if year_m else None
        part = None
        if "pruefungsteil_a" in low or "pruefungsteil-a" in low:
            part = "A"
        elif "pruefungsteil_b" in low or "pruefungsteil-b" in low:
            part = "B"
        elif re.search(r"/abiturpruefung_mathematik_\d{4}\.pdf$", low):
            part = "AB"
        out.append(PdfLink(url=full, label=label, year=year, exam_part=part, variant=variant))
    seen = set()
    dedup: list[PdfLink] = []
    for p in out:
        if p.url in seen:
            continue
        seen.add(p.url)
        dedup.append(p)
    return dedup


def download_pdf(link: PdfLink, dest: Path, *, session: requests.Session | None = None) -> Path:
    sess = session or _session()
    dest.parent.mkdir(parents=True, exist_ok=True)
    r = sess.get(link.url, timeout=120)
    r.raise_for_status()
    dest.write_bytes(r.content)
    return dest


def extract_pdf_text(path: Path) -> str:
    reader = PdfReader(str(path))
    parts: list[str] = []
    for page in reader.pages:
        parts.append(page.extract_text() or "")
    return "\n".join(parts)


def parse_filename_meta(stem: str) -> tuple[int, str, str] | None:
    """
    Erwartet Stammnamen wie ``2025_classic_A`` oder ``2025_cas_B`` (von suggested_filename).
    """
    m = re.match(r"^(\d{4})_(classic|cas)_([AB]|ab|x)$", stem, re.I)
    if not m:
        return None
    y, var, part = m.group(1), m.group(2).lower(), m.group(3).upper()
    if part == "AB":
        exam = "AB"
    elif part == "X":
        exam = "?"
    else:
        exam = part
    return int(y), exam, var
