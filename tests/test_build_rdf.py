import csv
import gzip
import json
from pathlib import Path

from rdflib import RDF, Graph, Literal, Namespace, URIRef
from rdflib.namespace import DCTERMS, SKOS, VOID

from noyaku.build_rdf import APPLICATIONS_FILE, REACH_FILE, write_dataset
from noyaku.links import CropLink, write_links

BASE = "https://example.org/n/"
V = Namespace(BASE + "vocab#")
COLUMNS = [
    "登録番号",
    "農薬の種類",
    "農薬の名称",
    "用途",
    "登録年月日",
    "作物名称",
    "病害虫雑草",
    "使用時期",
]
ROWS = [
    [
        "100",
        "試験乳剤",
        "しけん乳剤",
        "殺虫剤",
        "1948/10/20",
        "なす",
        "アブラムシ類",
        "収穫7日前まで",
    ],
    ["100", "試験乳剤", "しけん乳剤", "殺虫剤", "1948/10/20", "野菜類", "アブラムシ類", "発生初期"],
]


def source_dir(tmp_path: Path) -> Path:
    source = tmp_path / "source" / "2026-12-26"
    source.mkdir(parents=True)
    crops = [("200000000000000000", "野菜類"), ("200100000000010000", "なす")]
    (source / "crops.json").write_text(
        json.dumps([{"cropsNameCode": c, "cropsName": n, "synonymNames": []} for c, n in crops]),
        encoding="utf-8",
    )
    (source / "pests.json").write_text(
        json.dumps([{"pestsWeedCode": "00010001", "pestsName": "アブラムシ類"}]), encoding="utf-8"
    )
    with (source / "applications.csv").open("w", encoding="utf-8", newline="") as handle:
        csv.writer(handle).writerows([COLUMNS, *ROWS])
    write_links(
        [CropLink("200100000000010000", "なす", "http://cavoc.org/cvo/ns/3/C1", "ナス")],
        tmp_path / "links" / "cvo.csv",
    )
    return source


def read_all(out: Path) -> Graph:
    graph = Graph()
    for path in sorted(out.glob("*.ttl")):
        graph.parse(path, format="turtle")
    for name in (REACH_FILE, APPLICATIONS_FILE):
        with gzip.open(out / name, "rt", encoding="utf-8") as handle:
            graph.parse(data=handle.read(), format="nt")
    return graph


def test_written_files_parse_and_the_description_counts_every_triple(tmp_path: Path) -> None:
    out = tmp_path / "rdf"
    counts = write_dataset(source_dir(tmp_path), out, BASE)
    graph = read_all(out)
    dataset = URIRef(BASE + "dataset/2026-12-26")
    assert (dataset, RDF.type, VOID.Dataset) in graph
    assert (dataset, DCTERMS.issued, None) in graph
    assert (
        dataset,
        DCTERMS.license,
        URIRef("https://creativecommons.org/licenses/by/4.0/"),
    ) in graph
    assert (dataset, DCTERMS.source, URIRef("https://pesticide.maff.go.jp/")) in graph
    data_triples = sum(c for name, c in counts.items() if name not in ("dataset.ttl", "shapes.ttl"))
    assert (dataset, VOID.triples, Literal(data_triples)) in graph
    assert len(set(graph.subjects(RDF.type, V.Application))) == 2
    assert len(set(graph.subjects(RDF.type, V.Reach))) == 2
    eggplant = URIRef(BASE + "crop/200100000000010000")
    assert (eggplant, SKOS.closeMatch, URIRef("http://cavoc.org/cvo/ns/3/C1")) in graph


def test_writing_twice_gives_identical_bytes(tmp_path: Path) -> None:
    source = source_dir(tmp_path)
    first, second = tmp_path / "first", tmp_path / "second"
    write_dataset(source, first, BASE)
    write_dataset(source, second, BASE)
    for path in sorted(first.iterdir()):
        assert path.read_bytes() == (second / path.name).read_bytes(), path.name


def test_every_property_declares_a_domain_and_range_that_the_data_follows(tmp_path: Path) -> None:
    from rdflib.namespace import OWL, RDFS, XSD

    out = tmp_path / "rdf"
    write_dataset(source_dir(tmp_path), out, BASE)
    graph = read_all(out)
    properties = [
        p
        for kind in (OWL.ObjectProperty, OWL.DatatypeProperty)
        for p in graph.subjects(RDF.type, kind)
    ]
    assert V.registeredAs in properties and V.preHarvestDays in properties
    assert not list(graph.subjects(RDF.type, RDF.Property))
    for prop in properties:
        domain = graph.value(prop, RDFS.domain)
        range_ = graph.value(prop, RDFS.range)
        assert domain is not None and range_ is not None, prop
        for subject, value in graph.subject_objects(prop):
            assert (subject, RDF.type, domain) in graph, (prop, subject)
            if isinstance(value, Literal):
                datatype = value.datatype or (RDF.langString if value.language else XSD.string)
                assert datatype == range_, (prop, value)
            else:
                assert (value, RDF.type, range_) in graph, (prop, value)


def test_vocabulary_says_what_it_is_and_groups_its_code_lists(tmp_path: Path) -> None:
    from rdflib.namespace import OWL, RDFS

    out = tmp_path / "rdf"
    write_dataset(source_dir(tmp_path), out, BASE)
    graph = read_all(out)
    ontology = URIRef(BASE + "vocab")
    assert (ontology, RDF.type, OWL.Ontology) in graph
    assert (
        ontology,
        DCTERMS.license,
        URIRef("https://creativecommons.org/licenses/by/4.0/"),
    ) in graph
    assert graph.value(ontology, URIRef("http://purl.org/vocab/vann/preferredNamespacePrefix"))
    assert (V.CropItem, RDFS.subClassOf, SKOS.Concept) in graph
    assert (V.Pest, RDFS.subClassOf, SKOS.Concept) in graph
    for scheme, member in ((V.kinds, V["kind-base-group"]), (V.bases, V["basis-group"])):
        assert (scheme, RDF.type, SKOS.ConceptScheme) in graph
        assert (member, SKOS.inScheme, scheme) in graph


def test_description_tells_files_contents_origin_and_links(tmp_path: Path) -> None:
    from rdflib.namespace import DCAT, PROV, XSD

    out = tmp_path / "rdf"
    write_dataset(source_dir(tmp_path), out, BASE, tables=tmp_path / "csv")
    graph = Graph().parse(out / "dataset.ttl", format="turtle")
    dataset = URIRef(BASE + "dataset/2026-12-26")
    assert (dataset, RDF.type, DCAT.Dataset) in graph
    assert (dataset, DCAT.landingPage, URIRef(BASE)) in graph
    assert (dataset, DCTERMS.conformsTo, URIRef(BASE + "data/rdf/2026-12-26/shapes.ttl")) in graph

    # ファイルごとに、場所、種類、大きさ、ハッシュ値
    reach = URIRef(f"{dataset}#file-reach.nt.gz")
    assert (dataset, DCAT.distribution, reach) in graph
    assert (
        reach,
        DCAT.downloadURL,
        URIRef(BASE + "data/rdf/2026-12-26/reach.nt.gz"),
    ) in graph
    size = (out / "reach.nt.gz").stat().st_size
    assert (reach, DCAT.byteSize, Literal(size, datatype=XSD.nonNegativeInteger)) in graph
    table = URIRef(f"{dataset}#table-judgments.csv")
    assert (
        table,
        DCAT.downloadURL,
        URIRef(BASE + "data/csv/2026-12-26/judgments.csv"),
    ) in graph
    assert (
        table,
        DCTERMS.conformsTo,
        URIRef(BASE + "data/csv/2026-12-26/csv-metadata.json"),
    ) in graph

    # 中身の数
    partition = URIRef(f"{dataset}#class-Application")
    assert (dataset, VOID.classPartition, partition) in graph
    assert (partition, VOID.entities, Literal(2)) in graph

    # 出どころと、その利用条件
    source = URIRef("https://pesticide.maff.go.jp/")
    assert (dataset, PROV.wasDerivedFrom, source) in graph
    assert (
        source,
        DCTERMS.license,
        URIRef("https://www.digital.go.jp/resources/open_data/public_data_license_v1.0"),
    ) in graph
    assert (URIRef(f"{dataset}#build"), PROV.used, source) in graph

    # ほかのデータへのリンクの集まり
    linkset = URIRef(f"{dataset}#links-cvo")
    assert (linkset, RDF.type, VOID.Linkset) in graph
    assert (linkset, VOID.linkPredicate, SKOS.closeMatch) in graph
    assert (linkset, VOID.triples, Literal(1)) in graph
    assert (linkset, VOID.objectsTarget, URIRef("http://cavoc.org/cvo/")) in graph
