"""
Kommandozeile: scrape | build | classify
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from dotenv import load_dotenv

from abitur_mathe.classify import _client, classify_record
from abitur_mathe.hcm import run_backtest
from abitur_mathe.parse_tasks import parse_exam_text
from abitur_mathe.scraper import (
    DEFAULT_ISB_PAGE,
    discover_pdf_links,
    download_pdf,
    extract_pdf_text,
    parse_filename_meta,
    _session,
)


def _project_root() -> Path:
    return Path(__file__).resolve().parent.parent


def cmd_scrape(args: argparse.Namespace) -> int:
    root = _project_root()
    out_dir = Path(args.out_dir) if args.out_dir else root / "data" / "pdfs"
    links = discover_pdf_links(args.url)
    years = None
    if args.years:
        years = {int(y.strip()) for y in args.years.split(",") if y.strip()}
    manifest: list[dict] = []
    sess = _session()
    for link in links:
        if years is not None and link.year not in years:
            continue
        if args.only_part:
            ep = link.exam_part or ""
            if ep and ep != args.only_part:
                continue
        if args.no_cas and link.variant == "cas":
            continue
        fn = link.suggested_filename()
        dest = out_dir / fn
        if args.skip_existing and dest.exists():
            manifest.append({"url": link.url, "filename": fn, "skipped": True})
            continue
        print(f"Lade {link.url} -> {dest.name}")
        download_pdf(link, dest, session=sess)
        manifest.append({"url": link.url, "filename": fn, "skipped": False})
    man_path = out_dir / "manifest.json"
    man_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Manifest: {man_path} ({len(manifest)} Einträge)")
    return 0


def cmd_build(args: argparse.Namespace) -> int:
    root = _project_root()
    pdf_dir = Path(args.pdf_dir) if args.pdf_dir else root / "data" / "pdfs"
    out_path = Path(args.out) if args.out else root / "data" / "tasks.jsonl"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    pdfs = sorted(pdf_dir.glob("*.pdf"))
    if not pdfs:
        print(f"Keine PDFs in {pdf_dir}", file=sys.stderr)
        return 1

    all_rows: list[dict] = []
    for pdf in pdfs:
        meta = parse_filename_meta(pdf.stem)
        if meta:
            year, exam_part, variant = meta
        else:
            year, exam_part, variant = 0, "?", "classic"
            print(f"Hinweis: {pdf.name} – Dateiname nicht wie YYYY_classic_A.pdf, Meta unbekannt", file=sys.stderr)
        text = extract_pdf_text(pdf)
        rows = parse_exam_text(
            text,
            year=year,
            exam_part=exam_part,
            variant=variant,
            source_file=str(pdf.name),
        )
        all_rows.extend(rows)
        print(f"{pdf.name}: {len(rows)} Teile")

    with out_path.open("w", encoding="utf-8") as f:
        for row in all_rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"Geschrieben: {out_path} ({len(all_rows)} Zeilen)")
    return 0


def cmd_classify(args: argparse.Namespace) -> int:
    load_dotenv(_project_root() / ".env")
    root = _project_root()
    tasks_path = Path(args.input) if args.input else root / "data" / "tasks.jsonl"
    hier_path = Path(args.hierarchy) if args.hierarchy else root / "hirarchy.json"
    out_path = Path(args.out) if args.out else root / "data" / "tasks_classified.jsonl"

    if not tasks_path.exists():
        print(f"Fehlt: {tasks_path}", file=sys.stderr)
        return 1
    if not args.dry_run and not hier_path.exists():
        print(f"Fehlt: {hier_path}", file=sys.stderr)
        return 1

    hierarchy = None
    if not args.dry_run:
        hierarchy = json.loads(hier_path.read_text(encoding="utf-8"))
    records = [
        json.loads(line)
        for line in tasks_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if args.limit:
        records = records[: args.limit]

    client = None
    if not args.dry_run:
        client = _client()

    out_path.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with out_path.open("w", encoding="utf-8") as f:
        for rec in records:
            if args.dry_run:
                out = dict(rec)
                out["hierarchy_path"] = []
                out["hierarchy_steps"] = []
                out["dry_run"] = True
            else:
                assert hierarchy is not None
                out = classify_record(rec, hierarchy, client=client)
            f.write(json.dumps(out, ensure_ascii=False) + "\n")
            n += 1
            if n % 10 == 0:
                print(f"… {n}/{len(records)}")
    print(f"Klassifikation fertig: {out_path} ({n} Zeilen)")
    return 0


def cmd_hcm(_args: argparse.Namespace) -> int:
    run_backtest()
    return 0


def main() -> int:
    load_dotenv(_project_root() / ".env")
    p = argparse.ArgumentParser(description="Bayern Abitur Mathe: ISB-Scraper, Parse, KI-Hierarchie")
    sub = p.add_subparsers(dest="cmd", required=True)

    ps = sub.add_parser("scrape", help="ISB-PDF-Links laden und Dateien speichern")
    ps.add_argument("--url", default=DEFAULT_ISB_PAGE)
    ps.add_argument("--out-dir", default="", help="Zielordner (Standard: data/pdfs)")
    ps.add_argument("--years", default="", help="Komma-getrennt, z. B. 2024,2025")
    ps.add_argument(
        "--only-part",
        choices=["A", "B", "AB"],
        default=None,
        help="nur Prüfungsteil",
    )
    ps.add_argument("--no-cas", action="store_true", help="CAS-Variante überspringen")
    ps.add_argument("--skip-existing", action="store_true")
    ps.set_defaults(func=cmd_scrape)

    pb = sub.add_parser("build", help="PDFs -> tasks.jsonl (eine Zeile pro Aufgabenteil)")
    pb.add_argument("--pdf-dir", default="")
    pb.add_argument("--out", default="")
    pb.set_defaults(func=cmd_build)

    pc = sub.add_parser("classify", help="OpenAI: stufenweise Zuordnung zu hirarchy.json")
    pc.add_argument("--input", default="")
    pc.add_argument("--hierarchy", default="")
    pc.add_argument("--out", default="")
    pc.add_argument("--limit", type=int, default=0, help="nur erste N Aufgaben (Test)")
    pc.add_argument("--dry-run", action="store_true", help="ohne API, leere Pfade schreiben")
    pc.set_defaults(func=cmd_classify)

    ph = sub.add_parser("hcm", help="HCM-Backtest mit realistischen Mock-Daten (ANA/GEO/STO)")
    ph.set_defaults(func=cmd_hcm)

    args = p.parse_args()
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
