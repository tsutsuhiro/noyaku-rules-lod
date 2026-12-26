from pathlib import Path

import pytest
from rdflib.plugins.sparql import prepareQuery

QUERIES = sorted((Path(__file__).parent.parent / "queries").glob("*.rq"))


def test_there_are_example_queries() -> None:
    assert len(QUERIES) >= 5


@pytest.mark.parametrize("path", QUERIES, ids=lambda path: path.name)
def test_query_is_valid_sparql_and_says_what_it_reads(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    prepareQuery(text)
    assert text.startswith("# ")
    assert "# 読むファイル:" in text
