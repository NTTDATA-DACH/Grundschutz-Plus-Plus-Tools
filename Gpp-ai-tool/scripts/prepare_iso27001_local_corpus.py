#!/usr/bin/env python3
"""prepare_iso27001_local_corpus.py -- v1.0.0

Converts the licensee's own copy of ISO/IEC 27001:2022 (clauses 4-10) and Annex A /
ISO/IEC 27002:2022 into the local prompt corpus of `stage_standard_mapping --target iso27001`.

The output is written to `ISO27001_LOCAL_CORPUS_PATH` (default
`Gpp-ai-tool/.work/inputs/iso27001_2022_corpus.json`) and NOWHERE else: this script refuses
any output path inside the git work tree that is not gitignored. The standards' wording must
never reach the repository.

Accepted inputs (one or several files, merged):
  - JSON:  a list of rows or `{"units": [...]}`; row = {id, section?, title?, statement, guidance?}
  - OSCAL: a catalog (`{"catalog": ...}`); control id/label -> id, statement/guidance parts
  - CSV:   header row with id, statement and optionally section, title, guidance (, or ;)
  - TXT:   plain-text extract; a unit starts at a line `<id> <title>`; needs --section
  - PDF:   like TXT, text extracted with pypdf (dev dependency); needs --section

IDs: Annex-A controls are `A.5.1` ... `A.8.34`. A bare `5.1` is a clause AND an Annex-A
control — such an id is only accepted with a section (`section` column/field or --section
clause|annex-a); otherwise the import fails. All 123 units must be present.

Usage (from Gpp-ai-tool/):
  uv run python scripts/prepare_iso27001_local_corpus.py iso27001.json iso27002.csv
  uv run python scripts/prepare_iso27001_local_corpus.py --section clause iso27001_kap4-10.txt \
      --then --section annex-a iso27002_kap5-8.txt
"""

from __future__ import annotations

import csv
import io
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

TOOL_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOL_ROOT / "src"))

from utils.iso27001_2022_units import ISO27001_2022_UNITS, SECTIONS, UNITS_BY_ID, normalize_iso_id  # noqa: E402

Row = Dict[str, str]


def _row(raw_id: str, section: Optional[str], title: str, statement: str, guidance: str) -> Row:
    uid = normalize_iso_id(raw_id, section or None)
    return {"id": uid, "section": UNITS_BY_ID[uid]["section"], "title": (title or "").strip(),
            "statement": (statement or "").strip(), "guidance": (guidance or "").strip()}


def rows_from_json(doc: Any, default_section: Optional[str]) -> List[Row]:
    if isinstance(doc, dict) and "catalog" in doc:
        return rows_from_oscal(doc, default_section)
    items = doc.get("units") if isinstance(doc, dict) else doc
    if not isinstance(items, list):
        raise ValueError("JSON: erwartet eine Liste oder {'units': [...]} oder einen OSCAL-Katalog")
    return [
        _row(i.get("id", ""), i.get("section") or default_section, i.get("title", ""),
             i.get("statement", ""), i.get("guidance", ""))
        for i in items
    ]


def rows_from_oscal(doc: Dict[str, Any], default_section: Optional[str]) -> List[Row]:
    rows: List[Row] = []

    def parts(control: Dict[str, Any], name: str) -> str:
        out: List[str] = []

        def walk(part: Dict[str, Any]) -> None:
            if part.get("prose"):
                out.append(part["prose"].strip())
            for sub in part.get("parts") or []:
                walk(sub)

        for part in control.get("parts") or []:
            if part.get("name") == name:
                walk(part)
        return "\n".join(out)

    def visit(node: Dict[str, Any]) -> None:
        for control in node.get("controls") or []:
            label = next((p.get("value") for p in control.get("props") or [] if p.get("name") == "label"), None)
            statement = parts(control, "statement")
            if statement:
                section = next(
                    (p.get("value") for p in control.get("props") or [] if p.get("name") == "section"),
                    default_section,
                )
                rows.append(_row(label or control.get("id", ""), section, control.get("title", ""),
                                 statement, parts(control, "guidance")))
            visit(control)
        for group in node.get("groups") or []:
            visit(group)

    visit(doc["catalog"])
    return rows


def rows_from_csv(text: str, default_section: Optional[str]) -> List[Row]:
    dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    fields = {(f or "").strip().lower(): f for f in reader.fieldnames or []}
    if "id" not in fields or "statement" not in fields:
        raise ValueError("CSV: Spalten 'id' und 'statement' sind Pflicht")

    def get(record: Dict[str, str], key: str) -> str:
        return (record.get(fields[key]) or "") if key in fields else ""

    return [
        _row(get(r, "id"), get(r, "section") or default_section, get(r, "title"),
             get(r, "statement"), get(r, "guidance"))
        for r in reader if get(r, "id").strip()
    ]


_HEADING = re.compile(r"^(?:A\s*\.?\s*)?(\d{1,2}(?:\.\d{1,2}){1,2})\s+(\S.*)$")


def rows_from_text(text: str, section: Optional[str]) -> List[Row]:
    """Splits a plain-text extract at lines `<number> <title>` whose number is a unit of `section`."""
    if section not in SECTIONS:
        raise ValueError("Text/PDF-Extrakt: --section clause|annex-a ist Pflicht (IDs wie 5.1 sind sonst mehrdeutig)")
    wanted = {u["id"] for u in ISO27001_2022_UNITS if u["section"] == section}
    rows: List[Row] = []
    current: Optional[Dict[str, Any]] = None
    seen: set[str] = set()
    for line in text.splitlines():
        match = _HEADING.match(line.strip())
        uid = None
        if match:
            try:
                uid = normalize_iso_id(match.group(1), section)
            except ValueError:
                uid = None
        if uid and uid in wanted and uid not in seen:
            seen.add(uid)
            current = {"id": uid, "title": match.group(2).strip(), "lines": []}
            rows.append(current)  # type: ignore[arg-type]
        elif current is not None and line.strip():
            current["lines"].append(line.strip())
    return [_row(r["id"], section, r["title"], "\n".join(r["lines"]), "") for r in rows]  # type: ignore[index]


def read_source(path: Path, section: Optional[str]) -> List[Row]:
    suffix = path.suffix.lower()
    if suffix == ".json":
        return rows_from_json(json.loads(path.read_text(encoding="utf-8-sig")), section)
    if suffix == ".csv":
        return rows_from_csv(path.read_text(encoding="utf-8-sig"), section)
    if suffix == ".pdf":
        import pypdf

        text = "\n".join(page.extract_text() or "" for page in pypdf.PdfReader(str(path)).pages)
        return rows_from_text(text, section)
    return rows_from_text(path.read_text(encoding="utf-8-sig"), section)


def merge_and_validate(rows: Iterable[Row]) -> List[Row]:
    by_id: Dict[str, Row] = {}
    for row in rows:
        if row["id"] in by_id:
            raise ValueError(f"Einheit '{row['id']}' kommt mehrfach vor")
        if not row["statement"]:
            raise ValueError(f"Einheit '{row['id']}' ohne Anforderungstext")
        by_id[row["id"]] = row
    missing = [u["id"] for u in ISO27001_2022_UNITS if u["id"] not in by_id]
    if missing:
        raise ValueError(
            f"Unvollständig: {len(missing)} von {len(ISO27001_2022_UNITS)} Einheiten fehlen: "
            + ", ".join(missing[:20]) + (" ..." if len(missing) > 20 else "")
        )
    return [by_id[u["id"]] for u in ISO27001_2022_UNITS]


def assert_local_only(path: Path) -> None:
    """Refuses an output path that git would track (inside the work tree and not ignored)."""
    path = path.resolve()
    repo = TOOL_ROOT.parent
    if repo not in path.parents:
        return
    result = subprocess.run(["git", "-C", str(repo), "check-ignore", "-q", str(path)], capture_output=True)
    if result.returncode != 0:
        raise ValueError(
            f"{path} liegt im Repository und ist nicht gitignored — ISO-Wortlaut darf nicht ins Repo. "
            "Standardziel ist Gpp-ai-tool/.work/inputs/."
        )


def parse_args(tokens: List[str]) -> tuple[List[tuple[Path, Optional[str]]], Optional[Path]]:
    """`--section` applies to the files that follow it, so the tokens are read in order."""
    section: Optional[str] = None
    output: Optional[Path] = None
    files: List[tuple[Path, Optional[str]]] = []
    i = 0
    while i < len(tokens):
        token = tokens[i]
        if token in ("-h", "--help"):
            print(__doc__)
            raise SystemExit(0)
        if token == "--then":
            i += 1
        elif token in ("--section", "--output"):
            if i + 1 >= len(tokens):
                raise SystemExit(f"{token} braucht einen Wert")
            if token == "--output":
                output = Path(tokens[i + 1])
            elif tokens[i + 1] in SECTIONS:
                section = tokens[i + 1]
            else:
                raise SystemExit("--section: clause oder annex-a")
            i += 2
        elif token.startswith("--"):
            raise SystemExit(f"unbekannte Option {token}")
        else:
            files.append((Path(token), section))
            i += 1
    if not files:
        raise SystemExit("mindestens eine Eingabedatei angeben (siehe --help)")
    return files, output


def main(argv: Optional[List[str]] = None) -> int:
    files, output = parse_args(list(sys.argv[1:] if argv is None else argv))
    if output is None:
        from config import app_config

        output = Path(app_config.iso27001_local_corpus_path)
    try:
        assert_local_only(output)
        rows: List[Row] = []
        for path, file_section in files:
            rows.extend(read_source(path, file_section))
        units = merge_and_validate(rows)
    except ValueError as e:
        print(f"FEHLER: {e}", file=sys.stderr)
        return 1
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(
        {"standard": "ISO/IEC 27001:2022 + ISO/IEC 27002:2022", "units": units},
        ensure_ascii=False, indent=2,
    ) + "\n", encoding="utf-8")
    print(f"geschrieben: {output} ({len(units)} Einheiten). Die Datei bleibt lokal (gitignored).", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
