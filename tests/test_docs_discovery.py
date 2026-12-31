"""Verify machine-readable discovery artifacts emitted by docs/source/conf.py."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import shutil
from pathlib import Path
from types import SimpleNamespace

REPO_ROOT = Path(__file__).resolve().parents[1]
DOCS_SOURCE = REPO_ROOT / "docs" / "source"


def _load_conf():
    spec = importlib.util.spec_from_file_location("docs_conf", DOCS_SOURCE / "conf.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_discovery_source_files_declare_signals_and_headers():
    robots = (DOCS_SOURCE / "robots.txt").read_text(encoding="utf-8")
    assert "Content-Signal: search=yes, ai-input=yes, ai-train=yes" in robots

    headers = (DOCS_SOURCE / "_headers").read_text(encoding="utf-8")
    assert 'rel="alternate"; type="text/markdown"' in headers
    assert "/.well-known/agent-skills/index.json" in headers
    assert 'rel="service-doc"; type="application/json"' in headers

    guide = (DOCS_SOURCE / "llms.txt").read_text(encoding="utf-8")
    assert "https://scimap.rgoswami.me/" in guide
    skills_url = "https://pytest-pep723.rgoswami.me/.well-known/agent-skills/index.json"
    assert skills_url in guide


def test_write_discovery_artifacts_emits_verified_digests(tmp_path: Path):
    conf = _load_conf()
    shutil.copy2(DOCS_SOURCE / "llms.txt", tmp_path / "llms.txt")
    app = SimpleNamespace(
        builder=SimpleNamespace(name="html"),
        outdir=str(tmp_path),
        config=SimpleNamespace(html_baseurl="https://pytest-pep723.rgoswami.me/"),
    )

    conf._write_discovery_artifacts(app, None)

    assert (tmp_path / "CITATION.cff").is_file()
    assert (tmp_path / "codemeta.json").is_file()
    assert (tmp_path / "index.md").is_file()
    full_path = tmp_path / "llms-full.txt"
    assert full_path.is_file()
    full_text = full_path.read_text(encoding="utf-8")
    assert "# pytest-pep723" in full_text
    assert "pep723_paths" in full_text

    skills_path = tmp_path / ".well-known" / "agent-skills" / "index.json"
    assert skills_path.is_file()
    assert (tmp_path / ".well-known" / "security.txt").is_file()
    payload = json.loads(skills_path.read_text(encoding="utf-8"))
    expected_schema = "https://schemas.agentskills.io/discovery/0.2.0/schema.json"
    assert payload["$schema"] == expected_schema
    assert len(payload["skills"]) == 1
    for entry in payload["skills"]:
        assert entry["type"] == "skill-md"
        rel = entry["url"].removeprefix("https://pytest-pep723.rgoswami.me/")
        expected = hashlib.sha256((tmp_path / rel).read_bytes()).hexdigest()
        assert entry["digest"] == f"sha256:{expected}"
