"""元データのフォルダから、RDF のファイル一式を書き出す。

    uv run python -m noyaku.build_rdf data/source/2026-12-26 data/rdf/2026-12-26 \
        --tables data/csv/2026-12-26

同じ元データからは、いつ書き出しても同じ内容のファイルになる。
"""

import gzip
import hashlib
import json
import sys
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from rdflib import RDF, RDFS, Graph, Literal, Namespace, URIRef
from rdflib.namespace import DCAT, DCTERMS, FOAF, PROV, SKOS, VOID, XSD

from noyaku.links import OUTSIDE, build_links, links_beside, onward_beside
from noyaku.rdf import (
    DEFAULT_BASE,
    REPOSITORY,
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
from noyaku.tables import METADATA_FILE, TableFile, write_tables

LINKS_DUMP = "links.ttl"
REACH_FILE = "reach.nt.gz"
APPLICATIONS_FILE = "applications.nt.gz"
DESCRIPTION_FILE = "dataset.ttl"
SHAPES_FILE = "shapes.ttl"
LICENSE = "https://creativecommons.org/licenses/by/4.0/"
TERMS_OF_SOURCE = "https://www.digital.go.jp/resources/open_data/public_data_license_v1.0"
SOURCE_TITLE = "農薬登録情報提供システム"
SOURCE_PUBLISHER = "https://www.maff.go.jp/"
MAINTAINER = "https://github.com/tsutsuhiro"
MAINTAINER_NAME = "tsutsuhiro"
TITLE = "農薬適用作物LOD"
DESCRIPTION = (
    "農薬の適用表の行と、適用表の作物名ごとにどの作物が対象になるかの判定を、"
    "農林水産省の通知と Q&A の読み方に従って収録したデータ。"
    "「農薬登録情報提供システム」(農林水産省)の情報を tsutsuhiro が編集・加工して作成した。"
    "農林水産省が作成・保証したものではない。"
    "農薬を使う前には、その農薬のラベルで使い方を確認すること。"
)
KEYWORDS = ("農薬", "農薬登録", "適用作物", "適用表", "作物群")
SPDX = Namespace("http://spdx.org/rdf/terms#")
MEDIA_TYPES = "https://www.iana.org/assignments/media-types/"
JAPANESE = "http://id.loc.gov/vocabulary/iso639-1/ja"
JAPAN = "http://sws.geonames.org/1861060/"
THEME = "http://publications.europa.eu/resource/authority/data-theme/AGRI"
FILE_TITLES = {
    "vocab.ttl": "語彙",
    "crops.ttl": "適用表の作物名",
    "pests.ttl": "病害虫・雑草",
    "products.ttl": "農薬",
    LINKS_DUMP: "ほかのデータへのリンク",
    REACH_FILE: "作物名と作物の組の判定",
    APPLICATIONS_FILE: "適用表の行",
    SHAPES_FILE: "データの形の定義(SHACL)",
}
# リンク先のデータ。(名前, リンク先のデータを表す URI)
CVO_NAME = "農作物語彙体系(CVO)"
LINK_TARGETS = {
    CVO_NAME: "http://cavoc.org/cvo/",
    "AGROVOC": "http://aims.fao.org/aos/agrovoc",
    "DBpedia Japanese": "http://ja.dbpedia.org/",
    "NCBI Taxonomy": "https://www.ncbi.nlm.nih.gov/taxonomy",
}
_LINK_SLUGS = {CVO_NAME: "cvo", "AGROVOC": "agrovoc", "DBpedia Japanese": "dbpedia-ja"}


@dataclass(frozen=True)
class FileFacts:
    name: str
    triples: int
    size: int
    sha256: str


@dataclass(frozen=True)
class Contents:
    """データの説明に書く、中身の数。"""

    files: list[FileFacts]
    classes: dict[str, int]  # クラスの URI ごとの、項目の数
    examples: list[str]  # 例にする URI
    links: dict[tuple[str, str], int]  # (リンク先のデータの名前, 述語の URI) ごとのリンクの数
    tables: list[TableFile]


def _facts(path: Path, triples: int) -> FileFacts:
    content = path.read_bytes()
    return FileFacts(path.name, triples, len(content), hashlib.sha256(content).hexdigest())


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


def _media_type(name: str) -> str:
    if name.endswith(".csv"):
        return MEDIA_TYPES + "text/csv"
    return MEDIA_TYPES + ("application/n-triples" if ".nt" in name else "text/turtle")


def describe(uris: Uris, snapshot: str, contents: Contents) -> Graph:
    """データセットの説明。DCAT、VoID、PROV で、中身、ファイル、出どころ、リンクを書く。"""
    graph = Graph()
    for prefix, namespace in (
        ("void", VOID),
        ("dcterms", DCTERMS),
        ("prov", PROV),
        ("dcat", DCAT),
        ("foaf", FOAF),
        ("spdx", SPDX),
    ):
        graph.bind(prefix, namespace)
    dataset = URIRef(f"{uris.base}dataset/{snapshot}")
    source = URIRef(SOURCE_SYSTEM)
    maintainer = URIRef(MAINTAINER)

    def part(name: str) -> URIRef:
        return URIRef(f"{dataset}#{name}")

    def ja(text: str) -> Literal:
        return Literal(text, lang="ja")

    graph.add((dataset, RDF.type, VOID.Dataset))
    graph.add((dataset, RDF.type, DCAT.Dataset))
    graph.add((dataset, DCTERMS.title, ja(f"{TITLE}({snapshot} 時点)")))
    graph.add((dataset, DCTERMS.description, ja(DESCRIPTION)))
    graph.add((dataset, DCTERMS.issued, Literal(snapshot, datatype=XSD.date)))
    graph.add((dataset, URIRef(str(DCAT) + "version"), Literal(snapshot)))
    graph.add((dataset, DCTERMS.license, URIRef(LICENSE)))
    graph.add((dataset, DCTERMS.creator, maintainer))
    graph.add((dataset, DCTERMS.publisher, maintainer))
    graph.add((dataset, DCTERMS.language, URIRef(JAPANESE)))
    graph.add((dataset, DCTERMS.spatial, URIRef(JAPAN)))
    graph.add((dataset, DCAT.theme, URIRef(THEME)))
    graph.add((dataset, DCAT.landingPage, URIRef(uris.base)))
    for keyword in KEYWORDS:
        graph.add((dataset, DCAT.keyword, ja(keyword)))
    graph.add((maintainer, RDF.type, FOAF.Agent))
    graph.add((maintainer, FOAF.name, Literal(MAINTAINER_NAME)))

    # 出どころ
    build = part("build")
    software = URIRef(REPOSITORY)
    graph.add((dataset, DCTERMS.source, source))
    graph.add((dataset, PROV.wasDerivedFrom, source))
    graph.add((dataset, PROV.wasGeneratedBy, build))
    graph.add((source, DCTERMS.title, ja(SOURCE_TITLE)))
    graph.add((source, DCTERMS.publisher, URIRef(SOURCE_PUBLISHER)))
    graph.add((source, DCTERMS.license, URIRef(TERMS_OF_SOURCE)))
    graph.add((build, RDF.type, PROV.Activity))
    graph.add((build, RDFS.label, ja("元データを編集・加工して、RDF と表を書き出す処理")))
    graph.add((build, PROV.used, source))
    graph.add((build, PROV.wasAssociatedWith, software))
    graph.add((software, RDF.type, PROV.SoftwareAgent))
    graph.add((software, RDFS.label, ja("書き出しの処理とテスト(ソースコード)")))

    # 中身
    vocabulary = URIRef(str(uris.vocab)[:-1])
    for used in (vocabulary, URIRef(str(SKOS)), URIRef(str(DCTERMS))):
        graph.add((dataset, VOID.vocabulary, used))
    graph.add((dataset, VOID.uriSpace, Literal(uris.base)))
    for example in contents.examples:
        graph.add((dataset, VOID.exampleResource, URIRef(example)))
    for kind, entities in contents.classes.items():
        partition = part("class-" + kind.rsplit("#", 1)[1])
        graph.add((dataset, VOID.classPartition, partition))
        graph.add((partition, VOID["class"], URIRef(kind)))
        graph.add((partition, VOID.entities, Literal(entities)))
    # データのファイルだけを数える。データの説明と形(SHACL)は含めない
    data_files = [f for f in contents.files if f.name != SHAPES_FILE]
    graph.add((dataset, VOID.triples, Literal(sum(f.triples for f in data_files))))
    graph.add((dataset, VOID.entities, Literal(sum(contents.classes.values()))))

    # ファイル
    folder = f"{uris.base}data/rdf/{snapshot}/"
    graph.add((dataset, DCTERMS.conformsTo, URIRef(folder + SHAPES_FILE)))
    for file in contents.files:
        if file.name != SHAPES_FILE:
            graph.add((dataset, VOID.dataDump, URIRef(folder + file.name)))
        distribution = part("file-" + file.name)
        _distribution(graph, dataset, distribution, file, folder, FILE_TITLES[file.name])
        graph.add((distribution, VOID.triples, Literal(file.triples)))
        if file.name.endswith(".gz"):
            graph.add((distribution, DCAT.compressFormat, URIRef(MEDIA_TYPES + "application/gzip")))
    tables = f"{uris.base}data/csv/{snapshot}/"
    for table in contents.tables:
        distribution = part("table-" + table.name)
        _distribution(graph, dataset, distribution, table, tables, f"表: {table.title}")
        graph.add((distribution, DCTERMS.conformsTo, URIRef(tables + METADATA_FILE)))

    # ほかのデータへのリンク
    for (name, predicate), count in sorted(contents.links.items()):
        linkset = part("links-" + _LINK_SLUGS.get(name, "ncbi-taxonomy"))
        target = URIRef(LINK_TARGETS[name])
        graph.add((dataset, VOID.subset, linkset))
        graph.add((linkset, RDF.type, VOID.Linkset))
        graph.add((linkset, DCTERMS.title, ja(f"作物名から {name} へのリンク")))
        graph.add((linkset, VOID.subjectsTarget, dataset))
        graph.add((linkset, VOID.objectsTarget, target))
        graph.add((linkset, VOID.linkPredicate, URIRef(predicate)))
        graph.add((linkset, VOID.triples, Literal(count)))
        graph.add((target, DCTERMS.title, Literal(name)))
    return graph


def _distribution(
    graph: Graph,
    dataset: URIRef,
    distribution: URIRef,
    file: FileFacts | TableFile,
    folder: str,
    title: str,
) -> None:
    checksum = URIRef(str(distribution).replace("#", "#sha256-", 1))
    graph.add((dataset, DCAT.distribution, distribution))
    graph.add((distribution, RDF.type, DCAT.Distribution))
    graph.add((distribution, DCTERMS.title, Literal(title, lang="ja")))
    graph.add((distribution, DCAT.downloadURL, URIRef(folder + file.name)))
    graph.add((distribution, DCAT.mediaType, URIRef(_media_type(file.name))))
    graph.add((distribution, DCAT.byteSize, Literal(file.size, datatype=XSD.nonNegativeInteger)))
    graph.add((distribution, SPDX.checksum, checksum))
    graph.add((checksum, RDF.type, SPDX.Checksum))
    graph.add((checksum, SPDX.algorithm, SPDX.checksumAlgorithm_sha256))
    graph.add((checksum, SPDX.checksumValue, Literal(file.sha256, datatype=XSD.hexBinary)))


def _link_counts(links: Graph) -> dict[tuple[str, str], int]:
    counts: Counter[tuple[str, str]] = Counter()
    for _, predicate, value in links:
        if predicate in (SKOS.closeMatch, RDFS.seeAlso):
            name = next((n for prefix, n in OUTSIDE if str(value).startswith(prefix)), CVO_NAME)
            counts[(name, str(predicate))] += 1
    return dict(counts)


def write_dataset(
    source: Path, out: Path, base: str = DEFAULT_BASE, tables: Path | None = None
) -> dict[str, int]:
    """RDF のファイル一式を書き出し、ファイルごとのトリプル数を返す。

    tables を渡すと、同じ内容の表(CSV)もそこに書き出し、データの説明に載せる。
    """
    uris = Uris(base)
    master = load_crop_master(source / "crops.json")
    pests = json.loads((source / "pests.json").read_text(encoding="utf-8"))
    rows = read_applications(source / "applications.csv")
    out.mkdir(parents=True, exist_ok=True)
    links = build_links(uris, links_beside(source), onward_beside(source))
    graphs = {
        "vocab.ttl": build_vocabulary(uris),
        "crops.ttl": build_crops(uris, master),
        "pests.ttl": build_pests(uris, pests),
        "products.ttl": build_products(uris, rows),
        LINKS_DUMP: links,
    }
    streams = {
        REACH_FILE: list(build_reach(uris, master)),
        APPLICATIONS_FILE: list(build_applications(uris, master, pests, rows)),
    }
    counts = {name: _write_turtle(graph, out / name) for name, graph in graphs.items()}
    counts |= {name: _write_sorted_ntriples(t, out / name) for name, t in streams.items()}
    shapes = _write_turtle(build_shapes(uris), out / SHAPES_FILE)

    def everything() -> Iterable[Triple]:
        for graph in graphs.values():
            yield from graph
        for stream in streams.values():
            yield from stream

    own = str(uris.vocab)
    instances: dict[str, set[URIRef]] = {}
    for subject, predicate, value in everything():
        if predicate == RDF.type and str(value).startswith(own) and str(subject) != own[:-1]:
            if not str(subject).startswith(own):
                instances.setdefault(str(value), set()).add(subject)
    contents = Contents(
        files=[
            _facts(out / name, count) for name, count in (*counts.items(), (SHAPES_FILE, shapes))
        ],
        classes={kind: len(found) for kind, found in sorted(instances.items())},
        examples=[str(min(found)) for _, found in sorted(instances.items())],
        links=_link_counts(links),
        tables=(
            write_tables(uris, source.name, everything(), master, rows, tables) if tables else []
        ),
    )
    counts[DESCRIPTION_FILE] = _write_turtle(
        describe(uris, source.name, contents), out / DESCRIPTION_FILE
    )
    counts[SHAPES_FILE] = shapes
    return counts


def read_description(out: Path) -> Graph:
    """書き出したデータの説明を読む。"""
    return Graph().parse(out / DESCRIPTION_FILE, format="turtle")


def main(arguments: list[str]) -> int:
    tables = None
    if "--tables" in arguments:
        at = arguments.index("--tables")
        tables = Path(arguments[at + 1])
        arguments = arguments[:at] + arguments[at + 2 :]
    if len(arguments) not in (2, 3):
        print(
            "使い方: python -m noyaku.build_rdf <元データのフォルダ> <書き出し先> [URI の先頭]"
            " [--tables <表の書き出し先>]"
        )
        return 2
    base = arguments[2] if len(arguments) == 3 else DEFAULT_BASE
    counts = write_dataset(Path(arguments[0]), Path(arguments[1]), base, tables)
    for name, count in counts.items():
        print(f"{count:>9,} {name}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
