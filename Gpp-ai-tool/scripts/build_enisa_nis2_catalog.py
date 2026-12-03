#!/usr/bin/env python3
"""build_enisa_nis2_catalog.py -- v1.0.0

Deterministic builder of `kataloge/enisa-nis2-2024-2690-oscal-catalog.json` (OSCAL 1.2.2).

Sources (all SHA-256-pinned, cached under `.work/downloads/`, fail closed on any mismatch):

1. Commission Implementing Regulation (EU) 2024/2690 of 17 October 2024, official German
   version, as XHTML from the Publications Office (Cellar manifestation of CELEX 32024R2690,
   ELI http://data.europa.eu/eli/reg_impl/2024/2690/oj). The Annex gives the normative
   statements: 13 chapters, their sections (1.1 ... 13.3) and the numbered points
   (1.1.1 ...). eur-lex.europa.eu itself answers scripted clients with an empty 202, hence
   the Cellar URL — same document, same Official Journal.
2. ENISA Technical Implementation Guidance v1.0 (June 2025), PDF: per point "GUIDANCE" and
   "EXAMPLES OF EVIDENCE", per section optional "TIPS". English, quoted with attribution.
3. ENISA mapping table v1.2 (Excel companion of the guidance): per section the references to
   ISO/IEC 27001:2022 and NIST CSF 2.0. The PDF itself carries no mapping tables.

Catalog shape: group `kap-<n>` per chapter -> control `nis2-<n.m>` per section -> control
`nis2-<n.m.k>` per numbered point. A point (or a section without numbered points, or a point
that sits directly under its chapter as in chapters 7 and 9) carries the parts `statement`
(German, official), `guidance` and `assessment-objective` (ENISA). These statement-carrying
controls are the mapping units of `stage_standard_mapping`.

No model is involved. UUIDs are uuid5 under one namespace, `last-modified` is a constant of
this script, so a re-run over the same sources is byte-identical.

Usage (from Gpp-ai-tool/):
  uv run python scripts/build_enisa_nis2_catalog.py            # build + write
  uv run python scripts/build_enisa_nis2_catalog.py --check    # rebuild, compare with the file
  uv run python scripts/build_enisa_nis2_catalog.py --update-pin   # also write the new SHA-256
                                                                   # into src/utils/target_catalogs.py
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import sys
import urllib.request
import uuid
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

TOOL_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = TOOL_ROOT.parent
OUTPUT_PATH = REPO_ROOT / "kataloge" / "enisa-nis2-2024-2690-oscal-catalog.json"
PIN_FILE = TOOL_ROOT / "src" / "utils" / "target_catalogs.py"
DOWNLOAD_DIR = TOOL_ROOT / ".work" / "downloads"

OSCAL_VERSION = "1.2.2"
CATALOG_VERSION = "2024/2690 + ENISA TIG 1.0 + Mapping 1.2"
# Constant on purpose: the date of the youngest source (mapping table v1.2, 21.08.2025).
LAST_MODIFIED = "2025-08-21T00:00:00Z"
UUID_NAMESPACE = uuid.uuid5(uuid.NAMESPACE_DNS, "grundschutz-plus-plus.catalog.enisa-nis2-2024-2690")
PROPS_NS = (
    "https://github.com/NTT-Data-Deutschland-SE/Grundschutz-Plus-Plus-Tools/tree/main/"
    "Dokumentation/namespaces/gpp_enhancement_props.md"
)
ID_PREFIX = "nis2-"
ELI = "http://data.europa.eu/eli/reg_impl/2024/2690/oj"

SOURCES: Dict[str, Dict[str, str]] = {
    "dvo": {
        "file": "dvo_2024_2690_de.xhtml",
        "url": "http://publications.europa.eu/resource/cellar/28f15de8-8ce9-11ef-a130-01aa75ed71a1.0004.03/DOC_1",
        "sha256": "04ba44ecbce9a803d893f4bd4cbfeb22935bb19b0145f963f1c8a9d5cc51d378",
        "media-type": "application/xhtml+xml",
        "title": "Durchführungsverordnung (EU) 2024/2690 der Kommission vom 17. Oktober 2024 (amtliche deutsche Fassung, ABl. L, 2024/2690)",
    },
    "guidance": {
        "file": "enisa_technical_implementation_guidance_v1.0.pdf",
        "url": "https://www.enisa.europa.eu/sites/default/files/2025-06/ENISA_Technical_implementation_guidance_on_cybersecurity_risk_management_measures_version_1.0.pdf",
        "sha256": "f03186edb047ece269ab9deeb3f0ec6172582ccc577617f0eb79e9bf96a7021b",
        "media-type": "application/pdf",
        "title": "ENISA Technical Implementation Guidance on Commission Implementing Regulation (EU) 2024/2690, version 1.0, June 2025",
    },
    "mapping": {
        "file": "enisa_technical_implementation_guidance_mapping_table_v1.2.xlsx",
        "url": "https://www.enisa.europa.eu/sites/default/files/2025-09/ENISA_Technical_Implementation_Guidance_Mapping_table_version_1.2.xlsx",
        "sha256": "b34ce42c46bd643dd3e5bc4aa03c2704fa006fc798946e36753914521d2be59b",
        "media-type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "title": "ENISA Technical Implementation Guidance — Mapping table, version 1.2, August 2025",
    },
}
# Text extraction is part of the build: another pypdf release may break lines differently.
PYPDF_VERSION = "7.2.0"

XHTML = "{http://www.w3.org/1999/xhtml}"


def _uuid(*parts: str) -> str:
    return str(uuid.uuid5(UUID_NAMESPACE, "|".join(parts)))


def _squash(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


# ── sources ───────────────────────────────────────────────────────────────────────────────

def fetch(key: str, download_dir: Path = DOWNLOAD_DIR) -> bytes:
    """Returns the pinned source bytes from the cache, downloading once; hash mismatch raises."""
    spec = SOURCES[key]
    path = download_dir / spec["file"]
    if not path.exists():
        download_dir.mkdir(parents=True, exist_ok=True)
        headers = {"User-Agent": "catalog-builder/1.0", "Accept-Language": "de"}
        if key == "dvo":
            headers["Accept"] = "application/xhtml+xml"
        request = urllib.request.Request(spec["url"], headers=headers)
        with urllib.request.urlopen(request, timeout=120) as response:
            data = response.read()
        if hashlib.sha256(data).hexdigest() != spec["sha256"]:
            raise ValueError(
                f"{key}: Download von {spec['url']} hat SHA-256 {hashlib.sha256(data).hexdigest()}, "
                f"gepinnt ist {spec['sha256']} — Quelle geändert, Pin bewusst prüfen."
            )
        path.write_bytes(data)
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != spec["sha256"]:
        raise ValueError(f"{key}: Cache-Datei {path} passt nicht zum gepinnten SHA-256 {spec['sha256']}")
    return data


# ── 1. regulation annex (German, normative) ───────────────────────────────────────────────

_MARKER = re.compile(r"^(?:[a-z]{1,2}\)|[ivx]+\)|\d+\.|—|–|-)$")


def _render(element: ET.Element, depth: int = 0) -> str:
    """Renders a cell of the annex as plain text; nested list tables become indented lines."""
    chunks: List[str] = []
    if element.text and element.text.strip():
        chunks.append(_squash(element.text))
    for child in element:
        tag = child.tag[len(XHTML):]
        if tag == "table":
            chunks.append(_render_list_table(child, depth))
        else:
            inner = _render(child, depth)
            if inner:
                chunks.append(inner)
        if child.tail and child.tail.strip():
            chunks.append(_squash(child.tail))
    out = ""
    for chunk in chunks:
        if not out:
            out = chunk
        elif chunk.startswith("\n") or out.endswith("\n"):
            out += chunk
        else:
            out += " " + chunk
    return out


def _render_list_table(table: ET.Element, depth: int) -> str:
    lines: List[str] = []
    for row in table.iter(f"{XHTML}tr"):
        # Only the rows of THIS table, not of tables nested in its cells.
        if _owning_table(table, row) is not table:
            continue
        cells = [c for c in row if c.tag == f"{XHTML}td"]
        texts = [_render(c, depth + 1).strip() for c in cells]
        texts = [t for t in texts if t]
        if not texts:
            continue
        if len(texts) >= 2 and _MARKER.match(texts[0]):
            line = f"{texts[0]} {' '.join(texts[1:])}"
        else:
            line = " ".join(texts)
        lines.append("  " * depth + line)
    return "\n" + "\n".join(lines) if lines else ""


_PARENTS: Dict[int, ET.Element] = {}


def _owning_table(root_table: ET.Element, row: ET.Element) -> Optional[ET.Element]:
    node: Optional[ET.Element] = row
    while node is not None:
        node = _PARENTS.get(id(node))
        if node is not None and node.tag == f"{XHTML}table":
            return node
    return None


def parse_regulation(xhtml: bytes) -> List[Dict[str, Any]]:
    """Returns the chapters of the Annex: [{nr, title, legal_basis, sections: [...]}].

    A section is `{nr, title, statement, points: [{nr, statement}]}`; chapters whose points
    sit directly under the chapter (7, 9) get them as sections with `title` None.
    """
    root = ET.fromstring(xhtml)
    _PARENTS.clear()
    for parent in root.iter():
        for child in parent:
            _PARENTS[id(child)] = parent
    annex = next((d for d in root.iter(f"{XHTML}div") if d.get("id") == "anx_1"), None)
    if annex is None:
        raise ValueError("Anhang (div#anx_1) nicht gefunden — Quelldokument hat ein anderes Format")

    chapters: List[Dict[str, Any]] = []
    section: Optional[Dict[str, Any]] = None
    for node in annex:
        tag = node.tag[len(XHTML):]
        if tag == "p" and node.get("class") == "oj-ti-grseq-1":
            text = _squash("".join(node.itertext()))
            match = re.match(r"^(\d+(?:\.\d+)?)\.\s+(.*)$", text)
            if not match:
                raise ValueError(f"Unerwartete Überschrift im Anhang: {text[:80]!r}")
            nr, title = match.group(1), match.group(2)
            if "." not in nr:
                basis = re.search(r"\((Artikel 21 [^()]*(?:\([^()]*\)[^()]*)*)\)\s*$", title)
                chapters.append({
                    "nr": nr, "title": title[:basis.start()].strip() if basis else title,
                    "legal_basis": basis.group(1) if basis else "", "sections": [],
                })
                section = None
            else:
                section = {"nr": nr, "title": title, "statement": "", "points": []}
                chapters[-1]["sections"].append(section)
        elif tag == "table":
            rendered = _render_list_table(node, 0).strip()
            match = re.match(r"^(\d+\.\d+(?:\.\d+)?)\.\s+(.*)$", rendered, re.S)
            if match and match.group(1).count(".") == 2:
                if section is None or not match.group(1).startswith(section["nr"] + "."):
                    raise ValueError(f"Nummer {match.group(1)} ohne passenden Abschnitt")
                section["points"].append({"nr": match.group(1), "statement": match.group(2).strip()})
            elif match:
                # Point directly under its chapter (7.1 ..., 9.1 ...): a statement-carrying unit.
                chapters[-1]["sections"].append(
                    {"nr": match.group(1), "title": None, "statement": match.group(2).strip(), "points": []}
                )
                section = None
            else:
                if section is None or section["points"]:
                    raise ValueError(f"Listenzeile ohne Abschnitt: {rendered[:80]!r}")
                section["statement"] = (section["statement"] + "\n" + rendered).strip()
        elif tag == "p" and chapters:
            if section is None or section["points"]:
                raise ValueError(f"Absatz ohne Abschnitt: {_squash(''.join(node.itertext()))[:80]!r}")
            section["statement"] = (section["statement"] + "\n" + _render(node)).strip()
    return chapters


def leaf_numbers(chapters: List[Dict[str, Any]]) -> List[str]:
    out: List[str] = []
    for chapter in chapters:
        for section in chapter["sections"]:
            if section["points"]:
                out.extend(p["nr"] for p in section["points"])
            else:
                out.append(section["nr"])
    return out


# ── 2. ENISA guidance (English, advisory) ─────────────────────────────────────────────────

def pdf_pages(pdf: bytes) -> List[str]:
    import pypdf

    if pypdf.__version__ != PYPDF_VERSION:
        raise RuntimeError(
            f"pypdf {pypdf.__version__} installiert, der Build ist auf {PYPDF_VERSION} festgelegt "
            "(Textextraktion ist Teil des deterministischen Ergebnisses)."
        )
    return [page.extract_text() or "" for page in pypdf.PdfReader(io.BytesIO(pdf)).pages]


_HEADER = re.compile(r"^(TECHNICAL IMPLEMENTATION GUIDANCE|June 2025, version 1\.0|\d{1,3})$")
_FOOTNOTE = re.compile(r"^\(\d{1,3}\)\s+\S")
_POINT = re.compile(r"^(\d{1,2}\.\d{1,2}(?:\.\d{1,2})?)\.?\s+\S")
# Block headings, optionally with footnote markers glued on by the PDF ("GUIDANCE67, 68").
_BLOCK = re.compile(r"^(TIPS|GUIDANCE|EXAMPLES OF EVIDENCE)\s*(?:\d{1,3}(?:\s*,\s*\d{1,3})*)?$")
_SECTION = re.compile(r"^(\d{1,2}\.\d{1,2})\s+[A-Z][A-Z ,\-–’'/&()]+$")


def _body_lines(pages: List[str]) -> List[str]:
    lines: List[str] = []
    started = False
    for page in pages:
        stripped = [ln.strip() for ln in page.split("\n")]
        if started and any(re.match(r"^ANNEX I\b", ln) for ln in stripped):
            break  # national frameworks and glossary: not part of the per-point guidance
        if not started:
            # The body starts on the first page that has the section heading AND guidance
            # (the table of contents has the heading only).
            if not ("GUIDANCE" in stripped
                    and any(re.match(r"^1\.1\s+POLICY ON THE SECURITY", ln) for ln in stripped)):
                continue
            started = True
        if any(re.match(r"^Chapter \d+$|^Chapter [IVX]+$", ln) for ln in stripped) and len(page) < 300:
            continue  # chapter title page
        for ln in stripped:
            if _FOOTNOTE.match(ln):
                break  # footnotes fill the rest of the page
            if not ln or _HEADER.match(ln):
                continue
            lines.append(ln)
    return lines


def _format_block(lines: List[str]) -> str:
    """Bullets `•` -> `- `, sub-bullets `o ` -> `  - `, wrapped lines joined."""
    items: List[str] = []
    for ln in lines:
        if ln.startswith("•"):
            items.append("- " + ln[1:].strip())
        elif re.match(r"^o\s+\S", ln):
            items.append("  - " + ln[1:].strip())
        elif re.match(r"^[▪■]\s*\S", ln):
            items.append("    - " + ln[1:].strip())
        elif items:
            items[-1] = items[-1] + " " + ln
        else:
            items.append(ln)
    return "\n".join(_squash_keep_indent(i) for i in items)


def _squash_keep_indent(line: str) -> str:
    indent = len(line) - len(line.lstrip(" "))
    return " " * indent + _squash(line)


def parse_guidance(pages: List[str], leaves: List[str], sections: List[str]) -> Dict[str, Dict[str, str]]:
    """Returns {nr: {guidance, evidence}} for points and {section nr: {tips, tips_evidence}}."""
    leaf_set, section_set = set(leaves), set(sections)
    blocks: Dict[Tuple[str, str], List[str]] = {}
    seen: set[str] = set()
    # Points that share one guidance block (6.9.1 + 6.9.2: two headings, then one GUIDANCE).
    current: List[str] = []
    current_section: Optional[str] = None
    mode: Optional[str] = None
    tips = False
    for ln in _body_lines(pages):
        point = _POINT.match(ln)
        sect = _SECTION.match(ln)
        if point and point.group(1) in leaf_set and point.group(1) not in seen:
            nr = point.group(1)
            seen.add(nr)
            current = current + [nr] if (mode is None and not tips and current) else [nr]
            current_section = nr.rsplit(".", 1)[0] if nr.count(".") == 2 else nr
            mode, tips = None, False
            continue
        if sect and sect.group(1) in section_set and sect.group(1) not in seen:
            current_section = sect.group(1)
            seen.add(current_section)
            current = [current_section] if current_section in leaf_set else []
            mode, tips = None, False
            continue
        block = _BLOCK.match(ln)
        if block and block.group(1) == "TIPS":
            tips, mode = True, None
            continue
        if block and block.group(1) == "GUIDANCE":
            mode = "tips" if tips else "guidance"
            continue
        if block:
            mode = "tips_evidence" if tips else "evidence"
            continue
        if mode is None:
            continue  # English requirement text between heading and GUIDANCE: not taken over
        owners = ([current_section] if current_section else []) if tips else current
        for owner in owners:
            blocks.setdefault((owner, mode), []).append(ln)
    result: Dict[str, Dict[str, str]] = {}
    for (owner, mode), lines in blocks.items():
        result.setdefault(owner, {})[mode] = _format_block(lines)
    return result


# ── 3. ENISA mapping table (xlsx, stdlib only) ────────────────────────────────────────────

_X = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


def parse_mapping_table(xlsx: bytes) -> Dict[str, Dict[str, str]]:
    """Returns {point no: {"iso27001": "...", "nist-csf": "..."}} from the sheet 'Mapping table'."""
    with zipfile.ZipFile(io.BytesIO(xlsx)) as archive:
        shared: List[str] = []
        if "xl/sharedStrings.xml" in archive.namelist():
            for si in ET.fromstring(archive.read("xl/sharedStrings.xml")).iter(f"{_X}si"):
                shared.append("".join(t.text or "" for t in si.iter(f"{_X}t")))
        workbook = ET.fromstring(archive.read("xl/workbook.xml"))
        rels = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        targets = {r.get("Id"): r.get("Target") for r in rels}
        sheet_path = None
        for sheet in workbook.iter(f"{_X}sheet"):
            if (sheet.get("name") or "").strip().lower() == "mapping table":
                sheet_path = "xl/" + targets[sheet.get(f"{_R}id")].lstrip("/").removeprefix("xl/")
        if sheet_path is None:
            raise ValueError("Blatt 'Mapping table' nicht in der ENISA-Mapping-Tabelle gefunden")
        rows: List[Dict[str, str]] = []
        for row in ET.fromstring(archive.read(sheet_path)).iter(f"{_X}row"):
            cells: Dict[str, str] = {}
            for cell in row.iter(f"{_X}c"):
                column = re.match(r"[A-Z]+", cell.get("r") or "").group(0)
                value = cell.find(f"{_X}v")
                if cell.get("t") == "s" and value is not None:
                    text = shared[int(value.text)]
                elif cell.get("t") == "inlineStr":
                    text = "".join(t.text or "" for t in cell.iter(f"{_X}t"))
                else:
                    text = value.text if value is not None else ""
                cells[column] = text or ""
            rows.append(cells)
    header = next((r for r in rows if _squash(r.get("A", "")).lower() == "point no"), None)
    if header is None:
        raise ValueError("Kopfzeile 'Point No' nicht gefunden")
    iso_col = next(c for c, v in header.items() if "27001" in v)
    nist_col = next(c for c, v in header.items() if "NIST" in v)
    out: Dict[str, Dict[str, str]] = {}
    for row in rows[rows.index(header) + 1:]:
        nr = _squash(row.get("A", "")).rstrip(".")
        if re.match(r"^\d+\.\d+$", nr):
            out[nr] = {"iso27001": normalize_iso_refs(row.get(iso_col, "")),
                       "nist-csf": ", ".join(_split_refs(row.get(nist_col, "")))}
    return out


def _split_refs(raw: str) -> List[str]:
    return [t for t in (_squash(x) for x in re.split(r"[,;\n]", raw or "")) if t]


def normalize_iso_refs(raw: str) -> str:
    """Cleans the ISO column: Greek capital alpha -> A, `A5.7` -> `A.5.7`; order kept, no dedup loss."""
    out: List[str] = []
    for token in _split_refs(raw):
        token = token.replace("Α", "A")
        token = re.sub(r"^A\s*\.?\s*(?=\d)", "A.", token)
        if token not in out:
            out.append(token)
    return ", ".join(out)


# ── assembly ──────────────────────────────────────────────────────────────────────────────

def _prop(name: str, value: str, ns: Optional[str] = None) -> Dict[str, str]:
    prop = {"name": name, "value": value}
    if ns:
        prop["ns"] = ns
    return prop


def _leaf_parts(cid: str, statement: str, guide: Dict[str, str]) -> List[Dict[str, str]]:
    parts = [{"id": f"{cid}_stmt", "name": "statement", "prose": statement}]
    if guide.get("guidance"):
        parts.append({"id": f"{cid}_gdn", "name": "guidance", "title": "ENISA Guidance", "prose": guide["guidance"]})
    if guide.get("evidence"):
        parts.append({"id": f"{cid}_obj", "name": "assessment-objective",
                      "title": "ENISA Examples of evidence", "prose": guide["evidence"]})
    return parts


def _mapping_props(refs: Optional[Dict[str, str]]) -> List[Dict[str, str]]:
    props: List[Dict[str, str]] = []
    if refs and refs.get("iso27001"):
        props.append(_prop("iso27001-2022-ref", refs["iso27001"], PROPS_NS))
    if refs and refs.get("nist-csf"):
        props.append(_prop("nist-csf-2.0-ref", refs["nist-csf"], PROPS_NS))
    return props


def build_catalog(xhtml: bytes, guidance_pages: List[str], xlsx: bytes) -> Dict[str, Any]:
    chapters = parse_regulation(xhtml)
    leaves = leaf_numbers(chapters)
    sections = [s["nr"] for c in chapters for s in c["sections"]]
    guides = parse_guidance(guidance_pages, leaves, sections)
    mapping = parse_mapping_table(xlsx)

    if [c["nr"] for c in chapters] != [str(i) for i in range(1, 14)]:
        raise ValueError(f"Kapitel nicht lückenlos 1–13: {[c['nr'] for c in chapters]}")
    missing_guidance = [nr for nr in leaves if not guides.get(nr, {}).get("guidance")]
    if missing_guidance:
        raise ValueError(f"ENISA-Guidance fehlt für {len(missing_guidance)} Punkte: {missing_guidance[:10]}")
    unmapped = sorted(set(mapping) - set(sections))
    if unmapped:
        raise ValueError(f"Mapping-Tabelle nennt unbekannte Punkte: {unmapped}")

    groups: List[Dict[str, Any]] = []
    for chapter in chapters:
        controls: List[Dict[str, Any]] = []
        for section in chapter["sections"]:
            sid = f"{ID_PREFIX}{section['nr']}"
            title = section["title"] or f"{chapter['title']} – Nummer {section['nr']}"
            control: Dict[str, Any] = {
                "id": sid, "title": title,
                "props": [_prop("label", section["nr"])] + _mapping_props(mapping.get(section["nr"])),
            }
            guide = guides.get(section["nr"], {})
            parts: List[Dict[str, str]] = []
            if section["points"]:
                if section["statement"]:
                    raise ValueError(f"Abschnitt {section['nr']} hat Fließtext UND nummerierte Punkte")
            else:
                if not section["statement"]:
                    raise ValueError(f"Abschnitt {section['nr']} ohne Anforderungstext")
                parts.extend(_leaf_parts(sid, section["statement"], guide))
            if guide.get("tips"):
                parts.append({"id": f"{sid}_tips", "name": "guidance", "title": "ENISA Tips", "prose": guide["tips"]})
            if guide.get("tips_evidence"):
                parts.append({"id": f"{sid}_tips_obj", "name": "assessment-objective",
                              "title": "ENISA Tips — Examples of evidence", "prose": guide["tips_evidence"]})
            if parts:
                control["parts"] = parts
            if section["points"]:
                control["controls"] = []
                for point in section["points"]:
                    if not point["statement"]:
                        raise ValueError(f"Nummer {point['nr']} ohne Anforderungstext")
                    pid = f"{ID_PREFIX}{point['nr']}"
                    control["controls"].append({
                        "id": pid, "title": f"{section['title']} – Nummer {point['nr']}",
                        "props": [_prop("label", point["nr"])],
                        "parts": _leaf_parts(pid, point["statement"], guides.get(point["nr"], {})),
                    })
            controls.append(control)
        group: Dict[str, Any] = {
            "id": f"kap-{chapter['nr']}", "title": chapter["title"],
            "props": [_prop("label", chapter["nr"])]
            + ([_prop("legal-basis", chapter["legal_basis"], PROPS_NS)] if chapter["legal_basis"] else []),
            "controls": controls,
        }
        groups.append(group)

    resources = []
    for key in ("dvo", "guidance", "mapping"):
        spec = SOURCES[key]
        resources.append({
            "uuid": _uuid("resource", key), "title": spec["title"],
            "rlinks": [{"href": spec["url"], "media-type": spec["media-type"],
                        "hashes": [{"algorithm": "SHA-256", "value": spec["sha256"]}]}],
        })
    return {"catalog": {
        "uuid": _uuid("catalog"),
        "metadata": {
            "title": "NIS2-Risikomanagementmaßnahmen: Durchführungsverordnung (EU) 2024/2690, Anhang, "
                     "mit ENISA Technical Implementation Guidance",
            "last-modified": LAST_MODIFIED,
            "version": CATALOG_VERSION,
            "oscal-version": OSCAL_VERSION,
            "props": [_prop("keywords", "NIS2, 2024/2690, ENISA, Risikomanagementmaßnahmen")],
            "links": [
                {"href": ELI, "rel": "canonical", "text": "ELI der Durchführungsverordnung (EU) 2024/2690"},
                {"href": f"#{_uuid('resource', 'dvo')}", "rel": "source"},
                {"href": f"#{_uuid('resource', 'guidance')}", "rel": "source"},
                {"href": f"#{_uuid('resource', 'mapping')}", "rel": "source"},
            ],
            "remarks": (
                "Deterministisch erzeugt von Gpp-ai-tool/scripts/build_enisa_nis2_catalog.py, ohne KI. "
                "Statements: amtlicher deutscher Wortlaut des Anhangs (© Europäische Union, "
                "Weiterverwendung gemäß Beschluss 2011/833/EU). Guidance und Nachweisbeispiele: "
                "ENISA Technical Implementation Guidance v1.0 (Quelle: ENISA; unverbindlich, englisch). "
                "Querverweise ISO/IEC 27001:2022 und NIST CSF 2.0: ENISA-Mapping-Tabelle v1.2; laut ENISA "
                "kein Maß für Gleichwertigkeit."
            ),
        },
        "groups": groups,
        "back-matter": {"resources": resources},
    }}


def serialize(catalog: Dict[str, Any]) -> bytes:
    return (json.dumps(catalog, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def build(download_dir: Path = DOWNLOAD_DIR) -> bytes:
    return serialize(build_catalog(
        fetch("dvo", download_dir), pdf_pages(fetch("guidance", download_dir)), fetch("mapping", download_dir),
    ))


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Baut den ENISA-NIS2-OSCAL-Katalog deterministisch.")
    parser.add_argument("--check", action="store_true", help="neu bauen und mit der eingecheckten Datei vergleichen")
    parser.add_argument("--update-pin", action="store_true",
                        help="ENISA_NIS2_CATALOG_SHA256 in src/utils/target_catalogs.py nachziehen")
    parser.add_argument("--output", type=Path, default=OUTPUT_PATH)
    args = parser.parse_args(argv)

    data = build()
    digest = hashlib.sha256(data).hexdigest()
    if args.check:
        same = args.output.exists() and args.output.read_bytes() == data
        print(f"{'OK' if same else 'ABWEICHUNG'}: {args.output} sha256={digest}", file=sys.stderr)
        return 0 if same else 1
    args.output.write_bytes(data)
    doc = json.loads(data)["catalog"]
    n_sections = sum(len(g["controls"]) for g in doc["groups"])
    n_points = sum(len(c.get("controls") or []) for g in doc["groups"] for c in g["controls"])
    print(f"geschrieben: {args.output} ({len(doc['groups'])} Kapitel, {n_sections} Abschnitte, "
          f"{n_points} nummerierte Unterpunkte) sha256={digest}", file=sys.stderr)
    if args.update_pin:
        source = PIN_FILE.read_text(encoding="utf-8")
        updated, n = re.subn(r'(ENISA_NIS2_CATALOG_SHA256 = ")[0-9a-f]{64}(")', rf"\g<1>{digest}\g<2>", source)
        if n != 1:
            raise RuntimeError(f"Pin-Konstante in {PIN_FILE} nicht genau einmal gefunden")
        PIN_FILE.write_text(updated, encoding="utf-8")
        print(f"Pin aktualisiert: {PIN_FILE}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
