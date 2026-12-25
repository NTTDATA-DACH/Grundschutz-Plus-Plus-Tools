"""Offline tests of the generic three-pass mapping engine (stage_standard_mapping) with a
scripted client: ID filter, checker gate, relation vocabulary, ISO leak guard, phase order,
resume/idempotence, deterministic export."""

import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest
from jsonschema import ValidationError, validate

from config import Settings
from constants import GPP_CATALOG_PIN_COMMIT, REPO_ROOT
from pipeline import stage_standard_mapping as stage
from pipeline.stage_ed23_anforderungen import build_gpp_match_contexts
from utils import target_catalogs as tc
from utils.iso27001_2022_units import ISO27001_2022_UNITS
from utils.oscal_mapping import STANDARD_SPECS, to_standard_mapping_collection
from utils.oscal_utils import validate_oscal

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "mapping_checker_torture.json").read_text(encoding="utf-8"))
MAPPING_SCHEMA = str(Path(REPO_ROOT) / "hilfsdateien" / "OSCAL_Schemas" / "oscal_mapping_schema.json")
C5_HREF = "https://raw.githubusercontent.com/NTT-Data-Deutschland-SE/Grundschutz-Plus-Plus-Tools/" + "a" * 40 + "/kataloge/c5-2026-oscal-catalog.json"
DATE = "2026-12-03"


def _settings(**over):
    return Settings(_env_file=None, TEST="true", MAX_CONCURRENT_AI_REQUESTS="3", **over)


def _gpp():
    return build_gpp_match_contexts(FIXTURE["gpp_catalog"])


def _c5():
    return [tc.TargetControl(**t) for t in FIXTURE["c5_targets"]]


class ScriptedClient:
    """Answers from the fixture tables by the ids it finds in the prompt; records every call.

    Like the real client it validates the answer against the schema (a schema violation is
    an exception) unless `validate_schema=False` simulates a response that slipped through.
    """

    def __init__(self, script=None, *, fail_on=None, validate_schema=True):
        self.script = script or FIXTURE
        self.calls = []
        self.fail_on = fail_on or (lambda label: False)
        self.validate_schema = validate_schema

    async def generate_validated_json_response(self, prompt, json_schema, request_context_log="", *,
                                               system_instruction=None, role="worker", thinking=None,
                                               max_output_tokens=None):
        label = request_context_log
        self.calls.append({"label": label, "role": role, "system": system_instruction, "prompt": prompt})
        if self.fail_on(label):
            raise RuntimeError(f"503 unavailable (scripted) for {label}")
        kind = re.search(r"-(1a|1b|2|3)-", label).group(1)
        if kind in ("1a", "1b"):
            table = self.script["maker_gpp" if kind == "1a" else "maker_target"]
            key = "control_id" if kind == "1a" else "ziel_id"
            ids = re.findall(r"^### (\S+) —", prompt, re.M)
            response = {"ergebnisse": [{key: i, "treffer": table.get(i, [])} for i in ids]}
        else:
            control = re.search(r"^GS\+\+-Control (\S+) —", prompt, re.M).group(1)
            tag, list_key, table = ("K", "urteile", self.script["checker"]) if kind == "2" else ("P", "paare", self.script["relations"])
            default = ({"urteil": "bestaetigt", "pruefnotiz": "Kernpflicht deckt sich."} if kind == "2"
                       else {"relationship": "intersects-with", "begruendung": "Beide Seiten decken sich teilweise."})
            targets = re.findall(rf"^\[{tag}\d+\] (\S+) —", prompt, re.M)
            response = {list_key: [{"nr": n, **table.get(f"{control}|{t}", default)}
                                   for n, t in enumerate(targets, start=1)]}
        if self.validate_schema:
            validate(instance=response, schema=json_schema)
        return response

    def usage_report(self, label="run"):
        return {}


async def _run(tmp_path, client, **over):
    kwargs = dict(
        gpp=_gpp(), targets=_c5(), target_corpus_sha="t" * 64, settings=_settings(),
        client_factory=lambda: client, version_date=DATE, work_dir=tmp_path / "work",
        output_path=tmp_path / "out" / "gpp_c5_2026_mapping.json", href=C5_HREF,
    )
    kwargs.update(over)
    return await stage.run_target_mapping("c5", **kwargs)


def _maps(path):
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    return doc, doc["mapping-collection"]["mappings"][0]["maps"]


def _prop(props, name):
    return next(p["value"] for p in props if p["name"] == name)


# ── the torture run ───────────────────────────────────────────────────────────────────────

async def test_torture_run_filters_ids_holds_back_unsicher_and_exports_valid_oscal(tmp_path):
    client = ScriptedClient()
    result = await _run(tmp_path, client)
    assert result.complete and result.published
    doc, maps = _maps(result.output_path)

    published = [[m["sources"][0]["id-ref"], m["targets"][0]["id-ref"], m["relationship"],
                  _prop(m["props"], "matching-direction")] for m in maps]
    assert published == FIXTURE["expected_published"]

    # Case 1: invented ids (ois-99-01b, A.9.99, GC.9.9) never get past the ID filter.
    assert result.counts["verworfene_ids"] == FIXTURE["expected_discarded_ids"]
    text = Path(result.output_path).read_text(encoding="utf-8")
    for invented in ("ois-99-01b", "A.9.99", "GC.9.9"):
        assert invented not in text
    # An id returned in another case is mapped back to the exact catalog id.
    assert all(m["targets"][0]["id-ref"] == m["targets"][0]["id-ref"].lower() for m in maps)

    # Case 3: `unsicher` is held back for a human, `abgelehnt` (neighbour mix-up) is dropped.
    review = json.loads((result.run_dir / "unsicher_review.json").read_text(encoding="utf-8"))["paare"]
    assert [[r["gpp_id"], r["target_id"]] for r in review] == FIXTURE["expected_review"]
    assert review[0]["grund"] == "Checker-Urteil unsicher" and review[0]["pruefnotiz"]
    assert ["GC.1.1", "ois-01-02b"] not in [p[:2] for p in published]
    assert ["GC.1.2", "ois-01-01b"] not in [p[:2] for p in published]
    assert result.counts["urteil_bestaetigt"] == 3 and result.counts["urteil_unsicher"] == 1
    assert result.counts["urteil_abgelehnt"] == 1

    # OSCAL: schema-valid, GS++ is the source at the pinned commit, label carries the parent title.
    assert validate_oscal(str(result.output_path), MAPPING_SCHEMA)
    mapping = doc["mapping-collection"]["mappings"][0]
    assert GPP_CATALOG_PIN_COMMIT in mapping["source-resource"]["href"]
    assert "refs/heads" not in text and "/main/control_layer" not in text
    assert mapping["target-resource"]["href"] == C5_HREF
    first = maps[0]["targets"][0]
    assert _prop(first["props"], "label") == "OIS-01-01B — Information Security Management System (ISMS) [basic]"
    assert _prop(first["props"], "target-section") == "basic"
    assert doc["mapping-collection"]["metadata"]["version"] == DATE
    hashes = [r["rlinks"][0].get("hashes") for r in doc["mapping-collection"]["back-matter"]["resources"]]
    assert hashes[0][0]["algorithm"] == "SHA-256"


async def test_maker_output_stays_untouched_and_checker_has_its_own_schema(tmp_path):
    client = ScriptedClient()
    result = await _run(tmp_path, client)
    maker_lines = (result.run_dir / "maker_gpp.jsonl").read_text(encoding="utf-8").splitlines()
    raw = [json.loads(line) for line in maker_lines]
    # The raw maker answer is stored verbatim, invented ids included, next to the filtered view.
    assert any(h["id"] == "ois-99-01b" for r in raw for b in r["raw"]["ergebnisse"] for h in b["treffer"])
    assert not any(h["id"] == "ois-99-01b" for r in raw for hits in r["treffer"].values() for h in hits)
    checker = [json.loads(line) for line in (result.run_dir / "checker.jsonl").read_text(encoding="utf-8").splitlines()]
    assert {v["urteil"] for c in checker for v in c["urteile"]} == {"bestaetigt", "abgelehnt", "unsicher"}
    assert stage.CHECKER_SCHEMA["properties"]["urteile"]["items"]["properties"]["urteil"]["enum"] == [
        "bestaetigt", "abgelehnt", "unsicher"]
    assert stage.CHECKER_SCHEMA != stage.MAKER_GPP_SCHEMA
    # The checker reads the maker's rationale as a hint and sees the full candidate text.
    check_call = next(c for c in client.calls if "-2-GC.1.1" in c["label"])
    assert "Begründung des Vorschlagenden" in check_call["prompt"]
    assert "The cloud service provider maintains" in check_call["prompt"]
    assert "Nachbar-Maßnahmen" in check_call["prompt"] and "GC.1.2" in check_call["prompt"]


async def test_one_model_per_phase_and_static_cacheable_prefix(tmp_path):
    client = ScriptedClient()
    await _run(tmp_path, client)
    kinds = [re.search(r"-(1a|1b|2|3)-", c["label"]).group(1) for c in client.calls]
    assert kinds == sorted(kinds, key=["1a", "1b", "2", "3"].index)       # never interleaved
    roles = [c["role"] for c in client.calls]
    assert roles == ["worker"] * roles.count("worker") + ["judge"] * roles.count("judge")
    for kind, role in (("1a", "worker"), ("1b", "worker"), ("2", "judge"), ("3", "judge")):
        calls = [c for c, k in zip(client.calls, kinds) if k == kind]
        assert calls and {c["role"] for c in calls} == {role}
        assert len({c["system"] for c in calls}) == 1                      # identical prefix per phase
    a = next(c for c, k in zip(client.calls, kinds) if k == "1a")
    b = next(c for c, k in zip(client.calls, kinds) if k == "1b")
    assert "ois-01-01b | OIS-01-01B" in a["system"] and "ois-01-01b" not in a["prompt"]   # corpus in the prefix
    assert "GC.1.1 | " in b["system"] and "### ois-01-01b" in b["prompt"]                  # item last
    import datetime
    for call in client.calls:
        assert datetime.date.today().isoformat() not in call["system"]


# ── resume and idempotence ────────────────────────────────────────────────────────────────

async def test_abort_and_restart_never_repeats_a_finished_unit(tmp_path):
    first = ScriptedClient(fail_on=lambda label: "-2-GC.1.2" in label)
    with pytest.raises(stage.IncompleteRunError):
        await _run(tmp_path, first)
    assert not (tmp_path / "out" / "gpp_c5_2026_mapping.json").exists()     # nothing published
    done_labels = {c["label"] for c in first.calls} - {c["label"] for c in first.calls if "-2-GC.1.2" in c["label"]}

    second = ScriptedClient()
    result = await _run(tmp_path, second)
    assert result.complete
    second_labels = [c["label"] for c in second.calls]
    assert not set(second_labels) & done_labels                              # (a) 0 calls for finished units
    assert any("-2-GC.1.2" in label for label in second_labels)
    assert all(re.search(r"-(2|3)-", label) for label in second_labels)      # the maker is not asked again


async def test_second_run_makes_no_call_and_is_byte_identical(tmp_path):
    result = await _run(tmp_path, ScriptedClient())
    first_bytes = Path(result.output_path).read_bytes()

    def no_client():
        raise AssertionError("a finished run must not construct a client")

    again = await _run(tmp_path, None, client_factory=no_client)
    assert again.api_calls == 0 and again.complete
    assert Path(again.output_path).read_bytes() == first_bytes               # (b) same date, same bytes
    other_day = await _run(tmp_path, None, client_factory=no_client, version_date="2026-12-24")
    assert Path(other_day.output_path).read_bytes() != first_bytes
    assert _maps(other_day.output_path)[1] == json.loads(first_bytes)["mapping-collection"]["mappings"][0]["maps"]


async def test_torn_checkpoint_line_is_redone_and_fresh_starts_over(tmp_path):
    result = await _run(tmp_path, ScriptedClient())
    path = result.run_dir / "relations.jsonl"
    lines = path.read_text(encoding="utf-8").splitlines()
    path.write_text("\n".join(lines[:-1]) + "\n" + lines[-1][: len(lines[-1]) // 2], encoding="utf-8")
    client = ScriptedClient()
    await _run(tmp_path, client)
    assert len(client.calls) == 1 and "-3-" in client.calls[0]["label"]

    fresh = ScriptedClient()
    again = await _run(tmp_path, fresh, fresh=True)
    assert again.run_dir == result.run_dir and len(fresh.calls) > 1
    assert result.run_dir.with_name(result.run_dir.name + ".alt-1").exists()   # paid results are kept


async def test_limit_is_a_smoke_run_that_never_overwrites_the_published_file(tmp_path):
    result = await _run(tmp_path, ScriptedClient(), limit=2)
    assert result.complete and not result.published
    assert result.output_path.parent == result.run_dir
    assert not (tmp_path / "out").exists()
    assert result.counts["gpp_controls"] == 2


def test_run_directory_hash_follows_every_decision_relevant_input():
    base = stage.compute_spec_hash("c5", "g" * 64, "t" * 64, _settings())[0]
    assert stage.compute_spec_hash("c5", "g" * 64, "t" * 64, _settings())[0] == base
    assert stage.compute_spec_hash("c5", "x" * 64, "t" * 64, _settings())[0] != base
    assert stage.compute_spec_hash("c5", "g" * 64, "x" * 64, _settings())[0] != base
    assert stage.compute_spec_hash("c5", "g" * 64, "t" * 64, _settings(GEMINI_JUDGE_MODEL="gemini-4-hydrogen"))[0] != base
    assert stage.compute_spec_hash("c5", "g" * 64, "t" * 64, _settings(GEMINI_MODEL="other"))[0] != base
    assert stage.compute_spec_hash("enisa-nis2", "g" * 64, "t" * 64, _settings())[0] != base


# ── relation vocabulary (case 4) ──────────────────────────────────────────────────────────

def _with_relation(value):
    script = json.loads(json.dumps(FIXTURE))
    script["relations"]["GC.1.2|sp-01-01b"] = {"relationship": value, "begruendung": "Deckt sich irgendwie."}
    return script


async def test_invalid_relationship_fails_the_unit_and_publishes_nothing(tmp_path):
    with pytest.raises(stage.IncompleteRunError):
        await _run(tmp_path, ScriptedClient(_with_relation("covers")))
    assert not (tmp_path / "out").exists()
    # The run resumes cleanly once the model answers within the vocabulary.
    result = await _run(tmp_path, ScriptedClient())
    assert [m["relationship"] for m in _maps(result.output_path)[1]] == ["superset-of", "intersects-with", "subset-of"]


async def test_invalid_relationship_that_slipped_the_schema_is_held_back_not_published(tmp_path):
    result = await _run(tmp_path, ScriptedClient(_with_relation("covers"), validate_schema=False))
    _, maps = _maps(result.output_path)
    assert ["GC.1.2", "sp-01-01b"] not in [[m["sources"][0]["id-ref"], m["targets"][0]["id-ref"]] for m in maps]
    review = json.loads((result.run_dir / "unsicher_review.json").read_text(encoding="utf-8"))["paare"]
    assert any(r["gpp_id"] == "GC.1.2" and "unzulässige Relation" in r["grund"] for r in review)
    assert {m["relationship"] for m in maps} <= set(stage.RELATIONSHIPS)


def test_export_refuses_anything_half_valid():
    spec = STANDARD_SPECS["c5"]
    good = {"gpp_id": "GC.1.1", "target_id": "ois-01-01b", "label": "L", "section": "basic",
            "relationship": "subset-of", "direction": "beide", "begruendung": "Passt."}
    kwargs = dict(version_date=DATE, target_href=C5_HREF)
    to_standard_mapping_collection(spec, [good], **kwargs)
    for bad in ({"relationship": "covers"}, {"relationship": "no-relationship"}, {"direction": "ed23-seitig"},
                {"begruendung": " "}):
        with pytest.raises(ValueError):
            to_standard_mapping_collection(spec, [{**good, **bad}], **kwargs)
    with pytest.raises(ValueError, match="doppelt"):
        to_standard_mapping_collection(spec, [good, dict(good)], **kwargs)
    with pytest.raises(ValueError, match="Datum"):
        to_standard_mapping_collection(spec, [good], version_date="heute", target_href=C5_HREF)
    # Namespaces are fixed: UUIDs differ per standard and never change between runs.
    a = to_standard_mapping_collection(spec, [good], **kwargs)
    b = to_standard_mapping_collection(STANDARD_SPECS["enisa-nis2"], [good], **kwargs)
    assert a == to_standard_mapping_collection(spec, [good], **kwargs)
    assert a["mapping-collection"]["uuid"] != b["mapping-collection"]["uuid"]


# ── ISO mode: own labels, no wording of the standard (case 5; case 2 at the importer) ─────

QUOTE = "muss für die Einheit den erfundenen Normsatz mit acht oder mehr Wörtern wörtlich festlegen"


def _iso_setup():
    rows = [{"id": u["id"], "section": u["section"], "title": f"Originaltitel der Norm zu {u['id']}",
             "statement": f"Die Organisation {QUOTE} ({u['id']}).", "guidance": ""}
            for u in ISO27001_2022_UNITS]
    doc = {"units": rows}
    return tc.iso_targets_from_corpus(doc), tc.iso_corpus_texts(doc)


def _iso_script(begruendung):
    return {
        "maker_gpp": {"GC.1.1": [{"id": "4.4", "begruendung": "ISMS aufbauen."}, {"id": "A.9.99", "begruendung": "erfunden"}],
                      "BER.2.1": [{"id": "A.8.2", "begruendung": "Privilegierte Rechte."}]},
        "maker_target": {"A.8.2": [{"id": "BER.2.1", "begruendung": "Privilegierte Rechte."}],
                         "8.2": [{"id": "GC.1.1", "begruendung": "Risikobeurteilung im ISMS."}]},
        "checker": {},
        "relations": {"GC.1.1|4.4": {"relationship": "equivalent-to", "begruendung": begruendung}},
    }


async def _run_iso(tmp_path, client):
    targets, texts = _iso_setup()
    return await stage.run_target_mapping(
        "iso27001", gpp=_gpp(), targets=targets, target_corpus_sha="i" * 64, settings=_settings(),
        client_factory=lambda: client, version_date=DATE, work_dir=tmp_path / "work",
        output_path=tmp_path / "out" / "gpp_iso27001_2022_mapping.json", iso_corpus_texts=texts,
    )


async def test_iso_export_has_prefixed_ids_own_labels_and_no_corpus_wording(tmp_path):
    client = ScriptedClient(_iso_script("Beide verlangen Aufbau und Betrieb eines Managementsystems in gleichem Umfang."))
    result = await _run_iso(tmp_path, client)
    doc, maps = _maps(result.output_path)
    pairs = {(m["sources"][0]["id-ref"], m["targets"][0]["id-ref"]): m for m in maps}
    assert set(pairs) == {("GC.1.1", "4.4"), ("GC.1.1", "8.2"), ("BER.2.1", "A.8.2")}
    # Clause 8.2 and Annex-A control A.8.2 are two different targets and stay apart.
    assert _prop(pairs[("GC.1.1", "8.2")]["targets"][0]["props"], "target-section") == "clause"
    assert _prop(pairs[("BER.2.1", "A.8.2")]["targets"][0]["props"], "target-section") == "annex-a"
    assert _prop(pairs[("BER.2.1", "A.8.2")]["targets"][0]["props"], "label") == "Privilegierte Zugriffsrechte"
    assert _prop(pairs[("BER.2.1", "A.8.2")]["props"], "matching-direction") == "beide"
    text = Path(result.output_path).read_text(encoding="utf-8")
    assert "Originaltitel" not in text and "erfundenen Normsatz" not in text and "A.9.99" not in text
    assert doc["mapping-collection"]["mappings"][0]["target-resource"]["href"] == "urn:iso:std:iso-iec:27001:ed-3:2022"
    assert validate_oscal(str(result.output_path), MAPPING_SCHEMA)
    # The standard's text is prompt-only: in no file of the run directory except ... none.
    for path in result.run_dir.iterdir():
        assert "erfundenen Normsatz" not in path.read_text(encoding="utf-8"), path.name
    assert "Zitatverbot" in next(c for c in client.calls if "-3-" in c["label"])["system"]
    assert "ISO27001-AnnexA-to-GS" not in Path(stage.__file__).read_text(encoding="utf-8")


async def test_iso_quote_in_begruendung_is_held_back_and_never_persisted(tmp_path):
    client = ScriptedClient(_iso_script(f"Das Kriterium sagt, die Organisation {QUOTE}."))
    result = await _run_iso(tmp_path, client)
    _, maps = _maps(result.output_path)
    assert ("GC.1.1", "4.4") not in {(m["sources"][0]["id-ref"], m["targets"][0]["id-ref"]) for m in maps}
    review = json.loads((result.run_dir / "unsicher_review.json").read_text(encoding="utf-8"))["paare"]
    assert any(r["target_id"] == "4.4" and "Leak-Guard" in r["grund"] for r in review)
    assert sum(1 for c in client.calls if "-3-GC.1.1" in c["label"]) == 2          # one retry, then held back
    for path in list(result.run_dir.iterdir()) + [result.output_path]:
        assert "erfundenen Normsatz" not in Path(path).read_text(encoding="utf-8"), path


async def test_final_leak_guard_blocks_the_export_fail_closed(tmp_path, monkeypatch):
    # Simulate the per-answer check being bypassed: the deterministic guard before the write still fires.
    monkeypatch.setattr(stage, "find_verbatim_leak", lambda text, index, window=8: None)
    client = ScriptedClient(_iso_script(f"Das Kriterium sagt, die Organisation {QUOTE}."))
    with pytest.raises(ValueError, match="GC.1.1.*remarks"):
        await _run_iso(tmp_path, client)
    assert not (tmp_path / "out").exists()


def test_ambiguous_bare_iso_id_is_rejected_by_the_importer():
    spec = importlib.util.spec_from_file_location(
        "prepare_iso27001_local_corpus", Path(__file__).resolve().parents[1] / "scripts" / "prepare_iso27001_local_corpus.py")
    prep = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = prep
    spec.loader.exec_module(prep)
    with pytest.raises(ValueError, match="ambiguous"):
        prep.rows_from_json([{"id": "5.1", "statement": "x"}], None)
    assert prep.rows_from_json([{"id": "5.1", "section": "annex-a", "statement": "x"}], None)[0]["id"] == "A.5.1"


# ── helpers ───────────────────────────────────────────────────────────────────────────────

def test_filter_maker_response_reports_missing_and_discarded():
    response = {"ergebnisse": [
        {"control_id": "GC.1.1", "treffer": [{"id": "OIS-01-01B", "begruendung": "a"}, {"id": "ois-01-01b", "begruendung": "dup"},
                                              {"id": "nope", "begruendung": "x"}]},
        {"control_id": "UNKNOWN", "treffer": [{"id": "ois-01-01b", "begruendung": "y"}]},
    ]}
    answered, missing, discarded = stage.filter_maker_response(
        response, "control_id", ["GC.1.1", "GC.1.2"], {"ois-01-01b": "ois-01-01b"})
    assert answered == {"GC.1.1": [{"id": "ois-01-01b", "begruendung": "a"}]}
    assert missing == ["GC.1.2"] and discarded == 1


def test_numbered_rejects_incomplete_or_duplicate_answers():
    ok = {"paare": [{"nr": 2, "x": "b"}, {"nr": 1, "x": "a"}]}
    assert [r["x"] for r in stage._numbered(ok, "paare", 2)] == ["a", "b"]
    for bad in ({"paare": [{"nr": 1}]}, {"paare": [{"nr": 1}, {"nr": 1}]}, {"paare": [{"nr": 1}, {"nr": 3}]}, {}):
        with pytest.raises(ValueError):
            stage._numbered(bad, "paare", 2)


def test_cost_estimate_is_computed_before_any_call_and_goes_to_stderr(capsys):
    estimate = stage.estimate_mapping_cost("c5", _gpp(), _c5(), _settings())
    err = capsys.readouterr().err
    assert "Kostenschätzung c5" in err and "gemini-4-hydrogen" in err and "gemini-4-neon" in err
    assert set(estimate["per_model"]) == {"gemini-4-hydrogen", "gemini-4-neon"}
    assert estimate["phases"]["pass1a_maker_gpp"]["calls"] == 1 and estimate["usd_total"] >= 0
    assert estimate["phases"]["pass2_checker"]["role"] == "judge"


def test_real_catalog_sizes_give_the_expected_call_counts():
    targets, _ = tc.load_c5_2026_targets()
    assert -(-len(targets) // 5) == 125        # pass 1b for C5
    nis2, _ = tc.load_enisa_nis2_targets()
    assert -(-len(nis2) // 5) == 33            # pass 1b for NIS2
    assert -(-123 // 5) == 25                  # pass 1b for ISO


# ── cheap modes: --check none / --check quick ─────────────────────────────────────────────

class QuickClient(ScriptedClient):
    """Adds the quick-check call: rejects every pair whose target id is in `reject`."""

    def __init__(self, reject=(), **kw):
        super().__init__(**kw)
        self.reject = set(reject)

    async def generate_validated_json_response(self, prompt, json_schema, request_context_log="", **kw):
        if "-q-" not in request_context_log:
            return await super().generate_validated_json_response(prompt, json_schema, request_context_log, **kw)
        self.calls.append({"label": request_context_log, "role": kw.get("role"), "thinking": kw.get("thinking"),
                           "system": kw.get("system_instruction"), "prompt": prompt})
        targets = [t.lower() for t in re.findall(r"^\[K\d+\] zu \S+: (\S+) \|", prompt, re.M)]
        response = {"urteile": [
            {"nr": n, "urteil": "abgelehnt" if t in self.reject else "bestaetigt",
             "relationship": "intersects-with" if t in self.reject else "subset-of",
             "begruendung": "Schnellprüfung: Kernpflicht geprüft."} for n, t in enumerate(targets, start=1)]}
        validate(instance=response, schema=json_schema)
        return response


async def test_check_none_publishes_maker_pairs_without_any_judge_call(tmp_path):
    client = ScriptedClient()
    result = await _run(tmp_path, client, check_mode="none")
    assert result.published and {c["role"] for c in client.calls} == {"worker"}
    doc, maps = _maps(result.output_path)
    assert validate_oscal(str(result.output_path), MAPPING_SCHEMA)
    assert maps and {m["relationship"] for m in maps} == {"intersects-with"}
    assert {_prop(m["props"], "check-status") for m in maps} == {"ungeprueft"}
    # a pair found only from the target side is left out while unverified
    assert "ziel-seitig" not in {_prop(m["props"], "matching-direction") for m in maps}
    assert result.counts["pruefung"] == "none"
    assert "OHNE vollständige Zweitprüfung" in json.dumps(doc, ensure_ascii=False)


async def test_check_quick_is_one_cheap_worker_pass_and_resumes_without_calls(tmp_path):
    first = await _run(tmp_path, ScriptedClient(), check_mode="none")
    _, unchecked = _maps(first.output_path)
    rejected = unchecked[0]["targets"][0]["id-ref"]

    client = QuickClient(reject=[rejected])
    result = await _run(tmp_path, client, check_mode="quick")
    quick_calls = [c for c in client.calls if "-q-" in c["label"]]
    assert quick_calls and len(quick_calls) == len(client.calls)        # maker results were reused
    assert {(c["role"], c["thinking"]) for c in quick_calls} == {("worker", "low")}
    doc, maps = _maps(result.output_path)
    assert validate_oscal(str(result.output_path), MAPPING_SCHEMA)
    assert rejected not in {m["targets"][0]["id-ref"] for m in maps if m["sources"] == unchecked[0]["sources"]}
    assert maps and {m["relationship"] for m in maps} == {"subset-of"}
    assert {_prop(m["props"], "check-status") for m in maps} == {"bestaetigt"}
    assert all(m["remarks"].startswith("Schnellprüfung") for m in maps)

    again = QuickClient(reject=[rejected])
    await _run(tmp_path, again, check_mode="quick")
    assert again.calls == []


async def test_check_quick_failure_publishes_nothing(tmp_path):
    client = QuickClient(fail_on=lambda label: False)
    await _run(tmp_path, ScriptedClient(), check_mode="none", output_path=tmp_path / "other.json")

    class Failing(QuickClient):
        async def generate_validated_json_response(self, prompt, json_schema, request_context_log="", **kw):
            if "-q-" in request_context_log:
                raise RuntimeError("503 (scripted)")
            return await super().generate_validated_json_response(prompt, json_schema, request_context_log, **kw)

    with pytest.raises(stage.IncompleteRunError):
        await _run(tmp_path, Failing(), check_mode="quick")
    assert not (tmp_path / "out" / "gpp_c5_2026_mapping.json").exists()
    assert client.calls == []


class SoftClient(QuickClient):
    """Quick check rejects everything in `reject`; the soft pass accepts whatever it is asked."""

    async def generate_validated_json_response(self, prompt, json_schema, request_context_log="", **kw):
        label = request_context_log
        if "-s1-" in label:      # soft candidate search for controls without any candidate
            self.calls.append({"label": label, "prompt": prompt})
            ids = re.findall(r"^### (\S+) —", prompt, re.M)
            return {"ergebnisse": [{"control_id": i, "treffer": [{"id": "ois-01-01b", "begruendung": "Teilaspekt."}]}
                                   for i in ids]}
        if "-s-" in label:
            self.calls.append({"label": label, "prompt": prompt, "system": kw.get("system_instruction")})
            n = len(re.findall(r"^\[K\d+\] zu ", prompt, re.M))
            return {"urteile": [{"nr": k, "urteil": "bestaetigt", "relationship": "subset-of",
                                 "begruendung": "Weich: deckt einen Teil ab."} for k in range(1, n + 1)]}
        return await super().generate_validated_json_response(prompt, json_schema, label, **kw)


async def test_soft_pass_adds_partial_matches_only_in_scope_and_marks_them(tmp_path):
    strict = await _run(tmp_path, SoftClient(), check_mode="quick")
    _, before = _maps(strict.output_path)
    victim = before[0]
    control, target = victim["sources"][0]["id-ref"], victim["targets"][0]["id-ref"]

    # a fresh work dir where the strict check rejects that target: without --soft the pair is gone
    client = SoftClient(reject=[target])
    result = await _run(tmp_path, client, check_mode="quick", work_dir=tmp_path / "w2", soft_scope=[control])
    _, maps = _maps(result.output_path)
    assert validate_oscal(str(result.output_path), MAPPING_SCHEMA)
    partial = [m for m in maps if _prop(m["props"], "check-status") == "teilweise"]
    assert partial and {m["sources"][0]["id-ref"] for m in partial} == {control}      # scope respected
    assert target in {m["targets"][0]["id-ref"] for m in partial}
    assert all(m["remarks"].startswith("Weich") for m in partial)
    assert "weicheren Prüfdurchgang" in json.dumps(_maps(result.output_path)[0], ensure_ascii=False)
    keys = [(m["sources"][0]["id-ref"], m["targets"][0]["id-ref"]) for m in maps]
    assert len(keys) == len(set(keys))                                                # no pair twice

    again = SoftClient(reject=[target])
    await _run(tmp_path, again, check_mode="quick", work_dir=tmp_path / "w2", soft_scope=[control])
    assert again.calls == []                                                          # fully resumable


def test_filter_maker_response_accepts_label_of_requested_control():
    uid = "_80351189-6ffc-495e-a995-6219b9704724"
    answered, missing, _ = stage.filter_maker_response(
        {"ergebnisse": [{"control_id": "GC.1.1", "treffer": [{"id": "A.5.1", "begruendung": "b"}]}]},
        "control_id", [uid], {"a.5.1": "A.5.1"}, {uid: "GC.1.1"},
    )
    assert missing == [] and answered[uid] == [{"id": "A.5.1", "begruendung": "b"}]
