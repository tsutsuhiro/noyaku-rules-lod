from pathlib import Path

from rdflib import Graph, URIRef
from rdflib.namespace import RDFS, SKOS

from noyaku.crops import CropMaster
from noyaku.links import (
    CropLink,
    OnwardLink,
    build_links,
    match_crop_vocabulary,
    onward_links,
    read_links,
    read_onward,
    write_links,
    write_onward,
)
from noyaku.rdf import Uris

U = Uris("https://example.org/n/")
CVO = "http://cavoc.org/cvo/ns/3/"
VOCABULARY = f"""
@prefix skos: <http://www.w3.org/2004/02/skos/core#> .
<{CVO}C1> a skos:Concept ; skos:prefLabel "ナス"@ja, "Eggplant"@en ;
    skos:closeMatch <http://aims.fao.org/aos/agrovoc/c_2729>, <http://ja.dbpedia.org/page/ナス>,
        <{CVO}C6> .
<{CVO}C2> a skos:Concept ; skos:prefLabel "未成熟スイカ"@ja ; skos:altLabel "漬物用すいか"@ja .
<{CVO}C3> a skos:Concept ; skos:prefLabel "キビ"@ja .
<{CVO}C4> a skos:Concept ; skos:prefLabel "きび"@ja .
<{CVO}C5> a skos:Concept ; skos:prefLabel "野菜類"@ja .
<{CVO}C6> a skos:Concept ; skos:prefLabel "トマト"@ja .
<{CVO}C7> a skos:Concept ; skos:prefLabel "パパイヤ"@ja ; skos:scopeNote "ウリ科"@ja .
<{CVO}C8> a skos:Concept ; skos:prefLabel "パパイア"@ja ; skos:altLabel "パパイヤ"@ja .
"""
ITEMS = [
    ("200000000000000000", "野菜類"),
    ("200000000000000001", "野菜類(なすを除く)"),
    ("200100000000010000", "なす"),
    ("200100000000020000", "漬物用すいか"),
    ("200100000000030000", "きび"),
    ("200100000000040000", "ﾄﾏﾄ"),
    ("200100000000050000", "パパイヤ"),
]


def master() -> CropMaster:
    return CropMaster.from_items(
        [{"cropsNameCode": code, "cropsName": name, "synonymNames": []} for code, name in ITEMS]
    )


def matched() -> list[CropLink]:
    return match_crop_vocabulary(master(), Graph().parse(data=VOCABULARY, format="turtle"))


def test_name_equal_to_exactly_one_preferred_label_is_linked() -> None:
    links = {link.code: link for link in matched()}
    assert links["200100000000010000"] == CropLink("200100000000010000", "なす", f"{CVO}C1", "ナス")
    assert links["200100000000040000"].target == f"{CVO}C6"  # 半角カタカナも同じ名前として扱う
    assert links["200000000000000000"].target == f"{CVO}C5"  # 基本の作物群


def test_doubtful_matches_are_left_out() -> None:
    codes = {link.code for link in matched()}
    assert "200100000000020000" not in codes  # 別名でしか一致しない
    assert "200100000000030000" not in codes  # 一致する概念が2つある
    assert "200100000000050000" not in codes  # 別の概念の別名とも一致する(同じ名前の別のもの)
    assert "200000000000000001" not in codes  # 除外の付いた項目は対象にしない


def test_links_survive_a_round_trip_through_the_file(tmp_path: Path) -> None:
    path = tmp_path / "cvo.csv"
    write_links(matched(), path)
    assert read_links(path) == matched()
    assert (
        path.read_text(encoding="utf-8").splitlines()[0]
        == "作物コード,適用表の作物名,CVO の URI,CVO の名前"
    )


def test_links_become_close_matches() -> None:
    graph = build_links(U, matched())
    assert (U.crop("200100000000010000"), SKOS.closeMatch, URIRef(f"{CVO}C1")) in graph
    assert len(graph) == 3


def test_outside_resources_named_by_the_linked_concept_are_carried_over(tmp_path: Path) -> None:
    onward = onward_links(matched(), Graph().parse(data=VOCABULARY, format="turtle"))
    eggplant = [link for link in onward if link.code == "200100000000010000"]
    # CVO の中の概念どうしの対応は引かない。DBpedia はページではなくリソースの URI にする
    assert eggplant == [
        OnwardLink(
            "200100000000010000",
            "なす",
            f"{CVO}C1",
            "AGROVOC",
            "http://aims.fao.org/aos/agrovoc/c_2729",
        ),
        OnwardLink(
            "200100000000010000",
            "なす",
            f"{CVO}C1",
            "DBpedia Japanese",
            "http://ja.dbpedia.org/resource/ナス",
        ),
    ]
    path = tmp_path / "via_cvo.csv"
    write_onward(onward, path)
    assert read_onward(path) == onward
    graph = build_links(U, matched(), onward)
    assert (
        U.crop("200100000000010000"),
        RDFS.seeAlso,
        URIRef("http://ja.dbpedia.org/resource/ナス"),
    ) in graph
