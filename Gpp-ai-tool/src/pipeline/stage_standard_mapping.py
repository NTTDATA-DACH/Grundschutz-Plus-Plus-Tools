"""
Pipeline Stage: Grundschutz++ -> target standard mapping (ISO/IEC 27001:2022 with Annex A,
BSI C5:2026, ENISA NIS2 / Implementing Regulation (EU) 2024/2690).

One engine for all three targets, three passes, one model per pass in one go:

  Pass 1  Maker, role `worker` — bidirectional candidate search in batches.
          1a `gpp-seitig`:  static prefix = rules + target corpus, item = 5 GS++ controls.
          1b `ziel-seitig`: static prefix = rules + GS++ corpus,   item = 5 target criteria.
          The merge is code: every returned id must be one of the ids that were sent,
          pairs are deduplicated, `matching-direction` becomes gpp-seitig | ziel-seitig | beide.
  Pass 2  Checker, role `judge` — one call per GS++ control with candidates. Own prompt, own
          schema, verdict per candidate: bestaetigt | abgelehnt | unsicher. Only `bestaetigt`
          goes on; `unsicher` is written to `unsicher_review.json` for a human, never
          published and never dropped.
  Pass 3  Relations, role `judge` — all confirmed targets of one GS++ control judged together
          as a family (lesson of Issue #37): relationship token + German Begründung, with
          the subsumption rule. For ISO the Begründung must not quote the standard; a
          deterministic leak guard checks every text again before the export.

Run directory `<WORK_DIR>/mappings/<target>-<hash12>/`, hash over (GS++ catalog sha256, target
corpus sha256, prompts, schemas, worker model, judge model, thinking levels, batch size):

    maker_gpp.jsonl  maker_target.jsonl  checker.jsonl  relations.jsonl   one JSON line per unit
    unsicher_review.json  run_report.json  spec.json

Idempotence — why a rerun never pays twice and never changes a result:
  (a) Every unit has a deterministic `unit_key` (pass + ids of its item + for the judge passes
      the ids of its candidates). A finished unit is appended as one line with status "ok"
      and flushed to disk before the next one is looked at. On start all "ok" lines are
      loaded and their units skipped: after an abort the model is called 0 times for
      finished units. A torn last line (crash mid-write) is ignored and its unit redone.
  (b) The maker lines are never rewritten: the checker reads them, it does not edit them.
  (c) After a complete run every unit is "ok", so a second run makes 0 API calls (no client
      is even constructed). The export is a pure function of the stored lines and
      `--version-date`: same date, byte-identical OSCAL JSON.
  (d) A failed unit stores nothing. The run then ends without touching the published file
      and says how many units are open; the next start redoes exactly those.
`--fresh` moves an existing run directory aside (`.alt-N`) and starts an empty one.
`--limit N` (smoke run) maps the first N GS++ controls and the first N target criteria and
writes its export into the run directory, never over the published file.
"""

from __future__ import annotations

import asyncio
import dataclasses
import datetime
import hashlib
import json
import logging
import math
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Awaitable, Callable, Dict, List, Optional, Sequence, Tuple

from clients.ai_client import PRICES_USD_PER_MTOK, AiClient, run_pool
from config import app_config
from constants import (
    GPP_CATALOG_PIN_SHA256,
    GPP_KOMPENDIUM_JSON_PATH,
    SDT_HELPER_OUTPUT_DIR,
    STANDARD_CATALOG_PIN_COMMITS,
    STANDARD_MAPPING_BATCH_SIZE,
    STANDARD_MAPPING_CHECK_CHUNK,
)
from pipeline.stage_ed23_anforderungen import batch_controls_block, build_gpp_match_contexts
from utils.data_loader import load_json_file
from utils.iso27001_2022_units import assert_no_verbatim_iso_leak, build_leak_index, find_verbatim_leak
from utils.oscal_mapping import (
    RELATIONSHIPS,
    STANDARD_SPECS,
    MappingTargetSpec,
    QUICK_DESCRIPTION,
    SOFT_DESCRIPTION,
    UNCHECKED_DESCRIPTION,
    to_standard_mapping_collection,
)
from utils.target_catalogs import (
    C5_CATALOG_SHA256,
    ENISA_NIS2_CATALOG_SHA256,
    TARGET_KEYS,
    TargetControl,
    corpus_line,
    load_c5_2026_targets,
    load_enisa_nis2_targets,
    load_iso27001_2022_targets,
    targets_sha256,
)

logger = logging.getLogger(__name__)

VERDICTS = ("bestaetigt", "abgelehnt", "unsicher")
MAX_CANDIDATES_PER_UNIT = 8
GUIDANCE_PROMPT_CHARS = 1_800
ISO_TARGET_HREF = "urn:iso:std:iso-iec:27001:ed-3:2022"
_SELF_RAW = "https://raw.githubusercontent.com/NTT-Data-Deutschland-SE/Grundschutz-Plus-Plus-Tools"

TARGET_NAMES = {
    "iso27001": "ISO/IEC 27001:2022 (Klauseln 4–10 und Annex A)",
    "c5": "BSI C5:2026",
    "enisa-nis2": "NIS2-Durchführungsverordnung (EU) 2024/2690 (Anhang)",
}

# ── prompts (static: they are the head of the implicitly cached prefix) ───────────────────

_MATCH_CRITERIA = """Ein Treffer liegt nur vor, wenn beide Texte DENSELBEN Regelungsgegenstand haben: dieselbe Pflicht
oder dieselbe Maßnahme an demselben Objekt, sodass eine Organisation mit der Umsetzung des einen
Textes einen benennbaren Teil des anderen erfüllt.
Kein Treffer sind: bloße Themennähe (beide handeln von "Zugriff", "Protokollierung", "Lieferanten"),
ein gemeinsames Schlagwort, eine allgemeine Rahmenpflicht gegenüber einer speziellen Einzelmaßnahme
ohne inhaltliche Deckung, sowie Inhalte, die primär zu einem Nachbar-Control derselben Praktik gehören."""

MAKER_GPP_SYSTEM = """Du bist Fachgutachter für Informationssicherheits-Standards und suchst Zuordnungskandidaten
zwischen dem BSI Grundschutz++ (GS++) und {ziel}.

Aufgabe: Du erhältst je Anfrage einige GS++-Controls. Nenne für JEDES die Ziel-Kriterien aus dem
unten stehenden Korpus, die inhaltlich zu diesem Control passen (Kandidatensuche: im Zweifel
nominieren, ein zweiter Prüfer entscheidet streng).

""" + _MATCH_CRITERIA + """

Regeln:
- Verwende ausschließlich IDs aus dem Korpus, zeichengenau. Erfinde keine IDs.
- Höchstens {max_k} Ziel-Kriterien je GS++-Control, die stärksten zuerst. Passt keines, gib eine leere Liste zurück.
- Beantworte jedes GS++-Control genau einmal unter seiner control_id.
- begruendung: ein kurzer deutscher Satz in eigenen Worten, der den gemeinsamen Regelungsgegenstand benennt.{iso_regel}
- Die "Nachbar-Maßnahmen" eines Controls sind Negativkontext: was primär dorthin gehört, ist kein Treffer.

Ziel-Korpus (Format: ID | Bezeichnung | Anforderungstext):
{korpus}"""

MAKER_TARGET_SYSTEM = """Du bist Fachgutachter für Informationssicherheits-Standards und suchst Zuordnungskandidaten
zwischen {ziel} und dem BSI Grundschutz++ (GS++).

Aufgabe: Du erhältst je Anfrage einige Ziel-Kriterien von {ziel}. Nenne für JEDES die GS++-Controls
aus dem unten stehenden Korpus, die inhaltlich zu diesem Kriterium passen (Kandidatensuche: im
Zweifel nominieren, ein zweiter Prüfer entscheidet streng).

""" + _MATCH_CRITERIA + """

Regeln:
- Verwende ausschließlich GS++-IDs aus dem Korpus, zeichengenau. Erfinde keine IDs.
- Höchstens {max_k} GS++-Controls je Ziel-Kriterium, die stärksten zuerst. Passt keines, gib eine leere Liste zurück.
- Beantworte jedes Ziel-Kriterium genau einmal unter seiner ziel_id.
- begruendung: ein kurzer deutscher Satz in eigenen Worten, der den gemeinsamen Regelungsgegenstand benennt.{iso_regel}

GS++-Korpus (Format: ID | Praktik | Titel | Anforderungstext):
{korpus}"""

CHECKER_SYSTEM = """Du bist unabhängiger Prüfer (Auditor) für Standard-Mappings. Ein anderes Modell hat Kandidaten
vorgeschlagen, welche Kriterien von {ziel} zu einem Control des BSI Grundschutz++ (GS++) passen. Du
prüfst jeden Kandidaten einzeln und streng gegen den Wortlaut. Die Begründung des Vorschlagenden ist
nur ein Hinweis, kein Beleg: übernimm sie nicht, sondern prüfe selbst.

Urteile je Kandidat:
- "bestaetigt": Das GS++-Control und das Ziel-Kriterium haben denselben Regelungsgegenstand. Es lässt
  sich eine konkrete Pflicht oder Maßnahme benennen, die in BEIDEN Texten steht (ganz oder teilweise).
  Unterschiedlicher Umfang ist kein Ablehnungsgrund — den Umfang bestimmt ein späterer Schritt.
- "abgelehnt": Es gibt keine solche gemeinsame Pflicht. Typische Fälle:
    * bloße Themennähe oder gemeinsames Schlagwort (beide erwähnen Protokolle, Rollen, Lieferanten ...),
    * Verwechslung mit einem Nachbar-Control: der Inhalt gehört primär zu einer der aufgeführten
      Nachbar-Maßnahmen derselben Praktik, nicht zu diesem Control,
    * anderes Objekt (z. B. Schutz von Räumen gegenüber Schutz von Netzen), andere Phase (Planung
      gegenüber Betrieb gegenüber Überprüfung) oder anderer Adressat, ohne dass sich eine Pflicht deckt,
    * allgemeine Rahmen- oder Managementpflicht gegenüber spezieller technischer Einzelmaßnahme, wenn
      die Rahmenpflicht die Einzelmaßnahme nicht inhaltlich verlangt,
    * die Deckung ergibt sich nur aus den Umsetzungshinweisen, nicht aus dem Anforderungstext beider Seiten.
- "unsicher": Der Wortlaut lässt die Entscheidung nicht zu (mehrdeutiger Begriff, Deckung hängt von
  einer Auslegung ab, die der Text nicht trägt). Wähle "unsicher" statt zu raten; diese Fälle gehen an
  einen Menschen.

Vorgehen je Kandidat:
1. Benenne für dich die Kernpflicht des GS++-Controls (Verb + Objekt) aus dem Anforderungstext.
2. Benenne die Kernpflicht des Ziel-Kriteriums aus seinem Anforderungstext.
3. Decken sich beide mindestens in einer konkreten Pflicht? Nur dann "bestaetigt".
4. Prüfe gegen die Nachbar-Maßnahmen: Passt ein Nachbar deutlich besser, dann "abgelehnt".

Formales:
- Gib für JEDEN Kandidaten genau ein Urteil ab, adressiert über seine Nummer (K1, K2, ... -> nr 1, 2, ...).
- pruefnotiz: ein bis zwei kurze deutsche Sätze in eigenen Worten: welche Pflicht sich deckt bzw. woran es
  scheitert. Keine wörtlichen Zitate aus dem Zielstandard. Korrektes Deutsch mit Umlauten und ß.
- Umsetzungshinweise (Guidance) dienen nur dem Verständnis; maßgeblich ist der Anforderungstext."""

RELATION_SYSTEM = """Du bestimmst für ein Control des BSI Grundschutz++ (GS++) die OSCAL-Relation zu jedem seiner bereits
geprüften und bestätigten Ziel-Kriterien von {ziel}. Alle Ziel-Kriterien dieses Controls liegen dir
GEMEINSAM vor: beurteile sie als Familie und widerspruchsfrei.

Die Relation beschreibt IMMER das GS++-Control relativ zum Ziel-Kriterium:
- "equal-to":        gleicher Wortlaut in der Sache, gleiche Pflichten, gleicher Umfang.
- "equivalent-to":   gleiche Pflichten und gleicher Umfang, anders formuliert.
- "superset-of":     das GS++-Control verlangt ALLES, was das Ziel-Kriterium verlangt, und mehr.
- "subset-of":       das Ziel-Kriterium verlangt ALLES, was das GS++-Control verlangt, und mehr.
- "intersects-with": beide decken sich in einem Teil, und JEDE Seite hat etwas, das die andere nicht hat.

Subsumtionsregel (zwingend): Prüfe beide Richtungen einzeln.
  (1) Hat das GS++-Control eine Pflicht, eine Phase, eine Rolle oder ein Objekt, das im Ziel-Kriterium fehlt?
  (2) Hat das Ziel-Kriterium eine Pflicht, eine Phase, eine Rolle oder ein Objekt, das im GS++-Control fehlt?
  (1) ja und (2) ja  -> "intersects-with" (niemals superset-of oder subset-of).
  (1) ja und (2) nein -> "superset-of".   (1) nein und (2) ja -> "subset-of".
  beide nein -> "equivalent-to" (bzw. "equal-to" bei sachlich gleichem Wortlaut).
Ein zweites Verb, eine zweite Pflicht, eine andere Lebenszyklusphase (planen / umsetzen / überprüfen),
eine Dokumentations- oder Genehmigungspflicht zählt als "etwas, das die andere Seite nicht hat".

Familienregel: Ein GS++-Control kann nicht zu mehreren verschiedenen Ziel-Kriterien zugleich
"equal-to"/"equivalent-to" sein, wenn diese Kriterien Unterschiedliches verlangen. Deckt das Control
mehrere Kriterien jeweils nur teilweise ab, ist es zu jedem "intersects-with" oder "superset-of",
nie "equivalent-to".

begruendung je Paar: ein bis zwei kurze deutsche Sätze, zusammen höchstens 45 Wörter, sachlich-funktional,
in eigenen Worten. Sie muss die gewählte Relation tragen: nenne, was sich deckt, und — außer bei
equal-to/equivalent-to — was auf welcher Seite darüber hinausgeht (das Wichtigste, keine Aufzählung
aller Einzelpunkte). Korrektes Deutsch mit Umlauten und ß (ä, ö, ü — nicht ae, oe, ue).{iso_regel}

Formales: genau ein Eintrag je Paar, adressiert über seine Nummer (P1, P2, ... -> nr 1, 2, ...)."""

ISO_RULE_MAKER = (
    "\n- Zitatverbot: Gib keinen Wortlaut der ISO/IEC-Normen wieder, auch nicht in Teilen; "
    "formuliere vollständig in eigenen Worten."
)
ISO_RULE_RELATION = (
    "\nZitatverbot: Die Begründung darf keinen Wortlaut der ISO/IEC-Normen enthalten, auch keine "
    "Satzteile. Beschreibe den Inhalt des Ziel-Kriteriums ausschließlich mit eigenen Worten."
)


def _list_schema(id_key: str) -> Dict[str, Any]:
    return {
        "type": "object",
        "properties": {"ergebnisse": {"type": "array", "items": {
            "type": "object",
            "properties": {
                id_key: {"type": "string"},
                "treffer": {"type": "array", "items": {
                    "type": "object",
                    "properties": {"id": {"type": "string"}, "begruendung": {"type": "string"}},
                    "required": ["id", "begruendung"],
                }},
            },
            "required": [id_key, "treffer"],
        }}},
        "required": ["ergebnisse"],
    }


MAKER_GPP_SCHEMA = _list_schema("control_id")
MAKER_TARGET_SCHEMA = _list_schema("ziel_id")
CHECKER_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {"urteile": {"type": "array", "items": {
        "type": "object",
        "properties": {
            "nr": {"type": "integer"},
            "urteil": {"type": "string", "enum": list(VERDICTS)},
            "pruefnotiz": {"type": "string"},
        },
        "required": ["nr", "urteil", "pruefnotiz"],
    }}},
    "required": ["urteile"],
}
RELATION_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {"paare": {"type": "array", "items": {
        "type": "object",
        "properties": {
            "nr": {"type": "integer"},
            "relationship": {"type": "string", "enum": list(RELATIONSHIPS)},
            "begruendung": {"type": "string"},
        },
        "required": ["nr", "relationship", "begruendung"],
    }}},
    "required": ["paare"],
}


# Quick check (--check quick): verdict and relation in one cheap worker call. Deliberately not
# part of PROMPT_VERSION — its units carry QUICK_CHECK_VERSION in their key instead, so adding or
# changing it never invalidates the maker results of a run directory.
CHECK_MODES = ("full", "quick", "none")
QUICK_CHECK_VERSION = "q1"
QUICK_CHECK_PAIRS = 12
QUICK_STATEMENT_CHARS = 900
QUICK_CHECK_SYSTEM = """Du prüfst vorgeschlagene Zuordnungen zwischen Controls des BSI Grundschutz++ (GS++) und
Kriterien von {ziel}. Die Anfrage enthält ein oder mehrere GS++-Controls (je mit ===) und darunter
nummerierte Kandidaten [K1], [K2], ...; jeder Kandidat nennt, zu welchem Control er gehört.

Urteil je Kandidat:
- "bestaetigt": Control und Ziel-Kriterium haben denselben Regelungsgegenstand; es lässt sich eine
  konkrete Pflicht oder Maßnahme benennen, die in BEIDEN Texten steht (ganz oder teilweise).
- "abgelehnt": bloße Themennähe oder gemeinsames Schlagwort, anderes Objekt, andere Phase (planen /
  umsetzen / überprüfen) ohne gemeinsame Pflicht, oder allgemeine Rahmenpflicht gegenüber spezieller
  Einzelmaßnahme ohne inhaltliche Deckung. Im Zweifel "abgelehnt".

relationship (nur bei "bestaetigt" von Bedeutung, sonst "intersects-with" eintragen) beschreibt das
GS++-Control relativ zum Ziel-Kriterium:
- "equivalent-to": gleiche Pflichten, gleicher Umfang.   - "equal-to": zusätzlich sachlich gleicher Wortlaut.
- "superset-of": das GS++-Control verlangt alles, was das Ziel-Kriterium verlangt, und mehr.
- "subset-of": das Ziel-Kriterium verlangt alles, was das GS++-Control verlangt, und mehr.
- "intersects-with": beide decken sich in einem Teil, und jede Seite hat etwas, das die andere nicht hat.

begruendung: EIN kurzer deutscher Satz (höchstens 30 Wörter) in eigenen Worten: was sich deckt bzw. woran
es scheitert. Korrektes Deutsch mit Umlauten und ß.{iso_regel}

Formales: genau ein Eintrag je Kandidat, adressiert über seine Nummer (K1 -> nr 1, ...)."""
# Soft pass (--soft): partial matches for controls the strict check left without a mapping.
SOFT_VERSION = "s2"
SOFT_MAKER_HINT = (
    "Hinweis: Für die folgenden Controls wurde bisher kein Ziel-Kriterium gefunden. Nenne deshalb auch "
    "Teilüberdeckungen: Ziel-Kriterien, die einen Teil des Controls verlangen, die das Control als "
    "Einzelmaßnahme konkretisiert oder die dasselbe Schutzziel am selben Gegenstand verfolgen. Ein "
    "plausibler Teil-Treffer ist besser als keiner; passt wirklich nichts, bleibt die Liste leer."
)
SOFT_CHECK_SYSTEM = """Du prüfst vorgeschlagene Zuordnungen zwischen Controls des BSI Grundschutz++ (GS++) und
Kriterien von {ziel}. Ziel ist eine Orientierungshilfe für Anwender: Wer ein GS++-Control umsetzt, soll
sehen, bei welchen Kriterien des anderen Standards ihm das hilft. Deshalb zählen ausdrücklich auch
TEILWEISE Zuordnungen. Die Anfrage enthält ein oder mehrere GS++-Controls (je mit ===) und darunter
nummerierte Kandidaten [K1], [K2], ...; jeder Kandidat nennt, zu welchem Control er gehört.

Urteil je Kandidat:
- "bestaetigt": Wer das GS++-Control umsetzt, erfüllt damit einen BENENNBAREN TEIL des Ziel-Kriteriums
  (oder umgekehrt). Dazu genügt EINES davon:
    * das GS++-Control ist eine konkrete Einzelmaßnahme, die das (allgemeinere) Ziel-Kriterium für
      einen Teilbereich unmittelbar erfüllt,
    * das Ziel-Kriterium ist eine Einzelmaßnahme, die vom (allgemeineren) GS++-Control mit verlangt wird,
    * beide verlangen dieselbe Art von Maßnahme am selben Gegenstand, bei unterschiedlichem Umfang,
      Detailgrad oder unterschiedlicher Lebenszyklusphase.
  Unterschiedlicher Umfang ist ausdrücklich kein Ablehnungsgrund.
- "abgelehnt":
    * nur gemeinsames Schlagwort oder Oberthema, anderer Gegenstand oder anderes Schutzziel,
    * nur mittelbarer Zusammenhang: das Control "unterstützt", "bereitet vor", "liefert eine Grundlage
      für" oder "ist Voraussetzung für" das Ziel-Kriterium, ohne selbst einen Teil davon zu erfüllen,
    * das Ziel-Kriterium ist eine allgemeine Querschnittspflicht (Dokumentenlenkung, Rollen, Ressourcen,
      Führung, Richtlinien allgemein) und das Control nur einer von beliebig vielen Anwendungsfällen davon.
  Faustregel: Würde ein Auditor das umgesetzte Control als Nachweis für einen Teil des Ziel-Kriteriums
  akzeptieren? Wenn ja "bestaetigt", sonst "abgelehnt".

relationship beschreibt das GS++-Control relativ zum Ziel-Kriterium:
- "subset-of": das Control ist der engere Teil; das Ziel-Kriterium verlangt mehr oder ist allgemeiner.
- "superset-of": das Control ist umfassender und schließt das Ziel-Kriterium ein.
- "intersects-with": beide decken sich in einem Teil, und jede Seite hat etwas Eigenes.
- "equivalent-to" / "equal-to": nur bei gleichem Umfang.
Bei "abgelehnt" trage "intersects-with" ein.

begruendung: EIN kurzer deutscher Satz (höchstens 30 Wörter) in eigenen Worten: welcher Teil sich deckt
bzw. wozu das Control beiträgt, oder woran es scheitert. Korrektes Deutsch mit Umlauten und ß.{iso_regel}

Formales: genau ein Eintrag je Kandidat, adressiert über seine Nummer (K1 -> nr 1, ...)."""
QUICK_CHECK_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {"urteile": {"type": "array", "items": {
        "type": "object",
        "properties": {
            "nr": {"type": "integer"},
            "urteil": {"type": "string", "enum": ["bestaetigt", "abgelehnt"]},
            "relationship": {"type": "string", "enum": list(RELATIONSHIPS)},
            "begruendung": {"type": "string"},
        },
        "required": ["nr", "urteil", "relationship", "begruendung"],
    }}},
    "required": ["urteile"],
}


def _sha(payload: Any) -> str:
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


PROMPT_VERSION = _sha([MAKER_GPP_SYSTEM, MAKER_TARGET_SYSTEM, CHECKER_SYSTEM, RELATION_SYSTEM,
                       ISO_RULE_MAKER, ISO_RULE_RELATION, MAX_CANDIDATES_PER_UNIT, GUIDANCE_PROMPT_CHARS])[:16]
SCHEMA_VERSION = _sha([MAKER_GPP_SCHEMA, MAKER_TARGET_SCHEMA, CHECKER_SCHEMA, RELATION_SCHEMA])[:16]


# ── run directory ─────────────────────────────────────────────────────────────────────────

class UnitStore:
    """Append-only JSONL checkpoint of one pass: one line per finished unit, keyed by `unit_key`."""

    def __init__(self, path: Path):
        self.path = path
        self.done: Dict[str, Dict[str, Any]] = {}
        self._lock = asyncio.Lock()
        if path.exists():
            with open(path, "r", encoding="utf-8") as f:
                for line in f:
                    try:
                        record = json.loads(line)
                    except json.JSONDecodeError:
                        continue  # torn last line of an aborted run: its unit is simply redone
                    if isinstance(record, dict) and record.get("status") == "ok" and record.get("unit_key"):
                        self.done[record["unit_key"]] = record

    async def put(self, unit_key: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        record = {"unit_key": unit_key, "status": "ok", **payload}
        line = json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n"
        async with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            # One write of one complete line, flushed and synced before the unit counts as done.
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(line)
                f.flush()
                os.fsync(f.fileno())
            self.done[unit_key] = record
        return record


def compute_spec_hash(target_key: str, gpp_sha256: str, target_sha256: str, settings: Any) -> Tuple[str, Dict[str, Any]]:
    spec = {
        "target": target_key,
        "gpp_catalog_sha256": gpp_sha256,
        "target_corpus_sha256": target_sha256,
        "prompt_version": PROMPT_VERSION,
        "schema_version": SCHEMA_VERSION,
        "worker_model": settings.gemini_model,
        "judge_model": settings.gemini_judge_model,
        "maker_thinking": settings.maker_thinking_level,
        "checker_thinking": settings.checker_thinking_level,
        "batch_size": STANDARD_MAPPING_BATCH_SIZE,
        "check_chunk": STANDARD_MAPPING_CHECK_CHUNK,
    }
    return _sha(spec)[:12], spec


def prepare_run_dir(work_dir: Path, target_key: str, spec_hash: str, spec: Dict[str, Any], fresh: bool) -> Path:
    run_dir = Path(work_dir) / "mappings" / f"{target_key}-{spec_hash}"
    if fresh and run_dir.exists():
        n = 1
        while run_dir.with_name(f"{run_dir.name}.alt-{n}").exists():
            n += 1
        run_dir.rename(run_dir.with_name(f"{run_dir.name}.alt-{n}"))
        logger.info(f"--fresh: bisheriges Laufverzeichnis nach {run_dir.name}.alt-{n} verschoben.")
    run_dir.mkdir(parents=True, exist_ok=True)
    _write_json(run_dir / "spec.json", spec)
    return run_dir


def _write_json(path: Path, data: Any) -> None:
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)


# ── rendering ─────────────────────────────────────────────────────────────────────────────

def _clip(text: str, limit: int) -> str:
    text = (text or "").strip()
    return text if len(text) <= limit else text[:limit].rstrip() + " […]"


def gpp_corpus_text(gpp: Dict[str, Dict[str, str]]) -> str:
    return "\n".join(
        f"{c.get('label') or cid} | {c.get('praktik', '')} | {c.get('title', '')} | {' '.join(c.get('prose', '').split()).strip()}"
        for cid, c in gpp.items()
    )


def target_corpus_text(targets: Sequence[TargetControl]) -> str:
    return "\n".join(corpus_line(t) for t in targets)


def target_block(target: TargetControl) -> str:
    refs = f"\nQuerverweise laut Herausgeber: {', '.join(target.hint_refs)}" if target.hint_refs else ""
    return (
        f"### {target.id} — {target.label} (Bereich \"{target.group_title}\", Typ {target.section})\n"
        f"Anforderungstext: {target.statement.strip()}\n"
        f"Umsetzungshinweise: {_clip(target.guidance, GUIDANCE_PROMPT_CHARS) or '(keine)'}{refs}"
    )


def control_block(cid: str, control: Dict[str, str]) -> str:
    return (
        f"GS++-Control {control.get('label') or cid} — {control.get('title', '')} (Praktik \"{control.get('praktik', '')}\")\n"
        f"Anforderungstext: {control.get('prose', '')}\n"
        f"Erläuterung: {control.get('guidance') or '(keine)'}\n"
        f"Nachbar-Maßnahmen derselben Praktik (Negativkontext):\n{control.get('siblings') or '(keine)'}"
    )


def system_prompts(target_key: str, gpp: Dict[str, Dict[str, str]], targets: Sequence[TargetControl]) -> Dict[str, str]:
    ziel = TARGET_NAMES[target_key]
    iso = target_key == "iso27001"
    return {
        "maker_gpp": MAKER_GPP_SYSTEM.format(
            ziel=ziel, max_k=MAX_CANDIDATES_PER_UNIT, iso_regel=ISO_RULE_MAKER if iso else "",
            korpus=target_corpus_text(targets),
        ),
        "maker_target": MAKER_TARGET_SYSTEM.format(
            ziel=ziel, max_k=MAX_CANDIDATES_PER_UNIT, iso_regel=ISO_RULE_MAKER if iso else "",
            korpus=gpp_corpus_text(gpp),
        ),
        "checker": CHECKER_SYSTEM.format(ziel=ziel),
        "relation": RELATION_SYSTEM.format(ziel=ziel, iso_regel=ISO_RULE_RELATION if iso else ""),
    }


# ── cost estimate ─────────────────────────────────────────────────────────────────────────

CHARS_PER_TOKEN = 3.3   # German/English prose with IDs; measured order of magnitude, not exact
# Output + thinking tokens per call are taken from the C5 smoke run of 3 Dec 2026 (maker ~3k,
# checker/relations ~2k) with a margin; the estimate is an order of magnitude, the usage
# report at the end of the run is the real number.
EST_CACHE_HIT = 0.8     # share of the static prefix billed as cached after the warm-up call
EST_CHECK_SHARE = 0.85  # GS++ controls expected to have at least one candidate
EST_RELATION_SHARE = 0.75
EST_CANDIDATES = 5      # average candidates per control in the checker


def estimate_mapping_cost(
    target_key: str, gpp: Dict[str, Dict[str, str]], targets: Sequence[TargetControl], settings: Any,
    prompts: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Expected calls, tokens and USD per model, from the real text lengths, before any call."""
    prompts = prompts or system_prompts(target_key, gpp, targets)
    tok = lambda chars: int(chars / CHARS_PER_TOKEN)  # noqa: E731
    n_gpp, n_t = len(gpp), len(targets)
    batch = STANDARD_MAPPING_BATCH_SIZE
    gpp_item = sum(len(control_block(c, v)) for c, v in gpp.items()) / max(1, n_gpp)
    target_item = sum(len(target_block(t)) for t in targets) / max(1, n_t)

    def phase(calls: int, prefix_chars: float, item_chars: float, out_tokens: int) -> Dict[str, int]:
        prefix = tok(prefix_chars) * calls
        cached = int(tok(prefix_chars) * max(0, calls - 1) * EST_CACHE_HIT) if tok(prefix_chars) >= 4096 else 0
        return {"calls": calls, "input": prefix + tok(item_chars) * calls, "cached": cached,
                "output": out_tokens * calls}

    phases = {
        "pass1a_maker_gpp": ("worker", phase(math.ceil(n_gpp / batch), len(prompts["maker_gpp"]), gpp_item * batch, 3_500)),
        "pass1b_maker_ziel": ("worker", phase(math.ceil(n_t / batch), len(prompts["maker_target"]), target_item * batch, 3_500)),
        "pass2_checker": ("judge", phase(int(n_gpp * EST_CHECK_SHARE), len(prompts["checker"]),
                                         gpp_item + target_item * EST_CANDIDATES, 2_500)),
        "pass3_relationen": ("judge", phase(int(n_gpp * EST_RELATION_SHARE), len(prompts["relation"]),
                                            gpp_item + target_item * 0.6 * EST_CANDIDATES, 2_000)),
    }
    models = {"worker": settings.gemini_model, "judge": settings.gemini_judge_model}
    per_model: Dict[str, Dict[str, float]] = {}
    for _name, (role, p) in phases.items():
        row = per_model.setdefault(models[role], {"calls": 0, "input": 0, "cached": 0, "output": 0, "usd": 0.0})
        for k in ("calls", "input", "cached", "output"):
            row[k] += p[k]
        price = PRICES_USD_PER_MTOK.get(models[role])
        if price:
            row["usd"] += ((p["input"] - p["cached"]) * price["input"] + p["cached"] * price["cached"]
                           + p["output"] * price["output"]) / 1_000_000
    estimate = {
        "target": target_key, "gpp_controls": n_gpp, "target_controls": n_t,
        "phases": {name: {"role": role, **p} for name, (role, p) in phases.items()},
        "per_model": per_model, "usd_total": round(sum(r["usd"] for r in per_model.values()), 2),
        "assumptions": {"chars_per_token": CHARS_PER_TOKEN, "cache_hit": EST_CACHE_HIT,
                        "check_share": EST_CHECK_SHARE, "relation_share": EST_RELATION_SHARE},
    }
    print(f"[Kostenschätzung {target_key}] {n_gpp} GS++-Controls × {n_t} Ziel-Kriterien", file=sys.stderr)
    for model, row in per_model.items():
        print(f"  {model}: ~{int(row['calls'])} Calls, input ~{int(row['input']):,} Tokens "
              f"(davon cached ~{int(row['cached']):,}), output+thinking ~{int(row['output']):,} Tokens, "
              f"~${row['usd']:.2f}", file=sys.stderr)
    print(f"  Summe ~${estimate['usd_total']:.2f} (Annahmen: {int(EST_CACHE_HIT * 100)} % Cache-Treffer auf dem "
          f"Prefix nach dem Warm-up, {EST_CANDIDATES} Kandidaten je Control)", file=sys.stderr)
    return estimate


# ── pass 1: maker ─────────────────────────────────────────────────────────────────────────

def _chunks(items: Sequence[Any], size: int) -> List[List[Any]]:
    return [list(items[i:i + size]) for i in range(0, len(items), size)]


def _unit_key(prefix: str, *parts: Any) -> str:
    return f"{prefix}:{_sha(list(parts))[:16]}"


def filter_maker_response(
    response: Any, id_key: str, requested: Sequence[str], valid_other: Dict[str, str],
    labels: Optional[Dict[str, str]] = None,
) -> Tuple[Dict[str, List[Dict[str, str]]], List[str], int]:
    """Deterministic ID filter of one maker response.

    Keeps a result block only for a requested id and a hit only if its id is one of the ids
    the model was sent (`valid_other`: casefolded id -> canonical id). Returns
    `{requested id: [{id, begruendung}]}`, the requested ids the model did not answer, and
    the number of discarded (invented or unknown) ids. `labels` (id -> readable label) lets
    a block name a requested GS++ control by the label shown in the prompt.
    """
    answered: Dict[str, List[Dict[str, str]]] = {}
    wanted = {(labels or {}).get(r, r).casefold(): r for r in requested}
    wanted.update({r.casefold(): r for r in requested})
    discarded = 0
    for block in (response or {}).get("ergebnisse") or []:
        if not isinstance(block, dict):
            continue
        rid = wanted.get(str(block.get(id_key, "")).strip().casefold())
        if rid is None or rid in answered:
            continue
        hits: List[Dict[str, str]] = []
        seen: set[str] = set()
        for hit in block.get("treffer") or []:
            canonical = valid_other.get(str((hit or {}).get("id", "")).strip().casefold())
            if canonical is None:
                discarded += 1
                continue
            if canonical in seen:
                continue
            seen.add(canonical)
            hits.append({"id": canonical, "begruendung": str(hit.get("begruendung", "")).strip()})
        answered[rid] = hits[:MAX_CANDIDATES_PER_UNIT]
    missing = [r for r in requested if r not in answered]
    return answered, missing, discarded


def merge_candidates(
    gpp_records: Sequence[Dict[str, Any]], target_records: Sequence[Dict[str, Any]],
    gpp_ids: Sequence[str], target_ids: Sequence[str],
) -> Dict[str, List[Dict[str, Any]]]:
    """Deduplicated pairs per GS++ control with their matching direction, in catalog order."""
    pairs: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for record in gpp_records:
        for gpp_id, hits in record["treffer"].items():
            for hit in hits:
                pair = pairs.setdefault((gpp_id, hit["id"]), {"dirs": set(), "notes": []})
                pair["dirs"].add("gpp-seitig")
                pair["notes"].append(hit["begruendung"])
    for record in target_records:
        for target_id, hits in record["treffer"].items():
            for hit in hits:
                pair = pairs.setdefault((hit["id"], target_id), {"dirs": set(), "notes": []})
                pair["dirs"].add("ziel-seitig")
                pair["notes"].append(hit["begruendung"])
    gpp_set, order = set(gpp_ids), {t: i for i, t in enumerate(target_ids)}
    merged: Dict[str, List[Dict[str, Any]]] = {}
    for (gpp_id, target_id), pair in pairs.items():
        if gpp_id not in gpp_set or target_id not in order:
            continue  # belt and braces: the per-response filter already guarantees this
        merged.setdefault(gpp_id, []).append({
            "target_id": target_id,
            "direction": "beide" if len(pair["dirs"]) == 2 else next(iter(pair["dirs"])),
            "maker_notes": [n for n in pair["notes"] if n],
        })
    for gpp_id in merged:
        merged[gpp_id].sort(key=lambda p: order[p["target_id"]])
    return {gpp_id: merged[gpp_id] for gpp_id in gpp_ids if gpp_id in merged}


# ── the stage ─────────────────────────────────────────────────────────────────────────────

@dataclass
class RunResult:
    target: str
    run_dir: Path
    output_path: Optional[Path]
    complete: bool
    published: bool
    counts: Dict[str, int] = field(default_factory=dict)
    api_calls: int = 0
    estimate: Dict[str, Any] = field(default_factory=dict)


class IncompleteRunError(RuntimeError):
    """Units failed; nothing was published. Start the same command again to resume."""


def load_targets(target_key: str, settings: Any) -> Tuple[List[TargetControl], str, Optional[str], List[str]]:
    """Returns targets, corpus hash for the run directory, catalog file hash for the export, ISO texts."""
    if target_key == "c5":
        targets, sha = load_c5_2026_targets()
        return targets, targets_sha256(targets), sha, []
    if target_key == "enisa-nis2":
        targets, sha = load_enisa_nis2_targets()
        return targets, targets_sha256(targets), sha, []
    if target_key == "iso27001":
        targets, _sha_file, texts = load_iso27001_2022_targets(settings.iso27001_local_corpus_path)
        return targets, targets_sha256(targets), None, texts
    raise ValueError(f"unbekannter Zielstandard {target_key!r} — erlaubt: {', '.join(TARGET_KEYS)}")


def target_href(target_key: str, allow_unpinned: bool = False) -> str:
    if target_key == "iso27001":
        return ISO_TARGET_HREF
    commit = STANDARD_CATALOG_PIN_COMMITS.get(target_key)
    if not commit and allow_unpinned:
        # Smoke runs (--limit) never publish; their export may point at the work-tree file.
        return {"c5": "../kataloge/c5-2026-oscal-catalog.json",
                "enisa-nis2": "../kataloge/enisa-nis2-2024-2690-oscal-catalog.json"}[target_key]
    if not commit:
        raise ValueError(
            f"Kein Commit-Pin für den Zielkatalog '{target_key}' (constants.STANDARD_CATALOG_PIN_COMMITS): "
            "Katalog erst committen und den Commit dort eintragen — veröffentlicht wird nur mit Pin."
        )
    filename = {"c5": "c5-2026-oscal-catalog.json", "enisa-nis2": "enisa-nis2-2024-2690-oscal-catalog.json"}[target_key]
    return f"{_SELF_RAW}/{commit}/kataloge/{filename}"


async def run_target_mapping(
    target_key: str,
    *,
    gpp: Dict[str, Dict[str, str]],
    targets: Sequence[TargetControl],
    target_corpus_sha: str,
    settings: Any = app_config,
    client_factory: Optional[Callable[[], Any]] = None,
    limit: Optional[int] = None,
    fresh: bool = False,
    version_date: Optional[str] = None,
    work_dir: Optional[Path] = None,
    output_path: Optional[Path] = None,
    gpp_sha256: str = GPP_CATALOG_PIN_SHA256,
    target_file_sha256: Optional[str] = None,
    iso_corpus_texts: Optional[List[str]] = None,
    href: Optional[str] = None,
    check_mode: str = "full",
    soft_scope: Any = None,
) -> RunResult:
    """Runs the three passes for one target standard and writes the OSCAL export.

    Pure with respect to its inputs: catalogs, client and paths come in as arguments, so the
    tests drive it offline with a scripted client.
    """
    spec: MappingTargetSpec = STANDARD_SPECS[target_key]
    version_date = version_date or datetime.date.today().isoformat()
    targets = list(targets)
    by_target = {t.id: t for t in targets}
    prompts = system_prompts(target_key, gpp, targets)
    estimate = estimate_mapping_cost(target_key, gpp, targets, settings, prompts)

    spec_hash, spec_doc = compute_spec_hash(target_key, gpp_sha256, target_corpus_sha, settings)
    run_dir = prepare_run_dir(Path(work_dir or settings.work_dir), target_key, spec_hash, spec_doc, fresh)
    stores = {name: UnitStore(run_dir / f"{name}.jsonl")
              for name in ("maker_gpp", "maker_target", "checker", "relations")}
    logger.info(f"[{target_key}] Laufverzeichnis {run_dir} — bereits erledigt: "
                + ", ".join(f"{n}={len(s.done)}" for n, s in stores.items()))

    gpp_ids = list(gpp)[:limit] if limit else list(gpp)
    target_ids = [t.id for t in targets][:limit] if limit else [t.id for t in targets]
    valid_targets = {t.id.casefold(): t.id for t in targets}
    # GS++ controls are shown by readable label (`GC.1.1`; ids are `_<uuid>` since SdT 6d4a2b8).
    gpp_labels = {cid: c.get("label") or cid for cid, c in gpp.items()}
    valid_gpp = {label.casefold(): cid for cid, label in gpp_labels.items()}
    valid_gpp.update({cid.casefold(): cid for cid in gpp})
    leak_index = build_leak_index(iso_corpus_texts or []) if spec.check_iso_leak else set()
    if spec.check_iso_leak and not leak_index:
        logger.info(f"[{target_key}] kein lokaler Normtext: Zielkorpus sind die eigenen Beschreibungen, "
                    "der Leak-Guard hat nichts zu vergleichen.")

    client_box: List[Any] = []
    calls = {"n": 0}
    failures: List[str] = []

    def client() -> Any:
        if not client_box:
            client_box.append(client_factory() if client_factory else AiClient(settings))
        return client_box[0]

    async def ask(prompt: str, schema: Dict[str, Any], label: str, system: str, role: str) -> Any:
        calls["n"] += 1
        return await client().generate_validated_json_response(
            prompt, schema, f"{target_key}-{label}", system_instruction=system, role=role,
        )

    async def guarded(name: str, unit: str, work: Callable[[], Awaitable[None]]) -> None:
        try:
            await work()
        except Exception as e:  # noqa: BLE001 — recorded, reported at the end, unit stays open
            failures.append(f"{name}:{unit}")
            logger.error(f"[{target_key}] {name} {unit} fehlgeschlagen: {type(e).__name__}: {e}")

    pool = settings.max_concurrent_ai_requests

    # --- Pass 1a: worker, GS++ side ----------------------------------------------------
    batches_a = [(b, _unit_key("gpp", b)) for b in _chunks(gpp_ids, STANDARD_MAPPING_BATCH_SIZE)]

    async def maker_gpp(item: Tuple[List[str], str]) -> None:
        batch, key = item

        async def work() -> None:
            prompt = (f"Ordne die folgenden {len(batch)} GS++-Controls zu.\n\n"
                      + batch_controls_block([(cid, gpp[cid]) for cid in batch]))
            response = await ask(prompt, MAKER_GPP_SCHEMA, f"1a-{batch[0]}..{batch[-1]}", prompts["maker_gpp"], "worker")
            answered, missing, discarded = filter_maker_response(response, "control_id", batch, valid_targets,
                                                                 gpp_labels)
            if missing:
                raise ValueError(f"Antwort ohne Ergebnis für {missing}")
            await stores["maker_gpp"].put(key, {"ids": batch, "treffer": answered, "verworfene_ids": discarded,
                                                "raw": response})

        await guarded("maker_gpp", f"{batch[0]}..{batch[-1]}", work)

    pending = [b for b in batches_a if b[1] not in stores["maker_gpp"].done]
    logger.info(f"[{target_key}] Pass 1a (worker, gpp-seitig): {len(pending)} von {len(batches_a)} Batches offen.")
    await run_pool(pending, maker_gpp, pool)

    # --- Pass 1b: worker, target side --------------------------------------------------
    batches_b = [(b, _unit_key("ziel", b)) for b in _chunks(target_ids, STANDARD_MAPPING_BATCH_SIZE)]

    async def maker_target(item: Tuple[List[str], str]) -> None:
        batch, key = item

        async def work() -> None:
            prompt = (f"Ordne die folgenden {len(batch)} Ziel-Kriterien zu.\n\n"
                      + "\n\n".join(target_block(by_target[t]) for t in batch))
            response = await ask(prompt, MAKER_TARGET_SCHEMA, f"1b-{batch[0]}..{batch[-1]}", prompts["maker_target"], "worker")
            answered, missing, discarded = filter_maker_response(response, "ziel_id", batch, valid_gpp)
            if missing:
                raise ValueError(f"Antwort ohne Ergebnis für {missing}")
            await stores["maker_target"].put(key, {"ids": batch, "treffer": answered, "verworfene_ids": discarded,
                                                   "raw": response})

        await guarded("maker_target", f"{batch[0]}..{batch[-1]}", work)

    pending = [b for b in batches_b if b[1] not in stores["maker_target"].done]
    logger.info(f"[{target_key}] Pass 1b (worker, ziel-seitig): {len(pending)} von {len(batches_b)} Batches offen.")
    await run_pool(pending, maker_target, pool)

    def finish(complete: bool, published: bool, out: Optional[Path], counts: Dict[str, int]) -> RunResult:
        result = RunResult(target_key, run_dir, out, complete, published, counts, calls["n"], estimate)
        report = {"target": target_key, "version_date": version_date, "limit": limit, "complete": complete,
                  "published": published, "output": str(out) if out else None, "counts": counts,
                  "api_calls_this_run": calls["n"], "open_units": failures,
                  "usage_this_run": client_box[0].usage_report(f"{target_key}") if client_box
                  and hasattr(client_box[0], "usage_report") else {}}
        _write_json(run_dir / "run_report.json", report)
        return result

    if failures:
        logger.error(f"[{target_key}] {len(failures)} Maker-Einheiten offen — Checker startet erst nach vollständigem Maker.")
        raise IncompleteRunError(f"{target_key}: {len(failures)} Einheiten offen ({failures[:5]} ...); erneut starten.")

    candidates = merge_candidates(
        [stores["maker_gpp"].done[k] for _, k in batches_a],
        [stores["maker_target"].done[k] for _, k in batches_b],
        list(gpp), [t.id for t in targets],
    )
    n_candidates = sum(len(v) for v in candidates.values())
    n_discarded = sum(r.get("verworfene_ids", 0) for s in ("maker_gpp", "maker_target")
                      for r in stores[s].done.values())
    logger.info(f"[{target_key}] Merge: {n_candidates} Kandidatenpaare für {len(candidates)} GS++-Controls "
                f"({n_discarded} nicht existente IDs verworfen).")

    # --- Pass 2: judge, checker per GS++ control ---------------------------------------
    check_units: List[Tuple[str, List[Dict[str, Any]], str]] = []
    for gpp_id, cands in candidates.items():
        for chunk in _chunks(cands, STANDARD_MAPPING_CHECK_CHUNK):
            check_units.append((gpp_id, chunk, _unit_key("check", gpp_id, [c["target_id"] for c in chunk])))

    if check_mode != "full":
        # --- "none": maker candidates as they are. "quick": one cheap worker pass that gives
        # verdict and relation together. Verdicts an earlier (aborted) judge run already paid
        # for are used in both modes: rejected and doubtful pairs stay out, confirmed ones stay in.
        known: Dict[Tuple[str, str], str] = {}
        for gpp_id, _chunk, key in check_units:
            for verdict in (stores["checker"].done.get(key) or {}).get("urteile", []):
                known[(gpp_id, verdict["target_id"])] = verdict["urteil"]
        tally_u: Dict[str, int] = {}

        def count(name: str) -> None:
            tally_u[name] = tally_u.get(name, 0) + 1

        eligible: List[Tuple[str, Dict[str, Any]]] = []
        for gpp_id, cands in candidates.items():
            for cand in cands:
                verdict = known.get((gpp_id, cand["target_id"]))
                if not cand["maker_notes"]:
                    count("ohne_begruendung")
                elif verdict in ("abgelehnt", "unsicher"):
                    count(f"judge_{verdict}")
                elif verdict is None and cand["direction"] == "ziel-seitig":
                    # Measured on the judged part of the C5 and NIS2 runs: the judge confirmed about
                    # 70 % of the pairs found from both sides, 30 % of the GS++-side-only ones and
                    # 10 % of the target-side-only ones. The last group is left out unless confirmed.
                    count("nur_zielseitig_ausgelassen")
                else:
                    eligible.append((gpp_id, cand))

        async def pair_check(name: str, version: str, system: str, thinking: str,
                             items: List[Tuple[str, Dict[str, Any]]]) -> Dict[Tuple[str, str], Dict[str, Any]]:
            """One cheap worker pass over (control, candidate) pairs: verdict and relation together."""
            store = UnitStore(run_dir / f"{name}.jsonl")
            groups: List[List[Tuple[str, Dict[str, Any]]]] = [[]]
            for gpp_id, cand in items:  # whole controls per call, about QUICK_CHECK_PAIRS pairs
                if len(groups[-1]) >= QUICK_CHECK_PAIRS and groups[-1][-1][0] != gpp_id:
                    groups.append([])
                groups[-1].append((gpp_id, cand))
            # key prefix "quick" (not the store name) is what the published runs were written with
            prefix = "quick" if name == "quick_check" else name
            units = [(g, _unit_key(prefix, version, [(c, x["target_id"]) for c, x in g])) for g in groups if g]

            async def one(item: Tuple[List[Tuple[str, Dict[str, Any]]], str]) -> None:
                group, key = item

                async def work() -> None:
                    parts: List[str] = []
                    last = None
                    for n, (gpp_id, cand) in enumerate(group, start=1):
                        if gpp_id != last:
                            parts.append("=== " + control_block(gpp_id, gpp[gpp_id]))
                            last = gpp_id
                        target = by_target[cand["target_id"]]
                        parts.append(f"[K{n}] zu {gpp_labels[gpp_id]}: {target.display_id} | {target.label}\n"
                                     f"{_clip(target.statement, QUICK_STATEMENT_CHARS)}")
                    calls["n"] += 1
                    response = await client().generate_validated_json_response(
                        "\n\n".join(parts), QUICK_CHECK_SCHEMA,
                        f"{target_key}-{name[0]}-{group[0][0]}-n{len(group)}",
                        system_instruction=system, role="worker", thinking=thinking,
                    )
                    rows = _numbered(response, "urteile", len(group))
                    await store.put(key, {"urteile": [
                        {"control_id": gpp_id, "target_id": cand["target_id"], "urteil": row.get("urteil"),
                         "relationship": row.get("relationship"), "begruendung": str(row.get("begruendung", "")).strip()}
                        for (gpp_id, cand), row in zip(group, rows)]})

                await guarded(name, f"{group[0][0]}..{group[-1][0]}", work)

            pending = [u for u in units if u[1] not in store.done]
            logger.info(f"[{target_key}] {name} (worker, thinking {thinking}): {len(pending)} von "
                        f"{len(units)} Einheiten offen, {len(items)} Paare.")
            await run_pool(pending, one, pool)
            if failures:
                finish(False, False, None, {})
                raise IncompleteRunError(f"{target_key}: {len(failures)} Einheiten in {name} offen; erneut starten.")
            return {(row["control_id"], row["target_id"]): row
                    for _group, key in units for row in store.done[key]["urteile"]}

        iso_regel = ISO_RULE_RELATION if target_key == "iso27001" else ""
        quick: Dict[Tuple[str, str], Dict[str, Any]] = {}
        if check_mode == "quick":
            quick = await pair_check("quick_check", QUICK_CHECK_VERSION, QUICK_CHECK_SYSTEM.format(
                ziel=TARGET_NAMES[target_key], iso_regel=iso_regel), "low", eligible)

        pairs_u: List[Dict[str, Any]] = []
        for gpp_id, cand in eligible:
            judged = known.get((gpp_id, cand["target_id"]))  # "bestaetigt" or None here
            row = quick.get((gpp_id, cand["target_id"]))
            relationship, remark, status = "intersects-with", cand["maker_notes"][0], judged or "ungeprueft"
            if row is not None:
                accepted = row["urteil"] == "bestaetigt" and row["relationship"] in RELATIONSHIPS
                if not accepted and not judged:
                    count("schnellpruefung_abgelehnt")
                    continue
                status = "bestaetigt"
                if accepted:
                    relationship, remark = row["relationship"], row["begruendung"] or remark
            if spec.check_iso_leak and leak_index and find_verbatim_leak(remark, leak_index):
                count("leak_guard_zurueckgehalten")
                continue
            count(f"veroeffentlicht_{status}")
            target = by_target[cand["target_id"]]
            pairs_u.append({"gpp_id": gpp_id, "target_id": target.id, "label": target.label,
                            "section": target.section, "relationship": relationship,
                            "direction": cand["direction"], "begruendung": remark, "check_status": status})
        # --- soft pass (--soft): partial matches for the controls in scope ------------------
        if soft_scope is not None and check_mode == "quick":
            by_label = {label: cid for cid, label in gpp_labels.items()}
            scope = set(gpp) if soft_scope == "all" else {
                by_label.get(c, c) for c in soft_scope if by_label.get(c, c) in gpp}
            published = {(p["gpp_id"], p["target_id"]) for p in pairs_u}
            # 1. candidate search once more for scope controls that have no candidate at all
            store_m = UnitStore(run_dir / "soft_maker.jsonl")
            empty = [c for c in gpp if c in scope and c not in candidates]
            units_m = [(b, _unit_key("softmaker", SOFT_VERSION, b)) for b in _chunks(empty, STANDARD_MAPPING_BATCH_SIZE)]

            async def soft_maker(item: Tuple[List[str], str]) -> None:
                batch, key = item

                async def work() -> None:
                    prompt = (SOFT_MAKER_HINT + f"\n\nOrdne die folgenden {len(batch)} GS++-Controls zu.\n\n"
                              + batch_controls_block([(cid, gpp[cid]) for cid in batch]))
                    response = await ask(prompt, MAKER_GPP_SCHEMA, f"s1-{batch[0]}..{batch[-1]}", prompts["maker_gpp"], "worker")
                    answered, missing, _discarded = filter_maker_response(response, "control_id", batch,
                                                                          valid_targets, gpp_labels)
                    if missing:
                        raise ValueError(f"Antwort ohne Ergebnis für {missing}")
                    await store_m.put(key, {"ids": batch, "treffer": answered})

                await guarded("soft_maker", f"{batch[0]}..{batch[-1]}", work)

            pending_m = [u for u in units_m if u[1] not in store_m.done]
            logger.info(f"[{target_key}] weiche Kandidatensuche: {len(pending_m)} von {len(units_m)} Batches offen "
                        f"({len(empty)} Controls ohne Kandidaten).")
            await run_pool(pending_m, soft_maker, pool)
            if failures:
                finish(False, False, None, {})
                raise IncompleteRunError(f"{target_key}: {len(failures)} Einheiten der weichen Suche offen; erneut starten.")
            extra = merge_candidates([store_m.done[k] for _, k in units_m], [], list(gpp), [t.id for t in targets])
            # 2. soft verdict for everything in scope that is not published yet
            soft_items: List[Tuple[str, Dict[str, Any]]] = []
            for gpp_id in gpp:
                if gpp_id in scope:
                    for cand in candidates.get(gpp_id, []) + extra.get(gpp_id, []):
                        if (gpp_id, cand["target_id"]) not in published:
                            soft_items.append((gpp_id, cand))
            soft = await pair_check("soft_check", SOFT_VERSION, SOFT_CHECK_SYSTEM.format(
                ziel=TARGET_NAMES[target_key], iso_regel=iso_regel), "low", soft_items)
            for gpp_id, cand in soft_items:
                row = soft[(gpp_id, cand["target_id"])]
                remark = row["begruendung"] or (cand["maker_notes"][0] if cand["maker_notes"] else "")
                if row["urteil"] != "bestaetigt" or not remark:
                    count("weich_abgelehnt")
                    continue
                if spec.check_iso_leak and leak_index and find_verbatim_leak(remark, leak_index):
                    count("leak_guard_zurueckgehalten")
                    continue
                count("veroeffentlicht_teilweise")
                target = by_target[cand["target_id"]]
                pairs_u.append({
                    "gpp_id": gpp_id, "target_id": target.id, "label": target.label, "section": target.section,
                    "relationship": row["relationship"] if row["relationship"] in RELATIONSHIPS else "intersects-with",
                    "direction": cand["direction"], "begruendung": remark, "check_status": "teilweise"})
            order_g = {cid: n for n, cid in enumerate(gpp)}
            order_t = {t.id: n for n, t in enumerate(targets)}
            pairs_u.sort(key=lambda p: (order_g[p["gpp_id"]], order_t[p["target_id"]]))
        ziel = spec.description.split(" zu ", 1)[1].split(". Bidirektionale", 1)[0]
        description = (QUICK_DESCRIPTION if check_mode == "quick" else UNCHECKED_DESCRIPTION).format(ziel=ziel)
        if any(p["check_status"] == "teilweise" for p in pairs_u):
            description += SOFT_DESCRIPTION
        if target_key == "iso27001":
            description += (" Enthält keinen Normwortlaut: Labels sind eigene deutsche Themenbezeichnungen; die "
                            "Annex-A-Controls entsprechen den Controls 5.1–8.34 von ISO/IEC 27002:2022.")
            if not leak_index:
                description += (" Verglichen wurde auf ISO-Seite gegen eigene Kurzbeschreibungen der Klauseln "
                                "und Controls, nicht gegen den Normtext.")
        document = to_standard_mapping_collection(
            dataclasses.replace(spec, description=description), pairs_u,
            version_date=version_date, target_href=href or target_href(target_key, allow_unpinned=bool(limit)),
            source_sha256=gpp_sha256, target_sha256=target_file_sha256,
        )
        out = (run_dir / f"smoke_export_limit{limit}.json" if limit
               else Path(output_path) if output_path else Path(SDT_HELPER_OUTPUT_DIR) / spec.output_filename)
        out.parent.mkdir(parents=True, exist_ok=True)
        _write_json(out, document)
        counts = {
            "gpp_controls": len(gpp_ids), "target_controls": len(target_ids), "kandidatenpaare": n_candidates,
            "verworfene_ids": n_discarded, **dict(sorted(tally_u.items())),
            "veroeffentlicht": len(pairs_u), "pruefung": check_mode,
            "gpp_controls_mit_mapping": len({p["gpp_id"] for p in pairs_u}),
            "ziel_kriterien_mit_mapping": len({p["target_id"] for p in pairs_u}),
        }
        logger.info(f"[{target_key}] fertig (Prüfung: {check_mode}): {counts} -> {out}")
        return finish(True, not limit, out, counts)

    async def check(item: Tuple[str, List[Dict[str, Any]], str]) -> None:
        gpp_id, chunk, key = item

        async def work() -> None:
            blocks = []
            for n, cand in enumerate(chunk, start=1):
                notes = " / ".join(cand["maker_notes"]) or "(keine)"
                blocks.append(f"[K{n}] {target_block(by_target[cand['target_id']])[4:]}\n"
                              f"Vorschlag ({cand['direction']}), Begründung des Vorschlagenden: {notes}")
            prompt = (control_block(gpp_id, gpp[gpp_id])
                      + f"\n\nKandidaten ({len(chunk)}):\n\n" + "\n\n".join(blocks))
            response = await ask(prompt, CHECKER_SCHEMA, f"2-{gpp_id}-n{len(chunk)}", prompts["checker"], "judge")
            verdicts = _numbered(response, "urteile", len(chunk))
            await stores["checker"].put(key, {"control_id": gpp_id, "urteile": [
                {"target_id": cand["target_id"], "direction": cand["direction"], "urteil": v["urteil"],
                 "pruefnotiz": str(v.get("pruefnotiz", "")).strip()}
                for cand, v in zip(chunk, verdicts)
            ]})

        await guarded("checker", gpp_id, work)

    pending_c = [u for u in check_units if u[2] not in stores["checker"].done]
    logger.info(f"[{target_key}] Pass 2 (judge, Checker): {len(pending_c)} von {len(check_units)} Einheiten offen.")
    await run_pool(pending_c, check, pool)
    if failures:
        raise IncompleteRunError(f"{target_key}: {len(failures)} Checker-Einheiten offen ({failures[:5]} ...); erneut starten.")

    confirmed: Dict[str, List[Dict[str, Any]]] = {}
    review: List[Dict[str, Any]] = []
    tally = {v: 0 for v in VERDICTS}
    for gpp_id, _chunk, key in check_units:
        for verdict in stores["checker"].done[key]["urteile"]:
            if verdict["urteil"] not in VERDICTS:
                raise ValueError(f"checker.jsonl: unbekanntes Urteil {verdict['urteil']!r} bei {gpp_id}")
            tally[verdict["urteil"]] += 1
            if verdict["urteil"] == "bestaetigt":
                confirmed.setdefault(gpp_id, []).append(verdict)
            elif verdict["urteil"] == "unsicher":
                review.append(_review_row(gpp_id, gpp, by_target, verdict, "Checker-Urteil unsicher"))

    # --- Pass 3: judge, relations per GS++ control (family) ----------------------------
    relation_units = [(gpp_id, items, _unit_key("rel", gpp_id, [i["target_id"] for i in items]))
                      for gpp_id, items in confirmed.items()]

    async def relate(item: Tuple[str, List[Dict[str, Any]], str]) -> None:
        gpp_id, items, key = item

        async def work() -> None:
            blocks = [f"[P{n}] {target_block(by_target[i['target_id']])[4:]}\nPrüfnotiz des Checkers: {i['pruefnotiz'] or '(keine)'}"
                      for n, i in enumerate(items, start=1)]
            prompt = (control_block(gpp_id, gpp[gpp_id])
                      + f"\n\nBestätigte Ziel-Kriterien ({len(items)} Paare):\n\n" + "\n\n".join(blocks))
            rows: List[Dict[str, Any]] = []
            for attempt in (1, 2):
                response = await ask(prompt, RELATION_SCHEMA, f"3-{gpp_id}-n{len(items)}", prompts["relation"], "judge")
                rows = _numbered(response, "paare", len(items))
                leak = spec.check_iso_leak and any(find_verbatim_leak(r.get("begruendung", ""), leak_index) for r in rows)
                if not leak:
                    break
                logger.warning(f"[{target_key}] {gpp_id}: Begründung enthält Normwortlaut (Versuch {attempt}).")
            out = []
            for i, row in zip(items, rows):
                begruendung = str(row.get("begruendung", "")).strip()
                problem = None
                if row.get("relationship") not in RELATIONSHIPS:
                    problem = f"unzulässige Relation {row.get('relationship')!r}"
                elif not begruendung:
                    problem = "Begründung fehlt"
                elif spec.check_iso_leak and find_verbatim_leak(begruendung, leak_index):
                    problem = "Begründung enthält Normwortlaut (Leak-Guard)"
                    begruendung = ""  # the quote is not persisted either
                out.append({"target_id": i["target_id"], "direction": i["direction"],
                            "relationship": row.get("relationship"), "begruendung": begruendung,
                            "zurueckgehalten": problem})
            await stores["relations"].put(key, {"control_id": gpp_id, "paare": out})

        await guarded("relations", gpp_id, work)

    pending_r = [u for u in relation_units if u[2] not in stores["relations"].done]
    logger.info(f"[{target_key}] Pass 3 (judge, Relationen): {len(pending_r)} von {len(relation_units)} Einheiten offen.")
    await run_pool(pending_r, relate, pool)
    if failures:
        raise IncompleteRunError(f"{target_key}: {len(failures)} Relations-Einheiten offen ({failures[:5]} ...); erneut starten.")

    # --- deterministic export -----------------------------------------------------------
    pairs: List[Dict[str, Any]] = []
    for gpp_id, _items, key in relation_units:
        for row in stores["relations"].done[key]["paare"]:
            target = by_target[row["target_id"]]
            if row.get("zurueckgehalten") or row.get("relationship") not in RELATIONSHIPS:
                review.append(_review_row(gpp_id, gpp, by_target, row,
                                          row.get("zurueckgehalten") or "unzulässige Relation"))
                continue
            pairs.append({"gpp_id": gpp_id, "target_id": target.id, "label": target.label,
                          "section": target.section, "relationship": row["relationship"],
                          "direction": row["direction"], "begruendung": row["begruendung"]})
    order_gpp = {cid: i for i, cid in enumerate(gpp)}
    order_target = {t.id: i for i, t in enumerate(targets)}
    pairs.sort(key=lambda p: (order_gpp[p["gpp_id"]], order_target[p["target_id"]]))
    review.sort(key=lambda r: (order_gpp[r["gpp_id"]], order_target[r["target_id"]]))
    _write_json(run_dir / "unsicher_review.json", {
        "target": target_key, "hinweis": "Nicht veröffentlichte Paare zur manuellen Fachprüfung.", "paare": review,
    })

    if spec.check_iso_leak and leak_index:
        assert_no_verbatim_iso_leak(
            [(p["gpp_id"], f, p[k]) for p in pairs
             for f, k in (("remarks", "begruendung"), ("props.label", "label"), ("props.target-section", "section"))],
            iso_corpus_texts or [],
        )
    document = to_standard_mapping_collection(
        spec, pairs, version_date=version_date,
        target_href=href or target_href(target_key, allow_unpinned=bool(limit)),
        source_sha256=gpp_sha256, target_sha256=target_file_sha256,
    )
    if limit:
        out = run_dir / f"smoke_export_limit{limit}.json"
    else:
        out = Path(output_path) if output_path else Path(SDT_HELPER_OUTPUT_DIR) / spec.output_filename
    out.parent.mkdir(parents=True, exist_ok=True)
    _write_json(out, document)
    counts = {
        "gpp_controls": len(gpp_ids), "target_controls": len(target_ids), "kandidatenpaare": n_candidates,
        "verworfene_ids": n_discarded, **{f"urteil_{k}": v for k, v in tally.items()},
        "veroeffentlicht": len(pairs), "zur_fachpruefung": len(review),
        "gpp_controls_mit_mapping": len({p["gpp_id"] for p in pairs}),
        "ziel_kriterien_mit_mapping": len({p["target_id"] for p in pairs}),
    }
    logger.info(f"[{target_key}] fertig: {counts} -> {out}")
    return finish(True, not limit, out, counts)


def _numbered(response: Any, key: str, n: int) -> List[Dict[str, Any]]:
    """The response rows in item order; every number 1..n exactly once, else ValueError."""
    rows = (response or {}).get(key)
    if not isinstance(rows, list):
        raise ValueError(f"Antwort ohne Liste '{key}'")
    by_nr: Dict[int, Dict[str, Any]] = {}
    for row in rows:
        nr = row.get("nr") if isinstance(row, dict) else None
        if not isinstance(nr, int) or not 1 <= nr <= n or nr in by_nr:
            raise ValueError(f"Antwort adressiert die Einträge nicht eindeutig (nr={nr!r}, erwartet 1..{n})")
        by_nr[nr] = row
    if len(by_nr) != n:
        raise ValueError(f"Antwort deckt {len(by_nr)} von {n} Einträgen ab")
    return [by_nr[i] for i in range(1, n + 1)]


def _review_row(gpp_id: str, gpp: Dict[str, Dict[str, str]], by_target: Dict[str, TargetControl],
                row: Dict[str, Any], grund: str) -> Dict[str, Any]:
    target = by_target[row["target_id"]]
    return {
        "gpp_id": gpp_id, "gpp_titel": gpp[gpp_id].get("title", ""), "target_id": target.id,
        "target_label": target.label, "direction": row.get("direction"), "grund": grund,
        "pruefnotiz": row.get("pruefnotiz", ""), "relationship": row.get("relationship"),
        "begruendung": row.get("begruendung", ""),
    }


async def run_stage_standard_mapping(
    target: str = "all", *, limit: Optional[int] = None, fresh: bool = False, version_date: Optional[str] = None,
    check_mode: str = "full",
    soft_scope: Any = None,
) -> List[RunResult]:
    """CLI entry: `--stage stage_standard_mapping --target {iso27001,c5,enisa-nis2,all}`."""
    keys = list(TARGET_KEYS) if target == "all" else [target]
    catalog = load_json_file(GPP_KOMPENDIUM_JSON_PATH, expected_sha256=GPP_CATALOG_PIN_SHA256)
    if not catalog:
        raise RuntimeError("GS++-Anwenderkatalog konnte nicht geladen oder nicht verifiziert werden.")
    gpp = build_gpp_match_contexts(catalog)
    logger.info(f"GS++-Anwenderkatalog: {len(gpp)} Controls.")
    results: List[RunResult] = []
    open_targets: List[str] = []
    for key in keys:
        try:
            targets, corpus_sha, file_sha, iso_texts = load_targets(key, app_config)
        except FileNotFoundError as e:
            if target == "all" and key == "iso27001":
                logger.warning(f"[iso27001] übersprungen: {e}")
                continue
            raise
        logger.info(f"[{key}] {len(targets)} Ziel-Kriterien geladen.")
        try:
            results.append(await run_target_mapping(
                key, gpp=gpp, targets=targets, target_corpus_sha=corpus_sha, limit=limit, fresh=fresh,
                version_date=version_date, target_file_sha256=file_sha, iso_corpus_texts=iso_texts,
                check_mode=check_mode, soft_scope=soft_scope,
            ))
        except IncompleteRunError as e:
            logger.error(str(e))
            open_targets.append(key)
    if open_targets:
        raise IncompleteRunError(
            f"Unvollständig: {', '.join(open_targets)}. Nichts davon wurde veröffentlicht; denselben "
            "Befehl erneut starten setzt bei den offenen Einheiten fort."
        )
    return results


__all__ = [
    "run_stage_standard_mapping", "run_target_mapping", "estimate_mapping_cost", "filter_maker_response",
    "merge_candidates", "compute_spec_hash", "UnitStore", "IncompleteRunError", "RunResult",
    "C5_CATALOG_SHA256", "ENISA_NIS2_CATALOG_SHA256",
]
