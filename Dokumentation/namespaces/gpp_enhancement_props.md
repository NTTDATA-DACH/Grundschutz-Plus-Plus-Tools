# Grundschutz++ Enhancement Property Namespace

This file is the OSCAL property **naming-system identifier** (`ns`) for the custom properties
that the `Gpp-ai-tool` ED2023 enhancement stage (`stage_ED23_profiles_enhanced`) attaches to each
maturity-level `statement` part of an *enhanced* OSCAL profile.

**Namespace URI** (use verbatim as the prop `ns`):

```
https://github.com/NTT-Data-Deutschland-SE/Grundschutz-Plus-Plus-Tools/tree/main/Dokumentation/namespaces/gpp_enhancement_props.md
```

These properties are **not** defined by OSCAL (whose namespace `http://csrc.nist.gov/ns/oscal` is
reserved for OSCAL-defined names) and are **not** part of the BSI Stand-der-Technik-Bibliothek
namespaces, so they carry this dedicated namespace to avoid collisions — the same `ns`-per-naming-system
convention the BSI catalogs use for `modal_verbs.csv`, `security_level.csv`, etc.

## Properties

| prop `name`      | meaning                                                       | allowed values |
|------------------|--------------------------------------------------------------|----------------|
| `control_class`  | Functional class of the control (NIST-style)                 | `Technical`, `Operational`, `Management` |
| `phase`          | ISMS lifecycle phase the control primarily applies to        | `Initiation`, `Risk Assessment`, `Risk Treatment`, `Implementation`, `Operation`, `Audit`, `Improvement` |
| `matching-direction` | Provenance of a map entry in the mapping collections under `hilfsdateien/`: which candidate-search direction found the pair. In `gpp_ed23_anforderungen.json` the target side is called `ed23-seitig`; in the standard mappings (`gpp_iso27001_2022_mapping.json`, `gpp_c5_2026_mapping.json`, `gpp_enisa_nis2_mapping.json`) it is `ziel-seitig` | ED23: `gpp-seitig`, `ed23-seitig`, `beide`, `qs-nachfass`; standard mappings: `gpp-seitig`, `ziel-seitig`, `beide` |
| `target-section` | On the **target** item of a map entry in the standard mappings: the part of the target standard the criterion belongs to | ISO/IEC 27001:2022: `clause` (4.1–10.2), `annex-a` (A.5.1–A.8.34); BSI C5:2026: `basic`, `additional-sharpen`, `additional-complement`; NIS2 (EU) 2024/2690: `annex` |
| `check-status` | On a map entry of the standard mappings written with `--check quick` or `--check none`: whether the pair passed a check after the candidate search | `bestaetigt` (confirmed by the quick check or by the judge model), `teilweise` (partial match accepted by the softer second pass `--soft`: implementing the G++ control fulfils a nameable part of the target criterion or vice versa), `ungeprueft` (candidate published without a check, only with `--check none`) |
| `iso27001-2022-ref`, `nist-csf-2.0-ref` | On a section control of `kataloge/enisa-nis2-2024-2690-oscal-catalog.json`: the cross references of the ENISA mapping table v1.2 for that section (comma-separated). ENISA states they are no measure of equivalence | free text, e.g. `6.1.2, A.5.19` |
| `legal-basis` | On a chapter group of the NIS2 catalog: the point of Article 21(2) of Directive (EU) 2022/2555 the chapter implements | free text |

**Note on the standard mappings:** `ziel-seitig` means the pair was nominated by the pass that
read a target criterion against the whole GS++ corpus, `gpp-seitig` by the pass that read a GS++
control against the whole target corpus, `beide` by both. Whatever the direction, a pair is only
published after the independent checker confirmed it; the `relationship` always describes the
GS++ control relative to the target criterion.

**Note on `matching-direction` (Issue #37, QS-Stichprobe 2026-08-30):** the value is a
*confidence* signal about the candidate search, **not** a quality seal for the pair's content.
`beide` means both search directions independently proposed the pair — it does not imply the
relationship type or the remark were verified against the exact wording (the QS found a
fabricated remark detail on a `beide` pair, see `hilfsdateien/ed23_mapping_qs/bericht.md`,
Befund B). Consumers weighing evidence should treat `beide` as higher recall confidence only.

**Removed (2026-08):** the former `effective_on_c` / `effective_on_i` / `effective_on_a` props
(AI-estimated Schutzziel impact per maturity statement) were dropped. The authoritative source
for Schutzziel impact are the BSI control-level props `confidentiality`, `integrity`,
`availability`, `authenticity` (values `0`–`2`) carried by the imported G++ catalog itself, ns
`https://github.com/BSI-Bund/Stand-der-Technik-Bibliothek/tree/main/documentation/namespaces/security_targets.csv`
(value semantics: `security_targets_levels.csv`). Consumers must read those instead.

The maturity level itself is carried by the **standard OSCAL `label` property** (`m1` … `m5`, no
custom `ns`) on the same `statement` part, and is therefore intentionally not listed here.

The allowed values above are enforced by the AI response schema
`Gpp-ai-tool/src/assets/schemas/enhanced_control_response_schema.json`.
