"""
OSCAL Control Mapping model serialization (OSCAL 1.2.2).

Converts the internal per-control match map produced by
``stage_ed23_anforderungen`` — ``{control_id: [{id, name, begruendung}, ...]}`` —
into a standards-conformant OSCAL ``mapping-collection`` document:
https://pages.nist.gov/OSCAL-Reference/models/v1.2.2/mapping/

Modelling choices (see the mapping metaschema for the authoritative vocabulary):

* One ``mapping`` whose source is the Grundschutz++ catalog and whose target is
  the BSI IT-Grundschutz Edition 2023 catalog.
* One ``map`` per (G++ control, ED2023 Anforderung) pair, so every match keeps
  its own justification: the Anforderung ``name`` becomes a ``label`` prop on the
  target item and the ``begruendung`` becomes the map's ``remarks``. When the
  match carries a validated ``satz_nr`` (the number of the "Teilanforderung" —
  the numbered sentence of the Anforderung's prose that carries the match), it
  is additionally recorded as a ``statement-sentence`` prop on the target item
  (the Begründung text already starts with ``(Teilanforderung n)``). The term
  "Teilanforderung" appears in no BSI standard; it is used only in one
  paragraph of the BSI Auditierungsschema.
* ``relationship`` defaults to ``intersects-with`` — the LLM identifies related /
  overlapping requirements, not proven equality (allowed tokens: equivalent-to,
  equal-to, subset-of, superset-of, intersects-with, no-relationship). A match may
  carry its own ``relationship`` (set by stage_ed23_relationen's classification pass,
  OSCAL semantics: the token describes the SOURCE — the G++ control — relative to the
  target Anforderung); it then overrides the default for that map entry.
* ``provenance`` records that this is an automated, semantic, draft mapping
  (method=automation, matching-rationale=semantic, status=draft).

UUIDs are derived deterministically (uuid5) from the pair identifiers so
re-generation produces stable diffs instead of churning every identifier.
"""
from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from constants import GPP_KOMPENDIUM_JSON_PATH, OSCAL_VERSION, GPP_ENHANCEMENT_PROPS_NS
from utils.ed23_xml import BSI_XML_URL

# Internal (pre-OSCAL) top-level key of the bespoke lookup this module replaces.
MAP_KEY = "gpp_ed23_anforderungen_map"

# Stable namespace UUID so the uuid5-derived identifiers never change between runs.
_NS = uuid.uuid5(uuid.NAMESPACE_DNS, "grundschutz-plus-plus.gpp-ed23-anforderungen")


def _uuid(*parts: str) -> str:
    """A deterministic RFC-4122 v5 UUID derived from the given identifier parts."""
    return str(uuid.uuid5(_NS, "|".join(parts)))


def to_oscal_mapping_collection(
    per_control_map: Dict[str, List[Dict[str, str]]],
    *,
    source_href: str = GPP_KOMPENDIUM_JSON_PATH,
    target_href: str = BSI_XML_URL,
    relationship: str = "intersects-with",
    last_modified: Optional[str] = None,
    version: Optional[str] = None,
) -> Dict[str, Any]:
    """Build an OSCAL 1.2.2 ``mapping-collection`` from the internal control→Anforderungen map.

    Args:
        per_control_map: Maps each G++ control id to a list of matching ED2023
            Anforderungen, each ``{"id", "name", "begruendung"}`` plus an
            optional ``satz_nr`` (validated matching-sentence number).
        source_href / target_href: Hrefs recorded on the source/target catalog
            resource references (default to the project's catalog URLs).
        relationship: Mapping relationship token applied to every map entry.
        last_modified / version: Metadata values. Pass fixed values to make the
            whole document reproducible; otherwise the current UTC time / date is
            used (UUIDs are deterministic regardless).

    Returns:
        The OSCAL document as a ``dict`` ready to be JSON-serialized.
    """
    now = datetime.now(timezone.utc)
    last_modified = last_modified or now.replace(microsecond=0).isoformat()
    version = version or now.strftime("%Y-%m-%d")

    maps: List[Dict[str, Any]] = []
    for control_id in sorted(per_control_map):
        matches = sorted(
            per_control_map[control_id],
            key=lambda m: (m.get("id", ""), m.get("satz_nr") or 0),
        )
        for match in matches:
            target_id = match.get("id")
            if not target_id:
                continue
            target: Dict[str, Any] = {"type": "control", "id-ref": target_id}
            props: List[Dict[str, str]] = []
            name = (match.get("name") or "").strip()
            if name:
                props.append({"name": "label", "value": name})
            satz_nr = match.get("satz_nr")
            if isinstance(satz_nr, int) and satz_nr > 0:
                props.append({"name": "statement-sentence", "value": str(satz_nr)})
            if props:
                target["props"] = props

            # The uuid includes the satz_nr: since the merge of the ED23-seitige
            # Satz-Abdeckung a (control, Anforderung) pair may legitimately carry several
            # map entries, one per covered Teilanforderung.
            entry: Dict[str, Any] = {
                "uuid": _uuid("map", control_id, target_id, str(satz_nr or 0)),
                "relationship": match.get("relationship") or relationship,
                "sources": [{"type": "control", "id-ref": control_id}],
                "targets": [target],
            }
            richtung = (match.get("richtung") or "").strip()
            if richtung:
                # Provenance of the pair: which matching direction found it
                # (gpp-seitig, ed23-seitig, beide). Custom prop, documented namespace.
                entry["props"] = [{
                    "name": "matching-direction", "value": richtung,
                    "ns": GPP_ENHANCEMENT_PROPS_NS,
                }]
            begruendung = (match.get("begruendung") or "").strip()
            if begruendung:
                entry["remarks"] = begruendung
            maps.append(entry)

    return build_mapping_collection(
        ED23_SPEC, maps, source_href=source_href, target_href=target_href,
        last_modified=last_modified, version=version,
    )


# ── generic part: one builder for every target standard ───────────────────────────────────

RELATIONSHIPS = ("equal-to", "equivalent-to", "subset-of", "superset-of", "intersects-with")
MATCHING_DIRECTIONS = ("gpp-seitig", "ziel-seitig", "beide")


@dataclass(frozen=True)
class MappingTargetSpec:
    """Everything that differs between the target standards of a GS++ mapping collection."""

    key: str                    # "ed23" | "iso27001" | "c5" | "enisa-nis2"
    uuid_namespace: str         # name of the uuid5 namespace — never change, UUIDs depend on it
    title: str                  # metadata.title
    description: str            # provenance.mapping-description
    target_title: str = ""      # title of the target back-matter resource
    output_filename: str = ""   # file name below hilfsdateien/
    check_iso_leak: bool = False  # export only after assert_no_verbatim_iso_leak

    def uuid(self, *parts: str) -> str:
        return str(uuid.uuid5(uuid.uuid5(uuid.NAMESPACE_DNS, self.uuid_namespace), "|".join(parts)))


ED23_SPEC = MappingTargetSpec(
    key="ed23",
    uuid_namespace="grundschutz-plus-plus.gpp-ed23-anforderungen",
    title="Grundschutz++ → BSI IT-Grundschutz Edition 2023 Anforderungen",
    description=(
        "Automatisch erzeugte Zuordnung jeder Grundschutz++ Control zu den "
        "inhaltlich passenden BSI IT-Grundschutz Edition 2023 Anforderungen "
        "(LLM-gestützter semantischer Abgleich in zwei Stufen — Kandidatensuche "
        "und strenge Einzelprüfung —, jede ID gegen den ED2023-Katalog validiert). "
        "Jede Zuordnung nennt die tragende „Teilanforderung“: den nummerierten "
        "Satz der ED23-Anforderung (Begründungs-Präfix „(Teilanforderung n)“, "
        "Prop statement-sentence). Der Begriff „Teilanforderung“ stammt aus "
        "keinem BSI-Standard; er wird lediglich in einem Absatz des "
        "BSI-Auditierungsschemas verwendet."
    ),
)

CHECK_STATUSES = ("bestaetigt", "teilweise", "ungeprueft")

SOFT_DESCRIPTION = (
    " Einträge mit check-status „teilweise“ stammen aus einem zweiten, weicheren Prüfdurchgang für "
    "Paare, die die strenge Prüfung nicht bestanden hatten: Hier genügt, dass das GS++-Control "
    "nachvollziehbar zur Erfüllung des Ziel-Kriteriums beiträgt oder umgekehrt (Teilüberdeckung)."
)

UNCHECKED_DESCRIPTION = (
    "Automatisch erzeugte Zuordnung der Grundschutz++-Controls zu {ziel}. Bidirektionale "
    "Kandidatensuche durch ein Sprachmodell (GS++-seitig und zielseitig, Prop matching-direction; "
    "„beide“ = von beiden Seiten unabhängig gefunden). OHNE vollständige Zweitprüfung "
    "veröffentlicht: Prop check-status nennt je Paar „bestaetigt“ (vom Prüfmodell bestätigt) oder "
    "„ungeprueft“; vom Prüfmodell abgelehnte Paare und ungeprüfte Paare, die nur zielseitig gefunden "
    "wurden, sind nicht enthalten. In der geprüften Stichprobe bestätigte das Prüfmodell rund 70 % "
    "der beidseitig und rund 30 % der nur GS++-seitig gefundenen Paare. Die Relation ist für "
    "alle Paare pauschal intersects-with (inhaltliche Überschneidung), eine genauere "
    "Relationsbestimmung hat nicht stattgefunden. Jede ID ist gegen beide Kataloge validiert. "
    "Orientierungshilfe, kein geprüfter Konformitätsnachweis."
)

QUICK_DESCRIPTION = (
    "Automatisch erzeugte Zuordnung der Grundschutz++-Controls zu {ziel}. Bidirektionale "
    "Kandidatensuche durch ein Sprachmodell (GS++-seitig und zielseitig, Prop matching-direction), "
    "danach Schnellprüfung jedes Kandidaten mit Bestimmung der Relation in einem Schritt durch "
    "dasselbe Modell mit eigenem Prüfauftrag; nur bestätigte Paare sind enthalten (Prop "
    "check-status). Kandidaten, die nur zielseitig gefunden wurden, sind nicht enthalten. Jede ID "
    "ist gegen beide Kataloge validiert. relationship beschreibt das GS++-Control relativ zum "
    "Ziel-Kriterium. Orientierungshilfe, kein geprüfter Konformitätsnachweis."
)

_STANDARD_DESCRIPTION = (
    "Automatisch erzeugte Zuordnung der Grundschutz++-Controls zu {ziel}. Bidirektionale "
    "Kandidatensuche (GS++-seitig und zielseitig, Prop matching-direction), unabhängige "
    "Prüfung je GS++-Control durch ein zweites Modell (nur Urteil „bestätigt“ wird "
    "veröffentlicht, „unsicher“ bleibt zur manuellen Fachprüfung zurück), danach "
    "Relationsbestimmung je Control über alle bestätigten Treffer gemeinsam. Jede ID ist gegen "
    "beide Kataloge validiert. relationship beschreibt das GS++-Control relativ zum "
    "Ziel-Kriterium. KI-Entwurf, vor produktiver Nutzung fachlich zu prüfen."
)

STANDARD_SPECS: Dict[str, MappingTargetSpec] = {
    "iso27001": MappingTargetSpec(
        key="iso27001",
        uuid_namespace="grundschutz-plus-plus.mapping.iso27001-2022",
        title="Grundschutz++ → ISO/IEC 27001:2022 (Klauseln 4–10 und Annex A / ISO/IEC 27002:2022)",
        description=_STANDARD_DESCRIPTION.format(
            ziel="den 30 normativen Unterklauseln 4.1–10.2 und den 93 Annex-A-Controls A.5.1–A.8.34 "
                 "von ISO/IEC 27001:2022"
        ) + " Enthält keinen Normwortlaut: Labels sind eigene deutsche Themenbezeichnungen; die "
            "Annex-A-Controls entsprechen den Controls 5.1–8.34 von ISO/IEC 27002:2022.",
        target_title="ISO/IEC 27001:2022, Information security management systems — Requirements (mit Annex A)",
        output_filename="gpp_iso27001_2022_mapping.json",
        check_iso_leak=True,
    ),
    "c5": MappingTargetSpec(
        key="c5",
        uuid_namespace="grundschutz-plus-plus.mapping.c5-2026",
        title="Grundschutz++ → BSI C5:2026 (Kriterien)",
        description=_STANDARD_DESCRIPTION.format(
            ziel="den Kriterien des BSI Cloud Computing Compliance Criteria Catalogue C5:2026 "
                 "(Basiskriterien und Zusatzkriterien; die Eltern-Controls ohne Statement sind keine Ziele)"
        ),
        target_title="BSI C5:2026 als OSCAL-Katalog (CC BY-ND 4.0)",
        output_filename="gpp_c5_2026_mapping.json",
    ),
    "enisa-nis2": MappingTargetSpec(
        key="enisa-nis2",
        uuid_namespace="grundschutz-plus-plus.mapping.enisa-nis2-2024-2690",
        title="Grundschutz++ → NIS2-Durchführungsverordnung (EU) 2024/2690 (Anhang, mit ENISA-Guidance)",
        description=_STANDARD_DESCRIPTION.format(
            ziel="den nummerierten Punkten des Anhangs der Durchführungsverordnung (EU) 2024/2690 "
                 "(amtliche deutsche Fassung; ENISA Technical Implementation Guidance v1.0 als Kontext)"
        ),
        target_title="Durchführungsverordnung (EU) 2024/2690, Anhang, mit ENISA Technical Implementation Guidance (OSCAL-Katalog)",
        output_filename="gpp_enisa_nis2_mapping.json",
    ),
}


def build_mapping_collection(
    spec: MappingTargetSpec,
    maps: List[Dict[str, Any]],
    *,
    source_href: str,
    target_href: str,
    last_modified: str,
    version: str,
    resources: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Wraps finished map entries into the OSCAL 1.2.2 ``mapping-collection`` of `spec`."""
    collection: Dict[str, Any] = {
        "uuid": spec.uuid("mapping-collection"),
        "metadata": {
            "title": spec.title,
            "last-modified": last_modified,
            "version": version,
            "oscal-version": OSCAL_VERSION,
        },
        "provenance": {
            "method": "automation",
            "matching-rationale": "semantic",
            "status": "draft",
            "mapping-description": spec.description,
        },
        "mappings": [{
            "uuid": spec.uuid("mapping", source_href, target_href),
            "source-resource": {"type": "catalog", "href": source_href},
            "target-resource": {"type": "catalog", "href": target_href},
            "maps": maps,
        }],
    }
    if resources:
        collection["back-matter"] = {"resources": resources}
    return {"mapping-collection": collection}


def to_standard_mapping_collection(
    spec: MappingTargetSpec,
    pairs: List[Dict[str, Any]],
    *,
    version_date: str,
    target_href: str,
    source_href: str = GPP_KOMPENDIUM_JSON_PATH,
    source_sha256: Optional[str] = None,
    target_sha256: Optional[str] = None,
) -> Dict[str, Any]:
    """Deterministic OSCAL export of confirmed pairs for one target standard.

    `pairs` are dicts with `gpp_id`, `target_id`, `label`, `section`, `relationship`,
    `direction`, `begruendung`, in the order they are to be written. The same pairs and the
    same `version_date` give a byte-identical document. An unknown relationship or
    direction, a duplicate pair or a missing Begründung is a ValueError — nothing half-valid
    is published.
    """
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", version_date or ""):
        raise ValueError(f"version_date {version_date!r} ist kein Datum JJJJ-MM-TT")
    maps: List[Dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for pair in pairs:
        gpp_id, target_id = pair["gpp_id"], pair["target_id"]
        relationship, direction = pair.get("relationship"), pair.get("direction")
        if relationship not in RELATIONSHIPS:
            raise ValueError(f"{gpp_id} → {target_id}: unzulässige relationship {relationship!r}")
        if direction not in MATCHING_DIRECTIONS:
            raise ValueError(f"{gpp_id} → {target_id}: unzulässige matching-direction {direction!r}")
        if (gpp_id, target_id) in seen:
            raise ValueError(f"Paar {gpp_id} → {target_id} doppelt")
        seen.add((gpp_id, target_id))
        begruendung = (pair.get("begruendung") or "").strip()
        if not begruendung:
            raise ValueError(f"{gpp_id} → {target_id}: Begründung fehlt")
        target_props = [{"name": "label", "value": pair["label"]}]
        if pair.get("section"):
            target_props.append({"name": "target-section", "ns": GPP_ENHANCEMENT_PROPS_NS, "value": pair["section"]})
        maps.append({
            "uuid": spec.uuid("map", gpp_id, target_id),
            "relationship": relationship,
            "sources": [{"type": "control", "id-ref": gpp_id}],
            "targets": [{"type": "control", "id-ref": target_id, "props": target_props}],
            "props": [{"name": "matching-direction", "ns": GPP_ENHANCEMENT_PROPS_NS, "value": direction}],
            "remarks": begruendung,
        })
        if pair.get("check_status"):
            if pair["check_status"] not in CHECK_STATUSES:
                raise ValueError(f"{gpp_id} → {target_id}: unzulässiger check-status {pair['check_status']!r}")
            maps[-1]["props"].append(
                {"name": "check-status", "ns": GPP_ENHANCEMENT_PROPS_NS, "value": pair["check_status"]})

    def resource(role: str, title: str, href: str, sha256: Optional[str]) -> Dict[str, Any]:
        rlink: Dict[str, Any] = {"href": href}
        if sha256:
            rlink["hashes"] = [{"algorithm": "SHA-256", "value": sha256}]
        return {"uuid": spec.uuid("resource", role), "title": title, "rlinks": [rlink]}

    resources = [
        resource("source", "Grundschutz++ Anwenderkatalog (BSI Stand-der-Technik-Bibliothek, gepinnter Commit)",
                 source_href, source_sha256),
        resource("target", spec.target_title, target_href, target_sha256),
    ]
    return build_mapping_collection(
        spec, maps, source_href=source_href, target_href=target_href,
        last_modified=f"{version_date}T00:00:00+00:00", version=version_date, resources=resources,
    )
