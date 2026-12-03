"""
Canonical unit list of ISO/IEC 27001:2022 (clauses 4-10 and Annex A / ISO/IEC 27002:2022)
plus the copyright firewall around it.

What is in the repository: the 123 unit IDs and, per unit, a short German topic written by
this project (`thema_de`). What is never in the repository: any wording of the standards.
The licensee's text lives only in the gitignored local corpus
(`Settings.iso27001_local_corpus_path`), is put into prompts at run time and is never
persisted to an output.

ID scheme (collision-free by construction):
  - clauses 4-10:  `4.1` ... `10.2`            (30 IDs, section `clause`)
  - Annex A:       `A.5.1` ... `A.8.34`        (93 IDs, section `annex-a`, ALWAYS with `A.`)
Without the prefix `5.1`-`5.3`, `6.2`, `6.3`, `7.1`-`7.4` and `8.1`-`8.3` would name two
different units. `normalize_iso_id` therefore refuses a bare number that exists in both
parts unless the caller states the section.

Leak guard: `assert_no_verbatim_iso_leak` fails closed when any text about to be published
shares a run of >= 8 normalized words with the local corpus.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Dict, Iterable, List, Optional, Set, Tuple

SECTION_CLAUSE = "clause"
SECTION_ANNEX_A = "annex-a"
SECTIONS = (SECTION_CLAUSE, SECTION_ANNEX_A)

LEAK_WINDOW_WORDS = 8

# (id, thema_de) — topics are this project's own neutral wording, not the standards' titles.
_CLAUSES: Tuple[Tuple[str, str], ...] = (
    ("4.1", "Kontext der Organisation"),
    ("4.2", "Erwartungen interessierter Parteien"),
    ("4.3", "Geltungsbereich des ISMS"),
    ("4.4", "Aufbau und Betrieb des ISMS"),
    ("5.1", "Führung und Verpflichtung der Leitung"),
    ("5.2", "Informationssicherheitsleitlinie"),
    ("5.3", "Rollen, Verantwortung und Befugnisse"),
    ("6.1.1", "Umgang mit Risiken und Chancen"),
    ("6.1.2", "Informationssicherheits-Risikobeurteilung"),
    ("6.1.3", "Informationssicherheits-Risikobehandlung"),
    ("6.2", "Sicherheitsziele und deren Planung"),
    ("6.3", "Planung von ISMS-Änderungen"),
    ("7.1", "Ressourcen für das ISMS"),
    ("7.2", "Kompetenz des Personals"),
    ("7.3", "Sicherheitsbewusstsein"),
    ("7.4", "Interne und externe Kommunikation"),
    ("7.5.1", "Umfang dokumentierter Information"),
    ("7.5.2", "Dokumente erstellen und aktualisieren"),
    ("7.5.3", "Lenkung dokumentierter Information"),
    ("8.1", "Betriebliche Planung und Steuerung"),
    ("8.2", "Durchführung der Risikobeurteilung"),
    ("8.3", "Umsetzung der Risikobehandlung"),
    ("9.1", "Überwachung, Messung und Bewertung"),
    ("9.2.1", "Zweck des internen Audits"),
    ("9.2.2", "Internes Auditprogramm"),
    ("9.3.1", "Durchführung der Managementbewertung"),
    ("9.3.2", "Eingaben der Managementbewertung"),
    ("9.3.3", "Ergebnisse der Managementbewertung"),
    ("10.1", "Fortlaufende Verbesserung"),
    ("10.2", "Nichtkonformität und Korrekturmaßnahmen"),
)

_ANNEX_A: Tuple[Tuple[str, str], ...] = (
    ("A.5.1", "Richtlinien zur Informationssicherheit"),
    ("A.5.2", "Sicherheitsrollen und Verantwortlichkeiten"),
    ("A.5.3", "Aufgabentrennung"),
    ("A.5.4", "Verantwortung der Leitung"),
    ("A.5.5", "Kontakt zu Behörden"),
    ("A.5.6", "Kontakt zu Fachgruppen"),
    ("A.5.7", "Bedrohungsinformationen"),
    ("A.5.8", "Informationssicherheit in Projekten"),
    ("A.5.9", "Inventar der Informationen und Werte"),
    ("A.5.10", "Zulässige Nutzung von Werten"),
    ("A.5.11", "Rückgabe von Werten"),
    ("A.5.12", "Klassifizierung von Informationen"),
    ("A.5.13", "Kennzeichnung von Informationen"),
    ("A.5.14", "Informationsübertragung"),
    ("A.5.15", "Zugangssteuerung"),
    ("A.5.16", "Identitätsverwaltung"),
    ("A.5.17", "Authentisierungsinformationen"),
    ("A.5.18", "Zugangsrechte"),
    ("A.5.19", "Sicherheit in Lieferantenbeziehungen"),
    ("A.5.20", "Sicherheit in Lieferantenvereinbarungen"),
    ("A.5.21", "Sicherheit der IKT-Lieferkette"),
    ("A.5.22", "Überwachung und Änderung von Lieferantenleistungen"),
    ("A.5.23", "Sicherheit bei Cloud-Diensten"),
    ("A.5.24", "Planung des Vorfallmanagements"),
    ("A.5.25", "Bewertung von Sicherheitsereignissen"),
    ("A.5.26", "Reaktion auf Sicherheitsvorfälle"),
    ("A.5.27", "Lernen aus Sicherheitsvorfällen"),
    ("A.5.28", "Sammlung von Beweismitteln"),
    ("A.5.29", "Informationssicherheit bei Störungen"),
    ("A.5.30", "IKT-Bereitschaft für Geschäftskontinuität"),
    ("A.5.31", "Rechtliche und vertragliche Anforderungen"),
    ("A.5.32", "Geistige Eigentumsrechte"),
    ("A.5.33", "Schutz von Aufzeichnungen"),
    ("A.5.34", "Datenschutz und personenbezogene Daten"),
    ("A.5.35", "Unabhängige Überprüfung der Informationssicherheit"),
    ("A.5.36", "Einhaltung von Richtlinien und Regeln"),
    ("A.5.37", "Dokumentierte Betriebsabläufe"),
    ("A.6.1", "Sicherheitsüberprüfung von Personal"),
    ("A.6.2", "Beschäftigungsbedingungen"),
    ("A.6.3", "Sensibilisierung und Schulung"),
    ("A.6.4", "Maßregelungsprozess"),
    ("A.6.5", "Pflichten nach Beschäftigungsende"),
    ("A.6.6", "Vertraulichkeitsvereinbarungen"),
    ("A.6.7", "Telearbeit"),
    ("A.6.8", "Meldung von Sicherheitsereignissen"),
    ("A.7.1", "Physische Sicherheitsperimeter"),
    ("A.7.2", "Physischer Zutritt"),
    ("A.7.3", "Sicherung von Büros und Räumen"),
    ("A.7.4", "Physische Sicherheitsüberwachung"),
    ("A.7.5", "Schutz vor physischen Bedrohungen"),
    ("A.7.6", "Arbeiten in Sicherheitsbereichen"),
    ("A.7.7", "Aufgeräumter Arbeitsplatz und Bildschirmsperre"),
    ("A.7.8", "Platzierung und Schutz von Geräten"),
    ("A.7.9", "Sicherheit von Werten außerhalb des Standorts"),
    ("A.7.10", "Speichermedien"),
    ("A.7.11", "Versorgungseinrichtungen"),
    ("A.7.12", "Sicherheit der Verkabelung"),
    ("A.7.13", "Instandhaltung von Geräten"),
    ("A.7.14", "Sichere Entsorgung und Wiederverwendung"),
    ("A.8.1", "Endgeräte der Benutzer"),
    ("A.8.2", "Privilegierte Zugriffsrechte"),
    ("A.8.3", "Beschränkung des Informationszugriffs"),
    ("A.8.4", "Zugriff auf Quellcode"),
    ("A.8.5", "Sichere Authentisierung"),
    ("A.8.6", "Kapazitätssteuerung"),
    ("A.8.7", "Schutz vor Schadsoftware"),
    ("A.8.8", "Umgang mit technischen Schwachstellen"),
    ("A.8.9", "Konfigurationsmanagement"),
    ("A.8.10", "Löschung von Informationen"),
    ("A.8.11", "Datenmaskierung"),
    ("A.8.12", "Verhinderung von Datenabfluss"),
    ("A.8.13", "Datensicherung"),
    ("A.8.14", "Redundanz der Verarbeitungseinrichtungen"),
    ("A.8.15", "Protokollierung"),
    ("A.8.16", "Überwachung von Aktivitäten"),
    ("A.8.17", "Zeitsynchronisation"),
    ("A.8.18", "Privilegierte Hilfsprogramme"),
    ("A.8.19", "Softwareinstallation im Betrieb"),
    ("A.8.20", "Netzwerksicherheit"),
    ("A.8.21", "Sicherheit von Netzwerkdiensten"),
    ("A.8.22", "Trennung von Netzwerken"),
    ("A.8.23", "Webfilterung"),
    ("A.8.24", "Einsatz von Kryptografie"),
    ("A.8.25", "Sicherer Entwicklungslebenszyklus"),
    ("A.8.26", "Sicherheitsanforderungen an Anwendungen"),
    ("A.8.27", "Sichere Systemarchitektur"),
    ("A.8.28", "Sichere Programmierung"),
    ("A.8.29", "Sicherheitstests in Entwicklung und Abnahme"),
    ("A.8.30", "Ausgelagerte Entwicklung"),
    ("A.8.31", "Trennung von Entwicklung, Test und Produktion"),
    ("A.8.32", "Änderungssteuerung"),
    ("A.8.33", "Testdaten"),
    ("A.8.34", "Schutz bei Audit-Tests"),
)

_CLAUSE_GROUP_TITLES = {
    "4": "Kontext der Organisation", "5": "Führung", "6": "Planung", "7": "Unterstützung",
    "8": "Betrieb", "9": "Bewertung der Leistung", "10": "Verbesserung",
}
_ANNEX_GROUP_TITLES = {
    "5": "Organisatorische Maßnahmen", "6": "Personenbezogene Maßnahmen",
    "7": "Physische Maßnahmen", "8": "Technologische Maßnahmen",
}


def _unit(uid: str, thema: str, section: str) -> Dict[str, str]:
    if section == SECTION_CLAUSE:
        chapter = uid.split(".")[0]
        return {"id": uid, "thema_de": thema, "section": section, "display_id": f"Klausel {uid}",
                "group_id": f"clause-{chapter}", "group_title": _CLAUSE_GROUP_TITLES[chapter]}
    chapter = uid.split(".")[1]
    return {"id": uid, "thema_de": thema, "section": section, "display_id": uid,
            "group_id": f"annex-a-{chapter}", "group_title": _ANNEX_GROUP_TITLES[chapter]}


ISO27001_2022_UNITS: Tuple[Dict[str, str], ...] = tuple(
    [_unit(uid, thema, SECTION_CLAUSE) for uid, thema in _CLAUSES]
    + [_unit(uid, thema, SECTION_ANNEX_A) for uid, thema in _ANNEX_A]
)
UNITS_BY_ID: Dict[str, Dict[str, str]] = {u["id"]: u for u in ISO27001_2022_UNITS}
CLAUSE_IDS: Tuple[str, ...] = tuple(uid for uid, _ in _CLAUSES)
ANNEX_A_IDS: Tuple[str, ...] = tuple(uid for uid, _ in _ANNEX_A)

_BARE_ANNEX = {uid[2:] for uid in ANNEX_A_IDS}
_AMBIGUOUS_BARE = _BARE_ANNEX & set(CLAUSE_IDS)

_ID_CLEAN = re.compile(r"^(?:annex\s*a|anhang\s*a|a)?[\s.:\-]*([0-9]+(?:\.[0-9]+)+)\.?$", re.IGNORECASE)
_HAS_A = re.compile(r"^(?:annex\s*a|anhang\s*a|a)[\s.:\-]*[0-9]", re.IGNORECASE)


def normalize_iso_id(raw: str, section: Optional[str] = None) -> str:
    """Returns the canonical unit id (`6.1.2`, `A.5.1`) or raises ValueError.

    Accepted spellings: `A.5.1`, `A 5.1`, `A5.1`, `Annex A 5.1`, `Anhang A.5.1`, bare `5.1`.
    A bare number needs `section` (`clause` | `annex-a`) whenever it exists in both parts;
    a stated section that contradicts an explicit `A.` prefix is an error as well.
    """
    text = unicodedata.normalize("NFKC", str(raw or "")).replace("Α", "A").strip()
    match = _ID_CLEAN.match(text)
    if not match:
        raise ValueError(f"not an ISO/IEC 27001:2022 unit id: {raw!r}")
    if section is not None and section not in SECTIONS:
        raise ValueError(f"unknown section {section!r} — use 'clause' or 'annex-a'")
    number = match.group(1)
    explicit_annex = bool(_HAS_A.match(text))
    if explicit_annex:
        if section == SECTION_CLAUSE:
            raise ValueError(f"{raw!r} carries an Annex-A prefix but section is 'clause'")
        resolved = f"A.{number}"
    elif section == SECTION_ANNEX_A:
        resolved = f"A.{number}"
    elif section == SECTION_CLAUSE:
        resolved = number
    elif number in _AMBIGUOUS_BARE:
        raise ValueError(
            f"ambiguous id {raw!r}: '{number}' is a clause of ISO/IEC 27001 AND Annex-A control "
            f"'A.{number}' — state the section ('clause' or 'annex-a') or write 'A.{number}'"
        )
    elif number in _BARE_ANNEX:
        resolved = f"A.{number}"
    else:
        resolved = number
    if resolved not in UNITS_BY_ID:
        raise ValueError(f"{raw!r} -> '{resolved}' is not one of the 123 units of ISO/IEC 27001:2022")
    return resolved


# ── leak guard ────────────────────────────────────────────────────────────────────────────

_WORD = re.compile(r"[^\W_]+", re.UNICODE)


def normalize_words(text: str) -> List[str]:
    """Lower-cased word sequence without punctuation (NFKC, casefold)."""
    return _WORD.findall(unicodedata.normalize("NFKC", text or "").casefold())


def build_leak_index(corpus_texts: Iterable[str], window: int = LEAK_WINDOW_WORDS) -> Set[Tuple[str, ...]]:
    """All `window`-word runs of the local corpus (each text on its own, no run across texts)."""
    index: Set[Tuple[str, ...]] = set()
    for text in corpus_texts:
        words = normalize_words(text)
        for i in range(len(words) - window + 1):
            index.add(tuple(words[i:i + window]))
    return index


def find_verbatim_leak(text: str, index: Set[Tuple[str, ...]], window: int = LEAK_WINDOW_WORDS) -> Optional[str]:
    """The first `window`-word run of `text` that also occurs in the corpus, or None."""
    words = normalize_words(text)
    for i in range(len(words) - window + 1):
        if tuple(words[i:i + window]) in index:
            return " ".join(words[i:i + window])
    return None


def assert_no_verbatim_iso_leak(
    fields: Iterable[Tuple[str, str, str]],
    corpus_texts: Iterable[str],
    window: int = LEAK_WINDOW_WORDS,
) -> None:
    """Fails closed if a publishable field quotes the local ISO corpus.

    `fields` yields `(control_id, field_name, text)` for every `remarks` and prop value about
    to be written. Raises ValueError naming the control and field; the quoted run itself is
    deliberately not part of the message (it would land in logs).
    """
    index = build_leak_index(corpus_texts, window)
    if not index:
        raise ValueError("leak guard has no ISO corpus to compare against — refusing to export")
    for control_id, field_name, text in fields:
        if find_verbatim_leak(text, index, window) is not None:
            raise ValueError(
                f"ISO-Wortlaut im Export: Control '{control_id}', Feld '{field_name}' teilt eine "
                f"Folge von >= {window} Wörtern mit dem lokalen ISO-Korpus. Export abgebrochen."
            )
