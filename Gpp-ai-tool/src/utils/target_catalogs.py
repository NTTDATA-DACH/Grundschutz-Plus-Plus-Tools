"""
Target standards of the multi-standard mapping (`stage_standard_mapping`): one data model
(`TargetControl`) and one loader per standard.

  - `c5`         BSI C5:2026, from the OSCAL catalog in this repo (`kataloge/`, CC BY-ND 4.0).
                 Only the leaf criteria carry a statement and are mapped; the statement-less
                 parent controls (`ois-01`, ...) only lend their title to the label.
  - `enisa-nis2` Annex of Implementing Regulation (EU) 2024/2690 with the ENISA Technical
                 Implementation Guidance, from the OSCAL catalog built by
                 `scripts/build_enisa_nis2_catalog.py`. Mapped are the numbered points
                 (`nis2-2.1.2`); a section without numbered points is itself the unit.
  - `iso27001`   ISO/IEC 27001:2022 clauses 4-10 + Annex A, from the licensee's LOCAL corpus
                 (gitignored). IDs and labels come from `iso27001_2022_units`; the standard's
                 wording only ever travels in `statement`/`guidance`, which are prompt-only.

Every loader verifies the SHA-256 of its catalog file against the pin below (fail closed) and
returns the targets in catalog order together with the hash of what was read — that hash
goes into the run directory name, so a changed target corpus never resumes an old run.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from constants import REPO_ROOT
from utils.iso27001_2022_beschreibungen import BESCHREIBUNG_DE
from utils.iso27001_2022_units import (
    ISO27001_2022_UNITS,
    SECTION_ANNEX_A,
    SECTION_CLAUSE,
    UNITS_BY_ID,
    normalize_iso_id,
)

TARGET_KEYS = ("iso27001", "c5", "enisa-nis2")

C5_CATALOG_PATH = os.path.join(REPO_ROOT, "kataloge", "c5-2026-oscal-catalog.json")
C5_CATALOG_SHA256 = "ef008f3065a4b2a4056e0cc25033cfebca94d6a4251a6d83b45aef61b527ccad"
ENISA_NIS2_CATALOG_PATH = os.path.join(REPO_ROOT, "kataloge", "enisa-nis2-2024-2690-oscal-catalog.json")
# Written by scripts/build_enisa_nis2_catalog.py --update-pin after a deliberate rebuild.
ENISA_NIS2_CATALOG_SHA256 = "5150ce25559a80522a5b9d493fc51ed99f3b6683ce9100717bf4d26b424fc5a4"

C5_SECTIONS = ("basic", "additional-sharpen", "additional-complement")
NIS2_SECTION = "annex"
NIS2_ID_PREFIX = "nis2-"


@dataclass(frozen=True)
class TargetControl:
    id: str                  # exact OSCAL id-ref ("4.1", "A.5.1", "ois-01-01b", "nis2-2.1.2")
    display_id: str          # human-readable id ("Klausel 4.1", "A.5.1", "OIS-01-01B", "2.1.2")
    group_id: str            # parent group ("clause-4", "annex-a-5", "ois", "kap-2")
    group_title: str
    label: str               # published as target.props[name="label"] (ISO: own German topic only)
    section: str             # clause|annex-a (ISO), basic|additional-* (C5), annex (NIS2)
    statement: str           # normative text — prompt-only; for ISO NEVER persisted
    guidance: str = ""       # implementation hints / evidence examples (prompt-only)
    hint_refs: Tuple[str, ...] = ()  # deterministic cross references (e.g. ENISA -> ISO 27001)


def sha256_file(path: str | os.PathLike) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _load_pinned_json(path: str | os.PathLike, expected_sha256: Optional[str], what: str) -> Tuple[Dict[str, Any], str]:
    if not os.path.exists(path):
        raise FileNotFoundError(f"{what} fehlt: {path}")
    actual = sha256_file(path)
    if expected_sha256 is not None and actual != expected_sha256:
        raise ValueError(
            f"{what}: SHA-256 {actual} weicht vom Pin {expected_sha256} ab ({path}). "
            "Ein Katalogwechsel ist ein bewusster Pin-Wechsel."
        )
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f), actual


def _part(control: Dict[str, Any], name: str) -> str:
    return "\n\n".join(
        (p.get("prose") or "").strip() for p in control.get("parts") or []
        if p.get("name") == name and (p.get("prose") or "").strip()
    )


def _prop(control: Dict[str, Any], name: str) -> str:
    return next((p.get("value", "") for p in control.get("props") or [] if p.get("name") == name), "")


# ── BSI C5:2026 ───────────────────────────────────────────────────────────────────────────

def c5_targets_from_catalog(doc: Dict[str, Any]) -> List[TargetControl]:
    """The leaf criteria of the C5 catalog, in catalog order.

    A leaf is a child control with a `statement` part. Parents never become targets, whatever
    they carry; a leaf without statement or with an id that is not unique is an error — it
    could not be referenced by an exact `id-ref`.
    """
    targets: List[TargetControl] = []
    seen: set[str] = set()
    for group in doc["catalog"].get("groups") or []:
        group_title = re.sub(r"\s*\([A-Z0-9]+\)\s*$", "", group.get("title", "") or "")
        for parent in group.get("controls") or []:
            parent_title = (parent.get("title") or "").strip()
            parent_context = "\n\n".join(
                (p.get("prose") or "").strip() for p in parent.get("parts") or [] if (p.get("prose") or "").strip()
            )
            for leaf in parent.get("controls") or []:
                leaf_id = leaf["id"]
                statement = _part(leaf, "statement")
                if not statement:
                    raise ValueError(f"C5-Blattkriterium '{leaf_id}' ohne Statement")
                if leaf_id in seen:
                    raise ValueError(f"C5-Kriterien-ID '{leaf_id}' ist nicht eindeutig")
                if leaf.get("controls"):
                    raise ValueError(f"C5-Kriterium '{leaf_id}' hat unerwartet eigene Unter-Controls")
                seen.add(leaf_id)
                section = leaf.get("class") or ""
                if section not in C5_SECTIONS:
                    raise ValueError(f"C5-Kriterium '{leaf_id}': unbekannte Klasse {section!r}")
                display = leaf_id.upper()
                guidance = "\n\n".join(x for x in (_part(leaf, "guidance"), parent_context) if x)
                targets.append(TargetControl(
                    id=leaf_id, display_id=display, group_id=group["id"], group_title=group_title,
                    label=f"{display} — {parent_title} [{section}]", section=section,
                    statement=statement, guidance=guidance,
                ))
    return targets


def load_c5_2026_targets(
    path: str | os.PathLike = C5_CATALOG_PATH, expected_sha256: Optional[str] = C5_CATALOG_SHA256,
) -> Tuple[List[TargetControl], str]:
    doc, sha = _load_pinned_json(path, expected_sha256, "C5:2026-Katalog")
    return c5_targets_from_catalog(doc), sha


# ── ENISA NIS2 (DVO (EU) 2024/2690) ───────────────────────────────────────────────────────

def nis2_targets_from_catalog(doc: Dict[str, Any]) -> List[TargetControl]:
    """Every control of the NIS2 catalog that carries a statement (points and point-less sections)."""
    targets: List[TargetControl] = []

    def walk(control: Dict[str, Any], group: Dict[str, Any], inherited_refs: Tuple[str, ...]) -> None:
        refs = tuple(
            f"ISO/IEC 27001:2022 {v}" for v in _prop(control, "iso27001-2022-ref").split(", ") if v
        ) or inherited_refs
        statement = _part(control, "statement")
        if statement:
            cid = control["id"]
            guidance = "\n\n".join(x for x in (
                _part(control, "guidance"),
                ("Examples of evidence:\n" + _part(control, "assessment-objective"))
                if _part(control, "assessment-objective") else "",
            ) if x)
            targets.append(TargetControl(
                id=cid, display_id=cid[len(NIS2_ID_PREFIX):], group_id=group["id"],
                group_title=group.get("title", ""), label=control.get("title", ""),
                section=NIS2_SECTION, statement=statement, guidance=guidance, hint_refs=refs,
            ))
        for sub in control.get("controls") or []:
            walk(sub, group, refs)

    for group in doc["catalog"].get("groups") or []:
        for control in group.get("controls") or []:
            walk(control, group, ())
    ids = [t.id for t in targets]
    if len(ids) != len(set(ids)):
        raise ValueError("NIS2-Katalog: Control-IDs sind nicht eindeutig")
    return targets


def load_enisa_nis2_targets(
    path: str | os.PathLike = ENISA_NIS2_CATALOG_PATH,
    expected_sha256: Optional[str] = ENISA_NIS2_CATALOG_SHA256,
) -> Tuple[List[TargetControl], str]:
    doc, sha = _load_pinned_json(path, expected_sha256, "ENISA-NIS2-Katalog")
    return nis2_targets_from_catalog(doc), sha


# ── ISO/IEC 27001:2022 + 27002:2022 (local corpus) ────────────────────────────────────────

ISO_CORPUS_KEY = "units"


def iso_targets_from_corpus(doc: Dict[str, Any]) -> List[TargetControl]:
    """Joins the local corpus with the canonical unit list; all 123 units must be present.

    The corpus title is deliberately ignored: the published label is the project's own
    German topic, never the standard's title.
    """
    rows = doc.get(ISO_CORPUS_KEY)
    if not isinstance(rows, list):
        raise ValueError(f"ISO-Korpus: Schlüssel '{ISO_CORPUS_KEY}' fehlt oder ist keine Liste")
    by_id: Dict[str, Dict[str, Any]] = {}
    for row in rows:
        uid = normalize_iso_id(row.get("id", ""), row.get("section"))
        if uid in by_id:
            raise ValueError(f"ISO-Korpus: Einheit '{uid}' doppelt")
        if not (row.get("statement") or "").strip():
            raise ValueError(f"ISO-Korpus: Einheit '{uid}' ohne Anforderungstext")
        by_id[uid] = row
    missing = [u["id"] for u in ISO27001_2022_UNITS if u["id"] not in by_id]
    if missing:
        raise ValueError(f"ISO-Korpus unvollständig: {len(missing)} von 123 Einheiten fehlen, z. B. {missing[:8]}")
    targets: List[TargetControl] = []
    for unit in ISO27001_2022_UNITS:
        row = by_id[unit["id"]]
        targets.append(TargetControl(
            id=unit["id"], display_id=unit["display_id"], group_id=unit["group_id"],
            group_title=unit["group_title"], label=unit["thema_de"], section=unit["section"],
            statement=row["statement"].strip(), guidance=(row.get("guidance") or "").strip(),
        ))
    return targets


def iso_corpus_texts(doc: Dict[str, Any]) -> List[str]:
    """Every text of the local corpus the leak guard compares against (titles included)."""
    texts: List[str] = []
    for row in doc.get(ISO_CORPUS_KEY) or []:
        for key in ("title", "statement", "guidance"):
            if (row.get(key) or "").strip():
                texts.append(row[key])
    return texts


def iso_targets_builtin() -> List[TargetControl]:
    """The 123 units with this project's own German descriptions as statement (no norm wording)."""
    missing = [u["id"] for u in ISO27001_2022_UNITS if not BESCHREIBUNG_DE.get(u["id"], "").strip()]
    if missing or len(BESCHREIBUNG_DE) != len(ISO27001_2022_UNITS):
        raise ValueError(f"Eigene ISO-Beschreibungen passen nicht zur Einheitenliste (fehlend: {missing[:8]})")
    return [TargetControl(
        id=u["id"], display_id=u["display_id"], group_id=u["group_id"], group_title=u["group_title"],
        label=u["thema_de"], section=u["section"], statement=BESCHREIBUNG_DE[u["id"]], guidance="",
    ) for u in ISO27001_2022_UNITS]


def load_iso27001_2022_targets(path: str | os.PathLike) -> Tuple[List[TargetControl], Optional[str], List[str]]:
    """Returns targets, corpus hash and the corpus texts for the leak guard.

    With a licensed local corpus at `path` the norm text is used (and guarded against leaks).
    Without one the project's own descriptions are the target corpus; then there is no norm
    text in the run at all and the list of leak-guard texts is empty.
    """
    if not os.path.exists(path):
        return iso_targets_builtin(), None, []
    doc, sha = _load_pinned_json(path, None, "ISO-Korpus")
    return iso_targets_from_corpus(doc), sha, iso_corpus_texts(doc)


# ── shared ────────────────────────────────────────────────────────────────────────────────

def corpus_line(target: TargetControl) -> str:
    """One compact corpus line per target for the maker prefix: `id | label | statement`."""
    statement = re.sub(r"\s+", " ", target.statement).strip()
    refs = f" | Querverweise: {', '.join(target.hint_refs)}" if target.hint_refs else ""
    return f"{target.id} | {target.label} | {statement}{refs}"


def targets_sha256(targets: Iterable[TargetControl]) -> str:
    """Hash over everything a prompt can see of the targets (order included)."""
    payload = [[t.id, t.label, t.section, t.statement, t.guidance, list(t.hint_refs)] for t in targets]
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def iso_unit(target_id: str) -> Dict[str, str]:
    return UNITS_BY_ID[target_id]


__all__ = [
    "TargetControl", "TARGET_KEYS", "C5_CATALOG_PATH", "C5_CATALOG_SHA256", "C5_SECTIONS",
    "ENISA_NIS2_CATALOG_PATH", "ENISA_NIS2_CATALOG_SHA256", "NIS2_ID_PREFIX", "NIS2_SECTION",
    "SECTION_CLAUSE", "SECTION_ANNEX_A", "sha256_file", "c5_targets_from_catalog",
    "load_c5_2026_targets", "nis2_targets_from_catalog", "load_enisa_nis2_targets",
    "iso_targets_from_corpus", "iso_targets_builtin", "iso_corpus_texts", "load_iso27001_2022_targets", "corpus_line",
    "targets_sha256", "iso_unit", "Path",
]
