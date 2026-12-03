# Architektur- und Umsetzungsplan: Multi-Standard-OSCAL-Mappings (ISO/IEC 27001 & 27002:2022, BSI C5:2026, ENISA NIS2)

**Zweck dieses Dokuments:** Selbsttragende Spezifikation zur direkten Übergabe an ein Prüf- und Umsetzungsmodell (z. B. `gemini-4-neon`) sowie verbindliche Architekturreferenz für die Implementierung.

---

## 1. Ausgangslage, fachliche Entscheidungen und Nicht-Ziele

Im Repository existiert bereits ein KI-gestütztes, bidirektional geprüftes OSCAL-1.2.2-Mapping zwischen dem **BSI-Grundschutz++-Anwenderkatalog** (1.001 Controls, gepinnt auf Commit `dc44ea4fb5815ef84b941a8b5bcc4eaf363daf35`, SHA-256 `9497c7a9fd6bbaffbeedebddbc2be40e592db9e3e1dc2fd3ef6aa6a637fb4357`) und den **IT-Grundschutz-Anforderungen Edition 2023** (`hilfsdateien/gpp_ed23_anforderungen.json`).

### Verbindlich entschiedener Umfang (4 Entscheidungen)
1. **ISO/IEC 27001:2022 + ISO/IEC 27002:2022 — komplett eigenes Mapping (`hilfsdateien/gpp_iso27001_2022_mapping.json`):**
   - Deckt **sowohl** die ISMS-Managementklauseln **Kapitel 4–10** (30 normative Unterklauseln `4.1` bis `10.2` — essentiell für GS++-Praktiken `GC`, `STM`, `UMS`, `PERF`, `VRB`, `RISK`) **als auch** **Annex A / ISO 27002:2022** (`A.5.1` bis `A.8.34`, 93 Controls) ab = **123 Ziel-Einheiten**.
   - **Hartes Verbot:** Das unvollständige Upstream-Mapping des BSI (`ISO27001-AnnexA-to-GS++-mapping_collection.json`: keine Kapitel 4–10, nur ~28 % GS++-Abdeckung, 19 veraltete Control-IDs, 0 Begründungen) wird **weder importiert noch gemerged noch in der UI angezeigt**.
2. **Kein ISO/IEC 27005:2022-Mapping:** ISO 27005 ist ein Methodenleitfaden ohne atomaren Control-Katalog; die relevanten Risiko-Pflichten stecken bereits in ISO 27001 Klausel `6.1.2`, `6.1.3`, `8.2`, `8.3`.
3. **ENISA NIS2 (`kataloge/enisa-nis2-2024-2690-oscal-catalog.json` + `hilfsdateien/gpp_enisa_nis2_mapping.json`):**
   - Basiert auf der **Durchführungsverordnung (EU) 2024/2690 vom 17. Oktober 2024** (Anhang Abschnitt 1–13, Unterpunkte `1.1` bis `13.2` in amtlicher deutscher EUR-Lex-Fassung) ergänzt um die **ENISA Technical Implementation Guidance v1.0 (Juni 2025)** (Umsetzungshinweise, Nachweisbeispiele, offizielle Querverweise).
   - Da EU-Amtsblatt und ENISA-Leitfaden gemeinfrei/weiterverwendbar sind, wird zuerst ein sauberer, SHA-256-gepinnter OSCAL-1.2.2-Zielkatalog unter `kataloge/enisa-nis2-2024-2690-oscal-catalog.json` deterministisch erzeugt und eingecheckt.
4. **BSI C5:2026 (`hilfsdateien/gpp_c5_2026_mapping.json`):**
   - Nutzt den bereits im Repo vorhandenen OSCAL-1.2.2-Katalog `kataloge/c5-2026-oscal-catalog.json` (Lizenz CC BY-ND 4.0).
   - **Kritischer Katalogbefund (unbedingt beachten!):** `c5-2026-oscal-catalog.json` enthält 18 Gruppen mit **168 Eltern-Controls ohne Statement** (z. B. `ois-01`, Titel `"Information Security Management System (ISMS)"`) und darunter **629 Blatt-Kriterien mit Statement** (`462 basic`, `29 additional-sharpen`, `132 additional-complement`, `6` ungeklasste Blätter, z. B. `ois-01-01b` mit dem nichtssagenden Kurztitel `"OIS-01 Basic 01B"`). Gemappt werden **ausschließlich die 629 Blatt-Kriterien**; der Titel des jeweiligen Eltern-Controls MUSS in den Anzeigekontext/Label übernommen werden.

---

## 2. Harte Leitplanken & Umgebungsregeln (für Review & Umsetzung verbindlich)

1. **Windows-/Python-Aufruf in diesem Workspace:**
   - Ein nacktes `python` im Terminal trifft auf Windows u. U. den Microsoft-Store-Alias (Exit-Code 9009).
   - **Alle** Python-, Test- und Linter-Befehle laufen über `uv`:
     - `uv run --project Gpp-ai-tool pytest -q`
     - `uv run --project Gpp-ai-tool ruff check .`
     - `uv run --project Gpp-ai-tool python scripts/check_pins.py`
2. **Gemini-4-Stack-Regeln (`cp-coding-python-gemini`):**
   - `gemini-4-argon` hat sich zum 01.12.2026 im Preis verdoppelt (`$4/$20` je 1M Tokens) und wird vollständig abgelöst.
   - Zwei Rollen über `Settings` (`src/config.py`), kein Modellname an der Aufrufstelle:
     - `GEMINI_MODEL = "gemini-4-hydrogen"` (`$1.50/$7.50`, Cached Input `$0.075`/1M) → Rolle `worker` (Maker-Läufe, `thinking_level="medium"`).
     - `GEMINI_JUDGE_MODEL = "gemini-4-neon"` (`$3.00/$15.00`, Cached Input `$0.15`/1M) → Rolle `judge` (Checker-Verifikation & OSCAL-Relationsbestimmung, `thinking_level="high"`). *Hinweis für den Betrieb:* Falls das GCP-Projekt noch keine Enterprise-Freischaltung für Neon besitzt (`403 PermissionDenied`), stellt der Operator in `.env` `GEMINI_JUDGE_MODEL=gemini-4-hydrogen` und `CHECKER_THINKING_LEVEL=xhigh` ein — **keine** stillen Fallback-Branches im Code!
   - SDK-Pin in `Gpp-ai-tool/pyproject.toml`: `google-genai>=2.34.0,<4`.
   - `HttpOptions(timeout=1_200_000)` (20 min für Long-Decode-Segmente), `max_output_tokens >= 65_536` (harter ValueError unter `32_768`), `thinking_level` (`low` | `medium` | `high` | `xhigh`) auf **jedem** Call explizit gesetzt, **keinerlei** Sampling-Parameter (`temperature`, `top_p`, `top_k`, `candidate_count`).
   - **Implizites Prefix-Caching erzwingen & messen:**
     1. Statische Regeln + Ziel-/Quell-Korpus (`>= 4.096` Tokens) stehen unveränderlich am Anfang (`system_instruction`), das variable Batch-/Control-Element am Ende (`contents`).
     2. **Kein volatiler Text im Prefix:** In `Gpp-ai-tool/src/clients/ai_client.py` (aktuell Zeile 86–89) MUSS `Important: Today's date is {current_date}` aus `system_message` entfernt werden, da ein Datumswechsel um Mitternacht den gesamten Prefix-Cache invalidiert.
     3. **Ein Modell pro Phase am Stück:** Erst laufen alle `worker`-Calls (Maker Pass 1a, dann Pass 1b) vollständig durch; erst danach alle `judge`-Calls (Checker Pass 2), danach Relations Pass 3. Niemals `worker` und `judge` pro Item verschachteln!
     4. **Warm-then-Fan-out (`run_pool`):** Vor dem Öffnen des `asyncio.Semaphore`-Pools läuft **Element 0 allein** bis zur Antwort durch und wärmt den KV-Prefix-Cache; erst danach starten Elemente `1..N-1` parallel. Ein kalter Fan-out verfehlt auf der gesamten ersten Welle den Cache.
     5. **`usage_report()` am Laufende:** Loggt pro Modell Calls, Input-Tokens, Cached-Tokens, Cache-Hit-Rate in % und reale USD-Kosten. Ist `cached_tokens == 0` bei mehr als 3 Calls mit Prefix `>= 4.096` Tokens, wird eine explizite `WARNING` geloggt.
   - Pflicht-Check vor Abnahme:
     `uv run --project Gpp-ai-tool python -I <pfad-zu>/check_gemini_usage_py.py Gpp-ai-tool` → **0 errors, 0 warnings**.
3. **Urheberrechts-Firewall für ISO/IEC 27001 & 27002 (unverhandelbar):**
   - Weder englischer noch deutscher DIN-/ISO-Volltext darf jemals im Git-Repository landen oder in `remarks`/`props` wörtlich zitiert werden.
   - Lokale Eingabedatei des Lizenznehmers liegt ausschließlich unter `Gpp-ai-tool/.work/inputs/iso27001_2022_corpus.json` (durch `.gitignore` gesperrt; zusätzlicher Dateinamens-Filter `*iso27001*corpus*`, `*iso27002*corpus*` in `.gitignore`).
   - Kanonische ID-Trennung gegen Kollisionen:
     - Klauseln 4–10: `4.1` bis `10.2` (30 IDs, z. B. `5.1`, `8.1`).
     - Annex A / ISO 27002: **immer mit Präfix `A.`** (`A.5.1` bis `A.8.34`, 93 IDs). *Begründung:* Ohne `A.` kollidieren `5.1`–`5.3` und `8.1`–`8.3` direkt zwischen Hauptteil und Annex A!
   - `target.props[name="label"]` stammt im veröffentlichten Mapping ausschließlich aus unserer eigenen, neutral formulierten deutschen Themenliste (`src/utils/iso27001_2022_units.py`), **niemals** aus dem urheberrechtlich geschützten Originaltitel der lokalen Eingabedatei.
   - **Deterministischer Leak-Guard (`assert_no_verbatim_iso_leak`):** Vor dem Schreiben von `hilfsdateien/gpp_iso27001_2022_mapping.json` prüft ein deterministischer Token-Fenster-Test, dass kein `remarks`- oder `props`-Feld eine zusammenhängende Sequenz von `>= 8` normalisierten Wörtern mit dem lokalen ISO-Quellkorpus teilt. Bei Treffer bricht der Export fail-closed mit der betroffenen Control-ID ab.
4. **OSCAL-1.2.2-Konventionen (`gs-plusplus-katalogarbeit`):**
   - `source-resource` = GS++-Anwenderkatalog (`dc44ea4fb5815ef84b941a8b5bcc4eaf363daf35`), `target-resource` = jeweiliger Zielstandard.
   - `relationship` beschreibt **immer das GS++-Control relativ zum Ziel-Kriterium** (`equal-to`, `equivalent-to`, `superset-of`, `subset-of`, `intersects-with`).
   - Alle Katalog- und Mapping-Referenzen nutzen Commit-SHAs + SHA-256-Hashes, niemals `refs/heads/main`.
   - `target.id-ref` stimmt bei OSCAL-Zielkatalogen (`c5-2026-oscal-catalog.json`, `enisa-nis2-2024-2690-oscal-catalog.json`) **zeichenexakt** mit `control.id` des Zielkatalogs überein (z. B. `"ois-01-01b"`), damit Viewer-Lookups und OSCAL-Validatoren 1:1 auflösen.

---

## 3. Zielarchitektur im Überblick

```mermaid
flowchart LR
  subgraph Inputs["Quellen (SHA-256-gepinnt)"]
    GPP["GS++ Anwenderkatalog\n(1.001 Controls, Commit dc44ea4f)"]
    C5["kataloge/c5-2026-oscal-catalog.json\n(629 Blatt-Kriterien, CC BY-ND 4.0)"]
    NIS2["kataloge/enisa-nis2-2024-2690-oscal-catalog.json\n(DVO 2024/2690 DE + ENISA Guidance v1.0)"]
    ISO[".work/inputs/iso27001_2022_corpus.json\n(123 Einheiten: 4.1..10.2 + A.5.1..A.8.34,\nlokal & git-ignored)"]
  end

  subgraph Engine["Gpp-ai-tool: Generische Mapping-Engine"]
    P1["Pass 1a & 1b: Bidirektionaler Maker\n(gemini-4-hydrogen, medium, warm+pool)"]
    P2["Pass 2: Unabhängiger Checker je GS++-Control\n(gemini-4-neon, high -> bestaetigt|abgelehnt|unsicher)"]
    P3["Pass 3: Familien-Relationen & Begründung\n(gemini-4-neon, high + Leak-Guard)"]
    WORK[".work/mappings/<target>-<hash>/\n(idempotente JSONL-Checkpoints)"]
    P1 --> WORK --> P2 --> P3
  end

  subgraph Outputs["hilfsdateien/ (OSCAL 1.2.2 mapping-collection)"]
    O_ISO["gpp_iso27001_2022_mapping.json"]
    O_C5["gpp_c5_2026_mapping.json"]
    O_NIS2["gpp_enisa_nis2_mapping.json"]
  end

  subgraph UI["GS++-oscal-app"]
    CORE["gpp-core.js: gppMappings\n(ED23 + ISO 27001/2 + C5:2026 + ENISA NIS2)"]
    APPS["GSpp-Viewer · pruefung_ap_ar ·\nssp_ausfuellen · ssp_generator"]
    CORE --> APPS
  end

  GPP & C5 & NIS2 & ISO --> P1
  P3 --> O_ISO & O_C5 & O_NIS2 --> CORE
```

---

## 4. Detaillierte Arbeitspakete (Pakete A bis E)

### Paket A — Migration `Gpp-ai-tool` auf Gemini 4 Hydrogen & Neon (`migrate-gemini4-client`)

**Betroffene Dateien:**
- `Gpp-ai-tool/pyproject.toml` (Zeile 1–15)
- `Gpp-ai-tool/src/config.py` (Zeile 18–85)
- `Gpp-ai-tool/src/clients/ai_client.py` (komplett überarbeiten anhand `vertex_client.py`-Referenz, rückwärtskompatible Signatur für Bestands-Stages bewahren)
- `Gpp-ai-tool/.env.example` & `Gpp-ai-tool/README.md`
- `Gpp-ai-tool/tests/test_ai_client_gemini4.py` (neu)

**Präzise Änderungen:**
1. **`pyproject.toml`:** `google-genai>=2.34.0,<4` setzen; `version = "5.4.0"`.
2. **`src/config.py`:**
   - `BUILD_VERSION = "5.4.0"`
   - `GEMINI_MODEL: str = "gemini-4-hydrogen"` (Worker / Maker)
   - `GEMINI_JUDGE_MODEL: str = "gemini-4-neon"` (Judge / Checker & Relationen)
   - `MAKER_THINKING_LEVEL: str = "medium"`, `CHECKER_THINKING_LEVEL: str = "high"` (`_THINKING_LEVELS = {"low", "medium", "high", "xhigh"}` validiert beim Start).
   - `MAX_OUTPUT_TOKENS: int = 65536` (Validator wirft `ValueError`, falls `< 32768`).
   - `WORK_DIR: Path = Path(".work")` (für resumable Checkpoints und lokale ISO-Inputs).
   - `ISO27001_LOCAL_CORPUS_PATH: Path = Path(".work/inputs/iso27001_2022_corpus.json")`.
   - Jede neue Variable exakt gleichlautend in `.env.example` und in der Konfigurations-Tabelle von `Gpp-ai-tool/README.md` ergänzen.
3. **`src/clients/ai_client.py`:**
   - Rollen-Parameter `role: Literal["worker", "judge"] = "worker"` auf `generate_structured_data(...)` und `generate_data(...)` einführen (`worker` löst auf `Config.GEMINI_MODEL` auf, `judge` auf `Config.GEMINI_JUDGE_MODEL`). Bestandsaufrufe ohne `role` landen automatisch auf `worker`, Checker-Aufrufe in Bestands-Stages erhalten `role="judge"`.
   - **Volatiles Datum entfernen:** `self.system_message` ist ein rein statischer String ohne `datetime.now()`.
   - **Optionale pro-Phase `system_instruction`:** `generate_structured_data(..., system_instruction: str | None = None)` erlaubt das Übergeben des statischen Phasen-Systemprompts inkl. Korpus direkt als `GenerateContentConfig.system_instruction`, damit Gemini das gemeinsame Prefix ab Token 0 implizit cached.
   - **`run_pool(items, fn, concurrency)`:** Führt `items[0]` allein aus (`await fn(items[0])`), wartet auf Beendigung (wärmt den impliziten Cache des jeweiligen Modells) und verarbeitet danach `items[1:]` über `asyncio.Queue` / Worker-Tasks mit `concurrency` Workern.
   - **Pro-Modell-Metriken & `usage_report()`:** Zählt pro Modell-ID (`gemini-4-hydrogen`, `gemini-4-neon`) `calls`, `prompt_tokens`, `cached_content_token_count`, `thoughts_token_count`, `candidates_token_count` und berechnet die exakten USD-Kosten anhand der Preismatrix (`hydrogen`: `$1.50` uncached / `$0.075` cached / `$7.50` out+thoughts; `neon`: `$3.00` uncached / `$0.15` cached / `$15.00` out+thoughts). Loggt `usage_report()` am Ende von `src/main.py`.
4. **Tests (`tests/test_ai_client_gemini4.py`):**
   - Offline-Unit-Tests mit Fake-`genai.Client`: prüft Rollen-Auflösung (`worker` → Hydrogen, `judge` → Neon), Pflicht-`thinking_level`, Verbot von `< 32768` Output-Tokens, Abwesenheit von Sampling-Parametern, statisches `system_instruction` ohne Datum, Warm-up-Reihenfolge in `run_pool` (Item 0 beendet vor Start von Item 1..N) sowie Kosten- und Hit-Rate-Berechnung in `usage_report()`.

---

### Paket B — Zielkatalog-Adapter, ENISA-NIS2-Katalogbau & ISO-27001-Lokalimport (`build-target-catalogs`)

**Neue Dateien:**
- `Gpp-ai-tool/src/utils/target_catalogs.py` — einheitliches Datenmodell `TargetControl` + Loader für `c5`, `enisa-nis2`, `iso27001`
- `Gpp-ai-tool/src/utils/iso27001_2022_units.py` — kanonische Definition aller 123 ISO-Einheiten + Leak-Guard
- `Gpp-ai-tool/scripts/build_enisa_nis2_catalog.py` — deterministischer Builder für `kataloge/enisa-nis2-2024-2690-oscal-catalog.json`
- `Gpp-ai-tool/scripts/prepare_iso27001_local_corpus.py` — Konverter & Validator für lokale ISO-Lizenzkopie nach `.work/inputs/iso27001_2022_corpus.json`
- `kataloge/enisa-nis2-2024-2690-oscal-catalog.json` (generiertes OSCAL-1.2.2-Artefakt)
- `Gpp-ai-tool/tests/test_target_catalogs.py`

**Einheitliches Ziel-Datenmodell (`TargetControl` dataclass in `target_catalogs.py`):**
```python
@dataclass(frozen=True)
class TargetControl:
    id: str                  # Exakte OSCAL id-ref (z. B. "4.1", "A.5.1", "ois-01-01b", "nis2-2.1.2")
    display_id: str          # Sprechende Anzeige-ID (z. B. "Klausel 4.1", "A.5.1", "OIS-01-01B", "2.1.2")
    group_id: str            # Obergruppe (z. B. "clause-4", "annex-a-5", "ois", "kap-2")
    group_title: str         # Gruppentitel
    label: str               # Veröffentlichtes Label für OSCAL target.props[name="label"] (bei ISO: nur eigenes deutsches Thema!)
    section: str             # z. B. "clause"|"annex-a" (ISO), "basic"|"additional-sharpen"|"additional-complement" (C5), "annex" (NIS2)
    statement: str           # Normativer Anforderungstext (nur zur Laufzeit im Prompt; bei ISO NIEMALS persistiert!)
    guidance: str            # Umsetzungshinweise / Nachweisbeispiele (optional)
    hint_refs: tuple[str, ...] = ()  # Deterministische Querverweise (z. B. ENISA->ISO/IT-GS)
```

**Spezifika je Zielstandard:**
1. **BSI C5:2026 (`load_c5_2026_targets`):**
   - Liest `kataloge/c5-2026-oscal-catalog.json`, prüft SHA-256 gegen Manifest.
   - Traversiert `catalog.groups[].controls[]`: Eltern-Controls (`ois-01` ..) liefern `parent_title` (`"Information Security Management System (ISMS)"`), ihre Kind-Controls (`ois-01-01b`, `ois-01-01as`, `ois-01-01ac`, …) liefern die **exakt 629 Blatt-Controls** mit `parts[name="statement"]` (plus `parts[name="description"]`/`guidance` vom Eltern-Control als Kontext).
   - `id` = `"ois-01-01b"` (exakte Katalog-ID!), `display_id` = `"OIS-01-01B"`, `label` = `"OIS-01-01B — Information Security Management System (ISMS) [basic]"`.
2. **ENISA NIS2 (`scripts/build_enisa_nis2_catalog.py` + `load_enisa_nis2_targets`):**
   - Lädt deterministisch (mit lokalem Download-Cache in `.work/downloads/` und hart gepinntem SHA-256):
     1. Amtliche deutsche Fassung der **Durchführungsverordnung (EU) 2024/2690** (EUR-Lex, ELI `http://data.europa.eu/eli/reg_impl/2024/2690/oj`, Anhang Kapitel `1` bis `13` mit Unterpunkten `1.1`, `1.2`, `2.1`, …, `13.2`).
     2. **ENISA Technical Implementation Guidance v1.0** (`https://www.enisa.europa.eu/sites/default/files/2025-06/ENISA_Technical_implementation_guidance_on_cybersecurity_risk_management_measures_version_1.0.pdf`, Juni 2025) für `guidance`-Hinweise, `assessment-objective` (*Examples of evidence*) und die offiziellen Mapping-Tabellen (ISO 27001:2022, NIST CSF 2.0, ggf. nationale Frameworks) als OSCAL `links`/`props`.
   - Erzeugt `kataloge/enisa-nis2-2024-2690-oscal-catalog.json` (OSCAL `1.2.2`, deterministische UUIDv5s unter Namespace `"grundschutz-plus-plus.catalog.enisa-nis2-2024-2690"`, `back-matter.resources` mit beiden Original-URLs + SHA-256-Hashes).
   - Prüft per Test: keine leeren Statements, lückenlose Kapitelnummern `1`–`13`, stabiles Re-Run-Ergebnis.
3. **ISO/IEC 27001:2022 + 27002:2022 (`iso27001_2022_units.py` + `prepare_iso27001_local_corpus.py`):**
   - `ISO27001_2022_UNITS` definiert statisch alle **123 Einheiten**:
     - **30 Klauseln:** `4.1`, `4.2`, `4.3`, `4.4`, `5.1`, `5.2`, `5.3`, `6.1.1`, `6.1.2`, `6.1.3`, `6.2`, `6.3`, `7.1`, `7.2`, `7.3`, `7.4`, `7.5.1`, `7.5.2`, `7.5.3`, `8.1`, `8.2`, `8.3`, `9.1`, `9.2.1`, `9.2.2`, `9.3.1`, `9.3.2`, `9.3.3`, `10.1`, `10.2`.
     - **93 Annex-A-Controls:** `A.5.1`–`A.5.37` (37), `A.6.1`–`A.6.8` (8), `A.7.1`–`A.7.14` (14), `A.8.1`–`A.8.34` (34).
     - Jede Einheit trägt ein eigenes, frei formuliertes deutsches Kurzthema (`thema_de`, 2–6 Wörter, z. B. `4.1` → `"Kontext der Organisation"`, `6.1.2` → `"Informationssicherheits-Risikobeurteilung"`, `A.5.1` → `"Richtlinien zur Informationssicherheit"`, `A.8.2` → `"Privilegierte Zugriffsrechte"`).
   - `scripts/prepare_iso27001_local_corpus.py` akzeptiert vom Lizenznehmer wahlweise einen lokalen OSCAL-Katalog, JSON/CSV oder Text/PDF-Extrakt für ISO 27001 + 27002, disambiguiert IDs (ein nacktes `"5.1"` ohne Sektionsangabe `clause` vs. `annex-a` wirft einen harten `ValueError`!), prüft Vollständigkeit aller 123 IDs und schreibt ausschließlich nach `.work/inputs/iso27001_2022_corpus.json`.
   - `.gitignore` im Repo-Root und in `Gpp-ai-tool/` ergänzen um `.work/`, `*iso27001*corpus*`, `*iso27002*corpus*`.

---

### Paket C — Generische OSCAL-Mapping-Engine & Maker-Checker-Pipeline (`implement-mapping-pipeline`)

**Betroffene & neue Dateien:**
- `Gpp-ai-tool/src/utils/oscal_mapping.py` (generalisieren über `MappingTargetSpec`, 100 % abwärtskompatibel für `to_oscal_mapping_collection`)
- `Gpp-ai-tool/src/pipeline/stage_standard_mapping.py` (neu: generische 3-Pass-Engine für `iso27001`, `c5`, `enisa-nis2`)
- `Gpp-ai-tool/src/main.py` (neuer Stage `stage_standard_mapping` + CLI-Optionen `--target {iso27001,c5,enisa-nis2,all}`, `--limit N`, `--fresh`, `--version-date`)
- `Dokumentation/namespaces/gpp_enhancement_props.md` (Dokumentation von `matching-direction: ziel-seitig` und `target-section`)
- `Gpp-ai-tool/tests/fixtures/mapping_checker_torture.json` & `Gpp-ai-tool/tests/test_stage_standard_mapping.py`

**Ablauf von `stage_standard_mapping.py` (identisch für alle 3 Zielstandards):**
1. **Vorab-Kostenrechnung (`estimate_mapping_cost`):**
   - Berechnet vor dem ersten API-Call anhand der realen Zeichen-/Tokenlängen des GS++-Korpus und des Zielkorpus die erwartete Call-Zahl, Input-/Cached-/Output-Tokens und geschätzten USD-Kosten pro Modell und loggt sie nach `stderr`.
2. **Resumables Laufverzeichnis (`.work/mappings/<target>-<spec_hash12>/`):**
   - `spec_hash12` ist der SHA-256-Präfix über `(gpp_catalog_sha256, target_corpus_sha256, prompt_versions, schema_versions, worker_model, judge_model)`.
   - Jede Arbeitseinheit speichert ihr Ergebnis sofort atomar als JSON-Zeile (`maker_gpp.jsonl`, `maker_target.jsonl`, `checker.jsonl`, `relations.jsonl`) mit deterministischem `unit_key`. Bei Neustart werden bereits mit `status="ok"` gespeicherte `unit_key`s übersprungen (`--fresh` startet ein neues Verzeichnis).
   - **Idempotenz-Beweis (als Modul-Kommentar + Unit-Test):** (a) Abbruch mitten im Lauf + Neustart ruft für erledigte Batches 0-mal das LLM auf; (b) Zweitlauf nach Abschluss macht 0 API-Calls und erzeugt bei gleichem `--version-date` byte-identisches OSCAL-JSON.
3. **Pass 1 — Bidirektionaler Maker (`role="worker"` → `gemini-4-hydrogen`, `thinking_level="medium"`):**
   - Wiederverwendet `build_gpp_match_contexts(catalog_json)` aus `stage_ed23_anforderungen.py` (liefert 1.001 Controls mit aufgelösten `{{ insert: param }}`-Werten, Guidance und Geschwister-Titeln derselben Praktik als Negativkontext).
   - **Pass 1a (`gpp-seitig`):** `system_instruction` = Maker-Regeln + kompakter Zielkorpus (`>= 4.096` Tokens). `run_pool` über 5er-Batches der 1.001 GS++-Controls (201 Calls; Call 0 wärmt den Cache).
   - **Pass 1b (`ziel-seitig`):** `system_instruction` = Maker-Regeln + kompakter GS++-Korpus (1.001 Controls, ~115k Tokens). `run_pool` über 5er-Batches der Ziel-Controls (25 Calls für ISO, ~16 Calls für NIS2, 126 Calls für C5; Call 0 wärmt den Cache).
   - **Deterministischer Merge & Halluzinationsfilter:** Verwirft jede vom Modell zurückgegebene ID, die nicht im gesendeten GS++- bzw. Ziel-ID-Set existiert (Core-Regel!), dedupliziert Paare `(gpp_id, target_id)` und setzt `matching-direction` auf `"gpp-seitig"`, `"ziel-seitig"` oder `"beide"`. Maker-Outputs bleiben unverändert in `maker_*.jsonl`.
4. **Pass 2 — Unabhängiger Checker je GS++-Control (`role="judge"` → `gemini-4-neon`, `thinking_level="high"`):**
   - Eigener Checker-Prompt, eigenes Schema, strenge Prüfer-Persona.
   - `system_instruction` (`>= 4.096` Tokens mit Prüfregeln, Negativbeispielen und Subsumtionskriterien, damit auch der Neon-Prefix cached!).
   - Ein Call je GS++-Control mit mindestens einem Kandidaten: erhält das vollständige GS++-Control (Statement, Guidance, Geschwister-Controls der Praktik) sowie den vollständigen Text aller für dieses Control nominierten Zielkandidaten + die Roh-Begründung des Makers.
   - Gibt pro Kandidat ein unveränderliches Urteil in `checker.jsonl` zurück: `urteil: "bestaetigt" | "abgelehnt" | "unsicher"` + `pruefnotiz`.
   - Nur `"bestaetigt"` geht in Pass 3; `"unsicher"` landet vollständig in `.work/mappings/.../unsicher_review.json` zur manuellen Fachprüfung (niemals still durchgewunken oder gelöscht).
5. **Pass 3 — Familien-Relationsbestimmung & finale deutsche Begründung (`role="judge"` → `gemini-4-neon`, `thinking_level="high"`):**
   - Wendet die Lehre aus Issue #37 (`stage_ed23_relationen.py`) an: bewertet alle bestätigten Ziel-Treffer eines GS++-Controls **gemeinsam als Familie**, verhindert widersprüchliche `equal-to`/`superset-of`-Urteile und erzwingt die **Subsumtionsregel** (hat GS++ eine Zusatzpflicht/Phase/Rolle außerhalb des Ziels UND das Ziel eine Zusatzpflicht außerhalb von GS++ → zwingend `intersects-with`).
   - Erzeugt prägnante deutsche `begruendung` (1–2 Sätze, sachlich-funktional; im `iso27001`-Modus mit explizitem Zitatverbot + nachgeschaltetem `assert_no_verbatim_iso_leak`).
6. **Deterministischer OSCAL-1.2.2-Export (`utils/oscal_mapping.py`):**
   - Generalisiert über `MappingTargetSpec`:
     - `iso27001`: UUIDv5-Namespace `"grundschutz-plus-plus.mapping.iso27001-2022"`, `target-resource` = `"urn:iso:std:iso-iec:27001:ed-3:2022"`, Output `hilfsdateien/gpp_iso27001_2022_mapping.json`.
     - `c5`: UUIDv5-Namespace `"grundschutz-plus-plus.mapping.c5-2026"`, `target-resource` = gepinnte URL + SHA-256 von `kataloge/c5-2026-oscal-catalog.json`, Output `hilfsdateien/gpp_c5_2026_mapping.json`.
     - `enisa-nis2`: UUIDv5-Namespace `"grundschutz-plus-plus.mapping.enisa-nis2-2024-2690"`, `target-resource` = gepinnte URL + SHA-256 von `kataloge/enisa-nis2-2024-2690-oscal-catalog.json`, Output `hilfsdateien/gpp_enisa_nis2_mapping.json`.
   - Bestehendes `to_oscal_mapping_collection(...)` bleibt als dünner Wrapper für ED23 erhalten, sodass alle bestehenden Tests in `test_stage_ed23_anforderungen.py` unverändert grün bleiben.
7. **Torture-Tests (`tests/test_stage_standard_mapping.py` + `tests/fixtures/mapping_checker_torture.json`):**
   - Prüft mindestens 5 gezielte Fehlerfälle deterministisch:
     1. Modell erfindet nicht-existente Ziel-ID (`A.9.99` / `ois-99-01b`) → vom ID-Filter verworfen.
     2. Uneindeutige ISO-ID `"5.1"` ohne Sektionskontext → vom Importer abgelehnt.
     3. Nachbar-Control-Verwechslung / `unsicher`-Urteil des Checkers → landet in `unsicher_review.json`, **nicht** im OSCAL-Export.
     4. Unzulässiges `relationship`-Vokabular → Fallback/Fehlerbehandlung greift sauber.
     5. `remarks` enthält 8+ Wörter Original-ISO-Wortlaut aus lokalem Test-Fixture → `assert_no_verbatim_iso_leak` blockiert den Export mit `ValueError`.

---

### Paket D — Zentrale, DRY Multi-Standard-Anzeige in `GS++-oscal-app` (`integrate-oscal-app-ui`)

**Architektur-Befund im Bestand:**
Aktuell sind `buildEd23MapFromOscal`, `buildBsiItgsMapFromOscal`, `loadED23Map`, `renderED23Table` und `showED23` **vierfach per Copy-Paste dupliziert** in:
1. `GS++-oscal-app/GSpp-Viewer.html` (Zeilen 705, 922–1030, 2100–2103)
2. `GS++-oscal-app/pruefung_ap_ar.html` (Zeilen 562, 1921, 2250–2267)
3. `GS++-oscal-app/ssp_ausfuellen.html` (Zeilen 833, 2496–2597)
4. `GS++-oscal-app/ssp_generator.html` (Zeilen 918, 1644–1726, 5757)
*(Ausnahme: `Baustein_2_Profile.html` nutzt `ed23-anforderungen` in Zeilen 797–842 für die ED23-PDF-Baustein-zu-Profil-Übersetzung und bleibt dafür unverändert.)*

**Präzise Änderungen:**
1. **Quellen-Registrierung in `GS++-oscal-app/gpp-core.js` (`GPP_RELEASE_MANIFESTS[0].sources`, ab Zeile 510) & `config.html`:**
   - Neue gepinnte Quellen-Keys aufnehmen:
     - `"enisa-nis2-katalog"` → `.../kataloge/enisa-nis2-2024-2690-oscal-catalog.json`
     - `"iso27001-mapping"` → `.../hilfsdateien/gpp_iso27001_2022_mapping.json`
     - `"c5-mapping"` → `.../hilfsdateien/gpp_c5_2026_mapping.json`
     - `"enisa-nis2-mapping"` → `.../hilfsdateien/gpp_enisa_nis2_mapping.json`
   - `Gpp-ai-tool/scripts/check_pins.py` erweitern: prüft Commit-/Hash-Konsistenz auch für die neuen Katalog- und Mapping-Quellen (sobald die generierten Dateien im Repo liegen; fehlende optionale Mapping-Dateien vor dem ersten Live-Lauf sauber kennzeichnen).
2. **Zentrales Modul `gppMappings` in `GS++-oscal-app/gpp-core.js`:**
   - Unterstützt die vier Standard-Registerkarten in einheitlicher Struktur:
     - `ed23`: **BSI Ed. 2023** (merged wie bisher `ed23-anforderungen` [Quelle `Tool`] + `itgs-gspp-mapping` [Quelle `BSI`], inkl. `Sätze`-Spalte).
     - `iso27001`: **ISO 27001/27002:2022** (lädt ausschließlich `iso27001-mapping` — **kein** BSI-Mapping! Spalten: `Klausel / Control` mit Badge `Klausel` vs. `Annex A`, `Thema`, `OSCAL-Relation` + Richtungs-Tooltip, `Begründung`).
     - `c5`: **BSI C5:2026** (lädt `c5-mapping`; Spalten: `C5-Kriterium` z. B. `OIS-01-01B`, `Bereich & Typ` [`Basic` / `Additional`], `OSCAL-Relation`, `Begründung`, plus aufklappbarer Original-Kriterientext aus `c5-katalog` bei Klick).
     - `enisa-nis2`: **ENISA NIS2** (lädt `enisa-nis2-mapping`; Spalten: `DVO-Punkt` z. B. `2.1.2`, `Anforderung`, `OSCAL-Relation`, `Begründung`, plus aufklappbarer Originaltext & ENISA-Guidance aus `enisa-nis2-katalog`).
   - **Fehlertoleranz & Sicherheit:**
     - Lazy-Loading beim ersten Aufklappen (oder einmaliger nicht-blockierender Prefetch); liefert eine Quelle `404` oder ist lokal noch nicht generiert, zeigt das Tab sauber `"Mapping-Datei noch nicht geladen / nicht vorhanden"` statt die App beim Start zu blockieren.
     - Alle aus JSON gerenderten Strings (`id`, `label`, `relationship`, `remarks`, Katalog-Statements) laufen strikt durch HTML-Escaping (`gppEsc`) — **kein** ungeprüftes `innerHTML` mit Katalogdaten (XSS-Schutz).
3. **Einbau in die 4 Apps (`GSpp-Viewer.html`, `pruefung_ap_ar.html`, `ssp_ausfuellen.html`, `ssp_generator.html`):**
   - Ersetzt den duplizierten ED23-Code durch Aufrufe an `gppMappings.renderControlBar(controlId, options)` (kompakte Pill-Leiste `[ED23] [ISO 27001/2] [C5:2026] [ENISA NIS2]` mit Treffer-Badges nach dem Laden und umschaltbarem Tabellen-Container direkt unter dem Control).
4. **Zusatzfunktion in `GSpp-Viewer.html`:**
   - **Quick-Select Katalog:** `kataloge/enisa-nis2-2024-2690-oscal-catalog.json` neben `c5-2026-oscal-catalog.json` im Schnelllade-Menü anbieten.
   - **Standard-Filter / Rückwärtssuche in der Filterleiste:** Dropdown `Mapping-Filter` (`Alle Controls`, `Mit ISO 27001/2-Mapping`, `Ohne ISO 27001/2-Mapping`, analog für `C5:2026`, `ENISA NIS2`, `ED23`) **plus** Volltext-Treffer auf gemappte Ziel-IDs im Suchfeld (wer `"A.8.2"`, `"6.1.2"`, `"OIS-01"` oder `"2.1"` eingibt, findet sofort alle zugehörigen GS++-Controls!).
5. **Versionierung, Paketierung & Playwright-Regression:**
   - Sichtbare Versionsnummern erhöhen: `GPP_CORE_VERSION` in `gpp-core.js` sowie die Build-Versionsanzeige in `GSpp-Viewer.html`, `pruefung_ap_ar.html`, `ssp_ausfuellen.html`, `ssp_generator.html` und `config.html`.
   - Offline-Playwright-Tests in `GS++-oscal-app/tests/regression.spec.mjs` ergänzen: Mock-Routen für `gpp_iso27001_2022_mapping.json`, `gpp_c5_2026_mapping.json` und `gpp_enisa_nis2_mapping.json` (inkl. XSS-Payload-Probe im `remarks`-Feld!), Tab-Wechsel am Control, Rückwärtssuche nach `"A.8.2"` im Viewer sowie graceful `404`-Fallback.
   - `GS++-oscal-app/GS++-oscal-app.zip` neu bauen, sodass ZIP-Inhalt und Einzeldateien synchron sind.

---

### Paket E — Live-Generierung der Mapping-Artefakte & Endabnahme (`generate-mappings-and-verify`)
- `kataloge/enisa-nis2-2024-2690-oscal-catalog.json` deterministisch erzeugen und per `oscal-schema-validator`-Logik / Unit-Test validieren.
- Mit gesetzten GCP-Credentials (`GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION=eu`):
  1. Smoke-Run (`--limit 5`) je Zielstandard prüfen: Loggt `usage_report()` `cached_tokens > 0` auf Hydrogen und Neon? Sind alle IDs valide?
  2. Voll-Lauf für `c5` und `enisa-nis2` (Quellkataloge liegen im Repo vor) sowie — sobald `.work/inputs/iso27001_2022_corpus.json` lokal bereitgestellt ist — für `iso27001`.
  3. SHA-256-Pins in `gpp-core.js` und `Gpp-ai-tool/src/config.py` eintragen, `check_pins.py` grün prüfen, `GS++-oscal-app.zip` aktualisieren, committen und auf alle konfigurierten Remotes des Feature-Branches pushen.

---

## 5. Vorab-Token- und Kostenschätzung (Gemini 4 Hydrogen + Neon)

Preisbasis (Stand Gemini 4 Agent Platform):
- **Maker (`gemini-4-hydrogen`, `medium`):** Input `$1.50`/1M, Cached Prefix `$0.075`/1M (95 % Rabatt ab 4.096 Tokens nach Warm-up Call 0), Output inkl. Thinking `$7.50`/1M.
- **Checker & Relationen (`gemini-4-neon`, `high`):** Input `$3.00`/1M, Cached Prefix `$0.15`/1M, Output inkl. Thinking `$15.00`/1M.

| Zielstandard | Einheiten (GS++ × Ziel) | Pass 1a+1b Maker (`hydrogen`) | Pass 2 Checker (`neon`, je GS++-Control) | Pass 3 Relationen (`neon`, je GS++-Control) | Summe PayGo (ca.) | Mit Batch-Tier (-50 %, ca.) |
|---|---|---|---|---|---|---|
| **ISO/IEC 27001 & 27002:2022** | `1.001 × 123` | ~226 Calls · ca. `$12` | ~850 Calls · ca. `$38` | ~750 Calls · ca. `$25` | **ca. `$75`** | **ca. `$38`** |
| **ENISA NIS2 (DVO 2024/2690)** | `1.001 × ~75` | ~217 Calls · ca. `$11` | ~700 Calls · ca. `$30` | ~600 Calls · ca. `$20` | **ca. `$61`** | **ca. `$31`** |
| **BSI C5:2026** | `1.001 × 629` | ~327 Calls · ca. `$21` | ~900 Calls · ca. `$45` | ~800 Calls · ca. `$30` | **ca. `$96`** | **ca. `$48`** |
| **Gesamt (alle 3 Komplett-Läufe)** | — | **ca. `$44`** | **ca. `$113`** | **ca. `$75`** | **ca. `$232`** | **ca. `$116`** |

*Smoke-Test (`--limit 5` Controls):* `< $0.50` pro Zielstandard. Alle Läufe sind über `.work/mappings/<target>-<hash>/` pro Einheit resumable — ein abgebrochener Lauf verliert keinen bereits bezahlten Call.

---

## 6. Empfohlene Umsetzungsreihenfolge (Abhängigkeiten)

1. **Paket A (`migrate-gemini4-client`)** und **Paket B (`build-target-catalogs`)** und **Paket D (`integrate-oscal-app-ui`)** sind auf Dateiebene disjunkt und können unabhängig voneinander umgesetzt und per Unit-/Playwright-Test verifiziert werden.
2. **Paket C (`implement-mapping-pipeline`)** setzt Paket A und Paket B voraus.
3. **Paket E (`generate-mappings-and-verify`)** setzt Paket C und Paket D voraus.

---

## 7. Adversariale Prüf-Checkliste für das Review-/Umsetzungsmodell (Neon)

Vor dem Start der Umsetzung (Plan-Review) und vor dem Abschluss jedes PR/Commits Punkt für Punkt gegen den echten Code verifizieren:

1. **Kein BSI-ISO-Mapping eingeschleust?** Weder in `Gpp-ai-tool` noch in `GS++-oscal-app/gpp-core.js` darf `ISO27001-AnnexA-to-GS++` referenziert, geladen oder angezeigt werden.
2. **ISO-ID-Kollision unmöglich?** Haben alle 93 Annex-A-Controls zwingend das Präfix `A.` (`A.5.1`–`A.8.34`), sodass `5.1`–`5.3` und `8.1`–`8.3` niemals mit den ISMS-Klauseln 5 und 8 kollidieren?
3. **Urheberrechts-Firewall dicht?** Ist `.work/` in `.gitignore`? Enthält `hilfsdateien/gpp_iso27001_2022_mapping.json` ausschließlich eigene `thema_de`-Labels und schlägt `assert_no_verbatim_iso_leak` im Unit-Test bei einem 8-Wort-Originalzitat zuverlässig an?
4. **C5-Eltern-Falle vermieden?** Extrahiert `load_c5_2026_targets` exakt die **629 Blatt-Kriterien** (und 0 der 168 leeren Eltern-Container wie `ois-01`), trägt `id-ref` die exakte Kleinschreibungs-ID aus dem Katalog (`ois-01-01b`) und enthält das Anzeige-Label den Eltern-Titel?
5. **Gemini-4-Linter sauber?** Liefert `check_gemini_usage_py.py Gpp-ai-tool` **0 Errors und 0 Warnings**? Ist `Today's date is ...` aus dem System-Prompt verschwunden? Wärmt `run_pool` Call 0 allein vor dem Fan-out auf? Laufen `worker` und `judge` phasenweise getrennt statt pro Control abwechselnd?
6. **Maker-Checker echt getrennt?** Bleibt der Maker-Output in `.work/mappings/.../maker_*.jsonl` unverändert, hat der Checker ein eigenes Schema mit `"unsicher"`-Option, und werden `"unsicher"`-Kandidaten in `unsicher_review.json` zurückgehalten statt publiziert?
7. **OSCAL-Richtung & Pins konsistent?** Ist `source` überall GS++ (`dc44ea4f...`, kein `refs/heads/main`) und beschreibt `relationship` überall GS++ relativ zum Zielstandard? Läuft `scripts/check_pins.py` ohne Fehler durch?
8. **UI XSS-sicher, offline-fähig & DRY?** Gibt es nur noch **eine** Mapping-Lade-/Renderlogik in `gpp-core.js`? Übersteht die UI fehlende Mapping-Dateien (`404`) ohne JS-Fehler und escaped sie bösartige HTML-Strings in `remarks`/`label` im Playwright-Test? Ist `GS++-oscal-app.zip` aktuell?
