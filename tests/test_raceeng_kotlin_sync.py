"""The generated Kotlin files must still match the Python they came from."""
import gzip
import json

import pytest
from test_docs_counts import ROOT

GEN = ROOT / "tools"


def test_phrase_table_is_current(monkeypatch):
    monkeypatch.syspath_prepend(str(GEN))
    gen = pytest.importorskip("gen_raceeng_kotlin")
    for path, make in gen.FILES.items():
        assert path.read_text(encoding="utf-8") == make(), path.name


def test_fixtures_still_match_the_python_engineer(monkeypatch):
    monkeypatch.syspath_prepend(str(GEN))
    gen = pytest.importorskip("gen_raceeng_fixtures")
    saved = json.loads(gzip.decompress(gen.OUT.read_bytes()))
    now = json.loads(json.dumps(gen.build()))
    assert [r["calls"] for r in saved["races"]] == [r["calls"] for r in now["races"]]
    assert [p["plan"]["text"] for p in saved["plans"]] == [p["plan"]["text"] for p in now["plans"]]
    assert saved["data"] == now["data"]
