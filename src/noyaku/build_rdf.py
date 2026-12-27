"""元データのフォルダから、RDF のファイル一式を書き出す。

    uv run python -m noyaku.build_rdf data/source/2026-12-26 data/rdf/2026-12-26

同じ元データからは、いつ書き出しても同じ内容のファイルになる。
"""

import gzip
import json
import sys
from collections.abc import Iterable
from pathlib import Path

from rdflib import RDF, Graph, Literal, URIRef
from rdflib.namespace import DCTERMS, PROV, VOID, XSD

from noyaku.links import build_links, links_beside, onward_beside
from noyaku.rdf import (
    DEFAULT_BASE,
    SOURCE_SYSTEM,
    Triple,
    Uris,
    build_applications,
    build_crops,
    build_pests,
    build_products,
    build_reach,
    build_shapes,
    build_vocabulary,
)
from noyaku.source_files import load_crop_master, read_applications

LINKS_DUMP = "links.ttl"
REACH_FILE = "reach.nt.gz"
APPLICATIONS_FILE = "applications.nt.gz"
DESCRIPTION_FILE = "dataset.ttl"
SHAPES_FILE = "shapes.ttl"
LICENSE = "https://creativecommons.org/licenses/by/4.0/"
TERMS_OF_SOURCE = "https://www.digital.go.jp/resources/open_data/public_data_license_v1.0"
TITLE = "農薬登録の内容と読み方の規則"
DESCRIPTION = (
    "農薬の適用表の行と、適用表の作物名ごとにどの作物が対象になるかの判定を、"
    "農林水産省の通知と Q&A の読み方に従って収録したデータ。"
    "「農薬登録情報提供システム」(農林水産省)の情報を tsutsuhiro が編集・加工して作成した。"
    "農林水産省が作成・保証したものではない。"
    "農薬を使う前には、その農薬のラベルで使い方を確認すること。"
)


def _write_turtle(graph: Graph, path: Path) -> int:
    ordered = Graph()
    for prefix, namespace in graph.namespaces():
        ordered.bind(prefix, namespace)
    for triple in sorted(graph):
        ordered.add(triple)
    path.write_text(ordered.serialize(format="turtle"), encoding="utf-8")
    return len(graph)


def _write_sorted_ntriples(triples: Iterable[Triple], path: Path) -> int:
    lines = sorted({f"{s.n3()} {p.n3()} {o.n3()} .\n" for s, p, o in triples})
    with path.open("wb") as handle:
        with gzip.GzipFile(fileobj=handle, mode="wb", mtime=0, filename="") as archive:
            archive.write("".join(lines).encode("utf-8"))
    return len(lines)


def describe(uris: Uris, snapshot: str, counts: dict[str, int]) -> Graph:
    graph = Graph()
    graph.bind("void", VOID)
    graph.bind("dcterms", DCTERMS)
    graph.bind("prov", PROV)
    dataset = URIRef(f"{uris.base}dataset/{snapshot}")
    graph.add((dataset, RDF.type, VOID.Dataset))
    graph.add((dataset, DCTERMS.title, Literal(f"{TITLE}({snapshot} 時点)", lang="ja")))
    graph.add((dataset, DCTERMS.description, Literal(DESCRIPTION, lang="ja")))
    graph.add((dataset, DCTERMS.issued, Literal(snapshot, datatype=XSD.date)))
    graph.add((dataset, DCTERMS.license, URIRef(LICENSE)))
    graph.add((dataset, DCTERMS.source, URIRef(SOURCE_SYSTEM)))
    graph.add((dataset, PROV.wasDerivedFrom, URIRef(SOURCE_SYSTEM)))
    graph.add((dataset, DCTERMS.conformsTo, URIRef(TERMS_OF_SOURCE)))
    graph.add((dataset, VOID.vocabulary, URIRef(str(uris.vocab)[:-1])))
    graph.add((dataset, VOID.uriSpace, Literal(uris.base)))
    # データのファイルだけを数える。データの説明と形(SHACL)は含めない
    data_files = {n: c for n, c in counts.items() if n not in (DESCRIPTION_FILE, SHAPES_FILE)}
    graph.add((dataset, VOID.triples, Literal(sum(data_files.values()))))
    for name in data_files:
        graph.add((dataset, VOID.dataDump, URIRef(f"{uris.base}data/rdf/{snapshot}/{name}")))
    return graph


def write_dataset(source: Path, out: Path, base: str = DEFAULT_BASE) -> dict[str, int]:
    """ファイルごとのトリプル数を返す。"""
    uris = Uris(base)
    master = load_crop_master(source / "crops.json")
    pests = json.loads((source / "pests.json").read_text(encoding="utf-8"))
    rows = read_applications(source / "applications.csv")
    out.mkdir(parents=True, exist_ok=True)
    counts = {
        "vocab.ttl": _write_turtle(build_vocabulary(uris), out / "vocab.ttl"),
        "crops.ttl": _write_turtle(build_crops(uris, master), out / "crops.ttl"),
        "pests.ttl": _write_turtle(build_pests(uris, pests), out / "pests.ttl"),
        "products.ttl": _write_turtle(build_products(uris, rows), out / "products.ttl"),
        LINKS_DUMP: _write_turtle(
            build_links(uris, links_beside(source), onward_beside(source)), out / LINKS_DUMP
        ),
        REACH_FILE: _write_sorted_ntriples(build_reach(uris, master), out / REACH_FILE),
        APPLICATIONS_FILE: _write_sorted_ntriples(
            build_applications(uris, master, pests, rows), out / APPLICATIONS_FILE
        ),
    }
    description = describe(uris, source.name, counts)
    counts[DESCRIPTION_FILE] = _write_turtle(description, out / DESCRIPTION_FILE)
    counts[SHAPES_FILE] = _write_turtle(build_shapes(uris), out / SHAPES_FILE)
    return counts


def main(arguments: list[str]) -> int:
    if len(arguments) not in (2, 3):
        print("使い方: python -m noyaku.build_rdf <元データのフォルダ> <書き出し先> [URI の先頭]")
        return 2
    counts = write_dataset(Path(arguments[0]), Path(arguments[1]), *arguments[2:])
    for name, count in counts.items():
        print(f"{count:>9,} {name}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
