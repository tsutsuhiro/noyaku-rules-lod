"""書き出した RDF の全体を読み戻して、shapes.ttl の形に合うか確かめる。

uv run python -m noyaku.validate_rdf data/rdf/2026-12-26
"""

import gzip
import sys
from pathlib import Path

from pyshacl import validate
from rdflib import Graph

from noyaku.build_rdf import SHAPES_FILE


def read_dataset(folder: Path) -> Graph:
    graph = Graph()
    for path in sorted(folder.glob("*.ttl")):
        if path.name != SHAPES_FILE:
            graph.parse(path, format="turtle")
    for path in sorted(folder.glob("*.nt.gz")):
        with gzip.open(path, "rb") as handle:
            graph.parse(handle, format="nt")
    return graph


def main(arguments: list[str]) -> int:
    if len(arguments) != 1:
        print("使い方: python -m noyaku.validate_rdf <RDF のフォルダ>")
        return 2
    folder = Path(arguments[0])
    data = read_dataset(folder)
    print(f"読み戻したトリプル: {len(data):,}")
    shapes = Graph().parse(folder / SHAPES_FILE, format="turtle")
    conforms, _, report = validate(data, shacl_graph=shapes)
    print("形に合う" if conforms else report[:4000])
    return 0 if conforms else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
