"""ページの上で SPARQL を実行する画面の仕様。

検証する範囲: 例のクエリがサイトに載ること。クエリが読むファイルを、公開しているファイルから
読み込んで実行できること(画面と同じ読み込みの処理を node で動かす)。
"""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from noyaku.site import build_site
from tests.test_build_rdf import BASE, source_dir

REPOSITORY = Path(__file__).parent.parent
RUNNER = REPOSITORY / "src/noyaku/tools/run_query.mjs"


@pytest.fixture(scope="module")
def site(tmp_path_factory: pytest.TempPathFactory) -> Path:
    tmp_path = tmp_path_factory.mktemp("query")
    out = tmp_path / "out"
    build_site(source_dir(tmp_path), out, BASE)
    return out


def test_site_carries_the_query_screen_the_store_and_the_examples(site: Path) -> None:
    for name in ("query.html", "query.js", "sparql.js", "vendor/oxigraph/web.js"):
        assert (site / name).exists(), name
    assert (site / "vendor/oxigraph/web_bg.wasm").stat().st_size > 1_000_000
    examples = json.loads((site / "queries.json").read_text(encoding="utf-8"))
    assert len(examples) >= 5
    first = examples[0]
    assert first["question"] and "SELECT" in first["text"]
    assert first["files"] == ["crops.ttl", "vocab.ttl", "reach.nt.gz"]
    for example in examples:
        for name in example["files"]:
            if "/" not in name:
                assert (site / "data/rdf/2026-12-26" / name).exists(), name


@pytest.mark.skipif(shutil.which("node") is None, reason="node がない")
def test_example_query_runs_on_the_published_files(site: Path, tmp_path: Path) -> None:
    examples = json.loads((site / "queries.json").read_text(encoding="utf-8"))
    query = tmp_path / "query.rq"
    query.write_text(examples[0]["text"].replace("ブロッコリー", "なす"), encoding="utf-8")
    done = subprocess.run(
        ["node", str(RUNNER), str(site), str(site / "data/rdf/2026-12-26"), str(query)],
        capture_output=True,
        text=True,
        check=True,
    )
    result = json.loads(done.stdout)
    assert result["columns"] == ["registeredName", "basis", "level", "needsReview"]
    assert [row[0] for row in result["rows"]] == ["なす", "野菜類"]
