"""Offline tests of the target-standard loaders, the ISO unit list / leak guard, the local
ISO importer and the checked-in ENISA NIS2 catalog."""

import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

from constants import REPO_ROOT
from utils import target_catalogs as tc
from utils import iso27001_2022_units as iso
from utils.oscal_utils import validate_oscal

TOOL_ROOT = Path(__file__).resolve().parents[1]


def _script(name):
    spec = importlib.util.spec_from_file_location(name, TOOL_ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def synthetic_iso_rows():
    """A complete fake corpus: invented wording, no standard text."""
    return [
        {"id": u["id"], "section": u["section"], "title": f"Kunsttitel {u['id']}",
         "statement": f"Die Organisation muss für Einheit {u['id']} den erfundenen Prüfsatz Nummer "
                      f"{n} mit Beleg, Frist, Rolle und Nachweis festlegen.",
         "guidance": ""}
        for n, u in enumerate(iso.ISO27001_2022_UNITS)
    ]


# ── ISO units ─────────────────────────────────────────────────────────────────────────────

def test_iso_unit_list_is_complete_and_collision_free():
    ids = [u["id"] for u in iso.ISO27001_2022_UNITS]
    assert len(ids) == 123 == len(set(ids))
    assert len(iso.CLAUSE_IDS) == 30 and iso.CLAUSE_IDS[0] == "4.1" and iso.CLAUSE_IDS[-1] == "10.2"
    assert len(iso.ANNEX_A_IDS) == 93
    assert all(i.startswith("A.") for i in iso.ANNEX_A_IDS)
    assert not any(i.startswith("A.") for i in iso.CLAUSE_IDS)
    per_chapter = {c: sum(1 for i in iso.ANNEX_A_IDS if i.split(".")[1] == c) for c in "5678"}
    assert per_chapter == {"5": 37, "6": 8, "7": 14, "8": 34}
    for unit in iso.ISO27001_2022_UNITS:
        assert 1 <= len(unit["thema_de"].split()) <= 6, unit
    # The very collision the prefix prevents: these numbers exist on both sides.
    assert {"5.1", "5.2", "5.3", "8.1", "8.2", "8.3"} <= set(iso.CLAUSE_IDS)
    assert {"A.5.1", "A.5.2", "A.5.3", "A.8.1", "A.8.2", "A.8.3"} <= set(iso.ANNEX_A_IDS)


@pytest.mark.parametrize("raw,section,expected", [
    ("A.5.1", None, "A.5.1"), ("A 5.1", None, "A.5.1"), ("a5.1", None, "A.5.1"),
    ("Annex A 8.34", None, "A.8.34"), ("Anhang A.6.8", None, "A.6.8"),
    ("5.1", "annex-a", "A.5.1"), ("5.1", "clause", "5.1"),
    ("6.1.2", None, "6.1.2"), ("4.1", None, "4.1"), ("5.37", None, "A.5.37"), ("10.2.", None, "10.2"),
])
def test_normalize_iso_id(raw, section, expected):
    assert iso.normalize_iso_id(raw, section) == expected


@pytest.mark.parametrize("raw,section", [
    ("5.1", None), ("8.2", None), ("7.4", None), ("6.2", None),   # ambiguous without section
    ("A.9.99", None), ("9.99", "annex-a"), ("11.1", None), ("A.5.1", "clause"), ("ois-01", None),
    ("5.1", "annex"),
])
def test_normalize_iso_id_rejects(raw, section):
    with pytest.raises(ValueError):
        iso.normalize_iso_id(raw, section)


def test_leak_guard_blocks_eight_word_quote_and_passes_paraphrase():
    corpus = ["Alpha beta gamma delta epsilon zeta eta theta iota kappa lambda."]
    quote = "Das Control verlangt: alpha BETA, gamma delta epsilon zeta eta theta — mehr nicht."
    with pytest.raises(ValueError, match="GC.1.1.*remarks"):
        iso.assert_no_verbatim_iso_leak([("GC.1.1", "remarks", quote)], corpus)
    seven = "alpha beta gamma delta epsilon zeta eta und dann etwas anderes"
    iso.assert_no_verbatim_iso_leak([("GC.1.1", "remarks", seven)], corpus)
    iso.assert_no_verbatim_iso_leak([("GC.1.1", "label", "Kontext der Organisation")], corpus)
    with pytest.raises(ValueError, match="no ISO corpus"):
        iso.assert_no_verbatim_iso_leak([("GC.1.1", "remarks", "x")], [])


def test_iso_targets_use_own_labels_never_corpus_titles():
    targets = tc.iso_targets_from_corpus({"units": synthetic_iso_rows()})
    assert len(targets) == 123
    by_id = {t.id: t for t in targets}
    assert by_id["4.1"].label == "Kontext der Organisation" and by_id["4.1"].section == "clause"
    assert by_id["A.8.2"].label == "Privilegierte Zugriffsrechte" and by_id["A.8.2"].section == "annex-a"
    assert by_id["4.1"].display_id == "Klausel 4.1" and by_id["A.5.1"].group_id == "annex-a-5"
    assert not any("Kunsttitel" in t.label for t in targets)
    assert "erfundenen Prüfsatz" in by_id["6.1.2"].statement


def test_iso_corpus_must_be_complete_and_unambiguous():
    rows = synthetic_iso_rows()
    with pytest.raises(ValueError, match="unvollständig"):
        tc.iso_targets_from_corpus({"units": rows[:-1]})
    bare = [dict(r) for r in rows]
    bare[4] = {**bare[4], "id": "5.1", "section": None}   # clause 5.1 without its section
    with pytest.raises(ValueError, match="ambiguous"):
        tc.iso_targets_from_corpus({"units": bare})


def test_iso_without_local_corpus_uses_own_descriptions():
    targets, sha, texts = tc.load_iso27001_2022_targets("/nonexistent/corpus.json")
    assert len(targets) == 123 and sha is None and texts == []
    assert [t.id for t in targets][:1] == ["4.1"] and targets[-1].id == "A.8.34"
    assert all(len(t.statement) > 40 for t in targets)
    assert sum(t.section == "annex-a" for t in targets) == 93


# ── local ISO importer ────────────────────────────────────────────────────────────────────

def test_prepare_script_json_csv_text_and_git_guard(tmp_path):
    prep = _script("prepare_iso27001_local_corpus")
    rows = synthetic_iso_rows()
    clauses = [r for r in rows if r["section"] == "clause"]
    annex = [r for r in rows if r["section"] == "annex-a"]

    json_file = tmp_path / "clauses.json"
    json_file.write_text(json.dumps({"units": clauses}), encoding="utf-8")
    csv_file = tmp_path / "annex.csv"
    csv_file.write_text(
        "id;title;statement\n" + "\n".join(f"{r['id']};{r['title']};{r['statement']}" for r in annex),
        encoding="utf-8",
    )
    out = tmp_path / "out.json"
    assert prep.main([str(json_file), str(csv_file), "--output", str(out)]) == 0
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert [u["id"] for u in doc["units"]] == [u["id"] for u in iso.ISO27001_2022_UNITS]
    assert len(tc.iso_targets_from_corpus(doc)) == 123

    # Text extract: bare numbers, section given per file.
    txt_clause = tmp_path / "c.txt"
    txt_clause.write_text("\n".join(f"{r['id']} {r['title']}\n{r['statement']}" for r in clauses), encoding="utf-8")
    txt_annex = tmp_path / "a.txt"
    txt_annex.write_text("\n".join(f"{r['id'][2:]} {r['title']}\n{r['statement']}" for r in annex), encoding="utf-8")
    out2 = tmp_path / "out2.json"
    assert prep.main(["--section", "clause", str(txt_clause), "--then", "--section", "annex-a",
                      str(txt_annex), "--output", str(out2)]) == 0
    assert json.loads(out2.read_text(encoding="utf-8"))["units"] == doc["units"]

    # A bare, ambiguous id without section is refused.
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps([{"id": "5.1", "statement": "x"}]), encoding="utf-8")
    assert prep.main([str(bad), "--output", str(tmp_path / "o3.json")]) == 1
    with pytest.raises(ValueError, match="ambiguous"):
        prep.rows_from_json([{"id": "5.1", "statement": "x"}], None)
    with pytest.raises(ValueError, match="--section"):
        prep.rows_from_text("5.1 Titel\nText", None)

    # Never into the tracked part of the repository.
    with pytest.raises(ValueError, match="nicht gitignored"):
        prep.assert_local_only(Path(REPO_ROOT) / "hilfsdateien" / "iso.json")
    prep.assert_local_only(TOOL_ROOT / ".work" / "inputs" / "iso27001_2022_corpus.json")


def test_gitignore_covers_work_dir_and_iso_corpus_names():
    for path in (Path(REPO_ROOT) / ".gitignore", TOOL_ROOT / ".gitignore"):
        text = path.read_text(encoding="utf-8")
        for pattern in (".work/", "*iso27001*corpus*", "*iso27002*corpus*"):
            assert pattern in text.splitlines(), (path, pattern)


# ── BSI C5:2026 ───────────────────────────────────────────────────────────────────────────

def test_c5_loader_returns_leaves_only_with_exact_ids_and_parent_titles():
    targets, sha = tc.load_c5_2026_targets()
    assert sha == tc.C5_CATALOG_SHA256
    doc = json.loads(Path(tc.C5_CATALOG_PATH).read_text(encoding="utf-8"))
    parents = [p for g in doc["catalog"]["groups"] for p in g["controls"]]
    leaf_ids = [c["id"] for p in parents for c in p.get("controls") or []]
    parent_ids = {p["id"] for p in parents}
    assert [t.id for t in targets] == leaf_ids
    assert len(targets) == 623 and len(set(leaf_ids)) == 623      # real count of the pinned catalog
    assert not parent_ids & {t.id for t in targets}                # no statement-less container
    assert all(t.statement for t in targets)
    by_id = {t.id: t for t in targets}
    first = by_id["ois-01-01b"]
    assert first.display_id == "OIS-01-01B" and first.section == "basic" and first.group_id == "ois"
    assert first.label == "OIS-01-01B — Information Security Management System (ISMS) [basic]"
    counts = {s: sum(1 for t in targets if t.section == s) for s in tc.C5_SECTIONS}
    assert counts == {"basic": 462, "additional-sharpen": 29, "additional-complement": 132}
    assert all(t.id == t.id.lower() for t in targets)


def test_c5_catalog_ids_are_unique():
    # OSCAL requires unique ids; converter once emitted six "gc-undefined" controls (issue #62)
    doc = json.loads(Path(tc.C5_CATALOG_PATH).read_text(encoding="utf-8"))
    ids: list[str] = []

    def walk(node):
        if isinstance(node, dict):
            if isinstance(node.get("id"), str):
                ids.append(node["id"])
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(doc["catalog"])
    assert len(ids) == len(set(ids))
    assert not [i for i in ids if "undefined" in i]


def test_c5_loader_fails_closed_on_hash_mismatch():
    with pytest.raises(ValueError, match="SHA-256"):
        tc.load_c5_2026_targets(expected_sha256="0" * 64)


# ── ENISA NIS2 ────────────────────────────────────────────────────────────────────────────

def test_nis2_catalog_is_pinned_valid_and_complete():
    targets, sha = tc.load_enisa_nis2_targets()
    assert sha == tc.ENISA_NIS2_CATALOG_SHA256
    doc = json.loads(Path(tc.ENISA_NIS2_CATALOG_PATH).read_text(encoding="utf-8"))["catalog"]
    assert doc["metadata"]["oscal-version"] == "1.2.2"
    assert [g["id"] for g in doc["groups"]] == [f"kap-{i}" for i in range(1, 14)]   # chapters 1-13, no gap
    assert validate_oscal(tc.ENISA_NIS2_CATALOG_PATH,
                          str(Path(REPO_ROOT) / "hilfsdateien" / "OSCAL_Schemas" / "oscal_catalog_schema.json"))
    assert len(targets) == 161 and len({t.id for t in targets}) == 161
    assert all(t.statement.strip() and t.guidance.strip() for t in targets)
    assert all(re.fullmatch(r"nis2-\d{1,2}\.\d{1,2}(\.\d{1,2})?", t.id) for t in targets)
    by_id = {t.id: t for t in targets}
    point = by_id["nis2-2.1.2"]
    assert point.display_id == "2.1.2" and point.group_id == "kap-2" and point.section == "annex"
    assert point.label == "Risikomanagementrahmen – Nummer 2.1.2"
    assert "ISO/IEC 27001:2022 6.1.2" in point.hint_refs and "ISO/IEC 27001:2022 A.5.19" in point.hint_refs
    assert by_id["nis2-5.2"].statement.startswith("Die betreffenden Einrichtungen führen ein Verzeichnis")
    assert "nis2-7.1" in by_id and "nis2-13.3.3" in by_id and "nis2-1.1" not in by_id
    resources = doc["back-matter"]["resources"]
    assert len(resources) == 3
    assert all(re.fullmatch(r"[0-9a-f]{64}", r["rlinks"][0]["hashes"][0]["value"]) for r in resources)


def test_nis2_builder_helpers_and_reproducible_rebuild():
    build = _script("build_enisa_nis2_catalog")
    assert build.normalize_iso_refs("6.1, A5.7, Α.5.19,  A.5.20 , 6.1") == "6.1, A.5.7, A.5.19, A.5.20"
    assert build._BLOCK.match("GUIDANCE67, 68").group(1) == "GUIDANCE"
    assert build._BLOCK.match("EXAMPLES OF EVIDENCE").group(1) == "EXAMPLES OF EVIDENCE"
    assert build._format_block(["• Erster Punkt", "läuft weiter", "o Unterpunkt", "• Zweiter"]) == (
        "- Erster Punkt läuft weiter\n  - Unterpunkt\n- Zweiter"
    )
    cached = all((build.DOWNLOAD_DIR / s["file"]).exists() for s in build.SOURCES.values())
    if not cached:
        pytest.skip("gepinnte Quellen nicht im lokalen Download-Cache (.work/downloads) — kein Netz im Test")
    first, second = build.build(), build.build()
    assert first == second                                             # stable re-run
    assert first == Path(tc.ENISA_NIS2_CATALOG_PATH).read_bytes()      # and equal to the checked-in file
