"""Regression for GSMap provenance during a minimum-standard pin migration.

Use temporary exports and the real resolver; a repeated run must leave bytes unchanged.
No upstream downloads or model calls are needed.
"""
import hashlib
import importlib.util
import json
import sys
import uuid
from pathlib import Path


def test_e005_repin_updates_mapping_hash_and_is_idempotent(tmp_path, monkeypatch):
    source = Path(__file__).resolve().parents[2] / "mindeststandards" / "repin.py"
    spec = importlib.util.spec_from_file_location("repin", source)
    repin = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(repin)
    monkeypatch.setattr(repin, "HERE", tmp_path)
    old_commit, new_commit = "a" * 40, "b" * 40
    old_url = repin.SDT_RAW + old_commit + "/" + repin.CATALOG_PATH
    new_url = repin.SDT_RAW + new_commit + "/" + repin.CATALOG_PATH
    mapping_url = repin.SDT_RAW + old_commit + "/" + repin.GSMAP_PATH
    old_uuid = str(uuid.uuid5(uuid.NAMESPACE_URL, old_url))
    control = {"id": "GC.1.1", "title": "Test", "parts": [{"name": "statement", "prose": "Test"}]}
    base = {"catalog": {"metadata": {"title": "Test", "version": "1"}, "groups": [{"controls": [control]}]}}
    old, new = tmp_path / "old.json", tmp_path / "new.json"
    for path in (old, new):
        path.write_text(json.dumps(base), encoding="utf-8")
    mapping_sha = hashlib.sha256(b"new mapping").hexdigest()
    constants = {
        "SDT_PIN_COMMIT": new_commit, "CATALOG_SHA256": hashlib.sha256(new.read_bytes()).hexdigest(),
        "CATALOG_RESOURCE_UUID": str(uuid.uuid5(uuid.NAMESPACE_URL, new_url)), "GSMAP_SHA256": mapping_sha,
    }
    monkeypatch.setattr(repin, "tool_constant", constants.__getitem__)
    resources = [
        {"uuid": old_uuid, "rlinks": [{"href": old_url}], "title": "Old catalog"},
        {"uuid": str(uuid.uuid5(uuid.NAMESPACE_URL, mapping_url)), "title": old_commit[:12],
         "rlinks": [{"href": mapping_url, "hashes": [{"algorithm": "SHA-256", "value": "old hash"}]}]},
    ]
    profile = {"profile": {
        "uuid": "old-profile", "metadata": {"remarks": ""},
        "imports": [{"href": "#" + old_uuid, "include-controls": [{"with-ids": ["GC.1.1"]}]}],
        "merge": {"custom": {"groups": [{"id": "test", "insert-controls": [
            {"include-controls": [{"with-ids": ["GC.1.1"]}]}]}]}},
        "back-matter": {"resources": resources},
    }}
    prof_path, cat_path = tmp_path / "test.profile.json", tmp_path / "test.catalog.json"
    prof_path.write_text(json.dumps(profile), encoding="utf-8")
    cat_path.write_text(json.dumps({"catalog": {"metadata": {"remarks": ""}}}), encoding="utf-8")
    args = ["--alt", str(old), "--neu", str(new), "--neu-commit", new_commit, "--stem", "test"]
    assert repin.main(args) == 0
    for doc in (json.loads(prof_path.read_bytes())["profile"], json.loads(cat_path.read_bytes())["catalog"]):
        resource = doc["back-matter"]["resources"][1]
        link = resource["rlinks"][0]
        assert link["href"] == repin.SDT_RAW + new_commit + "/" + repin.GSMAP_PATH
        assert link["hashes"] == [{"algorithm": "SHA-256", "value": mapping_sha}]
        assert resource["uuid"] == str(uuid.uuid5(uuid.NAMESPACE_URL, link["href"]))
    before = [p.read_bytes() for p in (prof_path, cat_path)]
    assert repin.main(args) == 0
    assert before == [p.read_bytes() for p in (prof_path, cat_path)]


def test_e006_pin_audit_separates_historical_artifacts_but_rejects_active_drift(tmp_path, monkeypatch):
    source = Path(__file__).resolve().parents[1] / "scripts" / "check_pins.py"
    spec = importlib.util.spec_from_file_location("check_pins", source)
    audit = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, audit)
    spec.loader.exec_module(audit)
    prefix = "https://raw.githubusercontent.com/BSI-Bund/Stand-der-Technik-Bibliothek/"
    path = "control_layer/Grundschutz%2B%2B/Grundschutz%2B%2B-resolved_catalog.json"
    active = prefix + "b" * 40 + "/" + path
    historical = prefix + "a" * 40 + "/" + path
    (tmp_path / "runtime.js").write_text(active, encoding="utf-8")
    for folder in audit.GENERATED_ARTIFACT_DIRS:
        target = tmp_path / folder
        target.mkdir()
        (target / "export.json").write_text(json.dumps({"href": historical}), encoding="utf-8")
    sources, _, _ = audit.scan(tmp_path)
    assert len(sources) == 1
    assert all(s.consistent for s in sources.values())
    assert next(iter(sources.values())).sha == "b" * 40
    (tmp_path / "conflicting-runtime.js").write_text(historical, encoding="utf-8")
    sources, _, _ = audit.scan(tmp_path)
    assert not next(iter(sources.values())).consistent
