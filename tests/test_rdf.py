import pytest
from rdflib import RDF, Graph, Literal, URIRef
from rdflib.namespace import DCTERMS, SKOS, XSD

from noyaku.crops import CropMaster
from noyaku.rdf import (
    Uris,
    application_id,
    build_applications,
    build_crops,
    build_pests,
    build_products,
    build_reach,
    build_vocabulary,
)
from noyaku.source_files import SourceFileError

BASE = "https://example.org/n/"
U = Uris(BASE)
V = U.vocab

VEGETABLES = "200000000000000000"
VEGETABLES_EXCEPT_EGGPLANT = "200000000000000001"
FRUIT_VEGETABLES = "200100000000000000"
EGGPLANT = "200100000000010000"
TOMATO = "200100000000020000"


def master() -> CropMaster:
    items = [
        (VEGETABLES, "野菜類"),
        (VEGETABLES_EXCEPT_EGGPLANT, "野菜類（なすを除く）"),
        (FRUIT_VEGETABLES, "果菜類"),
        (EGGPLANT, "なす"),
        (TOMATO, "トマト"),
    ]
    return CropMaster.from_items(
        [{"cropsNameCode": code, "cropsName": name, "synonymNames": []} for code, name in items]
    )


PESTS = [{"pestsWeedCode": "00010001", "pestsName": "アブラムシ類"}]


def row(**overrides: str) -> dict[str, str]:
    base = {
        "登録番号": "100",
        "農薬の種類": "試験乳剤",
        "農薬の名称": "しけん乳剤",
        "用途": "殺虫剤",
        "登録年月日": "1948/10/20",
        "作物名称": "なす",
        "病害虫雑草": "アブラムシ類",
        "使用方法": "散布",
        "希釈倍数使用量": "1000～1600倍",
        "希釈倍数使用量(最小)": "1000",
        "希釈倍数使用量(最大)": "1600",
        "希釈倍数使用量(単位)": "0032",
        "使用時期": "収穫7日前まで",
        "本剤の使用回数": "5回以内",
        "総使用回数１": "5回以内",
        "総使用回数２": "",
    }
    return base | overrides


def test_crop_items_carry_name_code_kind_and_hierarchy() -> None:
    graph = build_crops(U, master())
    eggplant = U.crop(EGGPLANT)
    assert (eggplant, RDF.type, V.CropItem) in graph
    assert (eggplant, SKOS.prefLabel, Literal("なす", lang="ja")) in graph
    assert (eggplant, SKOS.notation, Literal(EGGPLANT)) in graph
    assert (eggplant, V.kind, U.kind("基本の個別作物")) in graph
    assert (eggplant, SKOS.broader, U.crop(FRUIT_VEGETABLES)) in graph
    assert (U.crop(FRUIT_VEGETABLES), SKOS.broader, U.crop(VEGETABLES)) in graph
    assert (eggplant, SKOS.broader, U.crop(VEGETABLES)) not in graph


def test_exclusion_item_points_to_its_base_and_to_what_it_excludes() -> None:
    graph = build_crops(U, master())
    item = U.crop(VEGETABLES_EXCEPT_EGGPLANT)
    assert (item, V.baseItem, U.crop(VEGETABLES)) in graph
    assert (item, V.excludes, U.crop(EGGPLANT)) in graph
    assert (item, SKOS.altLabel, Literal("野菜類（なすを除く）", lang="ja")) in graph


def test_reach_states_basis_and_whether_it_covers() -> None:
    graph = build_reach(U, master())
    via_group = U.reach(VEGETABLES, EGGPLANT)
    assert (via_group, V.registeredAs, U.crop(VEGETABLES)) in graph
    assert (via_group, V.targetCrop, U.crop(EGGPLANT)) in graph
    assert (via_group, V.basis, U.basis("作物群経由(基本)")) in graph
    assert (via_group, V.covers, Literal(True)) in graph
    assert (via_group, V.level, Literal(2)) in graph
    excluded = U.reach(VEGETABLES_EXCEPT_EGGPLANT, EGGPLANT)
    assert (excluded, V.basis, U.basis("除外に該当")) in graph
    assert (excluded, V.covers, Literal(False)) in graph
    assert (U.reach(VEGETABLES_EXCEPT_EGGPLANT, TOMATO), V.needsReview, Literal(True)) in graph
    assert (U.reach(TOMATO, EGGPLANT), V.targetCrop, U.crop(EGGPLANT)) not in graph


def test_application_links_product_crop_pest_and_keeps_the_original_text() -> None:
    rows = [row()]
    graph = Graph()
    for triple in build_applications(U, master(), PESTS, rows):
        graph.add(triple)
    node = U.application(application_id(rows[0]))
    assert (node, RDF.type, V.Application) in graph
    assert (node, V.product, U.product("100")) in graph
    assert (node, V.crop, U.crop(EGGPLANT)) in graph
    assert (node, V.registeredCropName, Literal("なす", lang="ja")) in graph
    assert (node, V.pest, U.pest("00010001")) in graph
    assert (node, V.registeredPestName, Literal("アブラムシ類", lang="ja")) in graph
    assert (node, V.usageTime, Literal("収穫7日前まで", lang="ja")) in graph
    assert (node, V.preHarvestDays, Literal(7)) in graph
    assert (node, V.dilutionMin, Literal("1000", datatype=XSD.decimal)) in graph
    assert (node, V.totalUseCount1, Literal("5回以内", lang="ja")) in graph
    assert (node, V.totalUseCount2, None) not in graph


def test_unknown_crop_name_is_kept_as_text_without_a_link() -> None:
    rows = [row(作物名称="まだ一覧にない作物", 使用時期="発生初期")]
    triples = set(build_applications(U, master(), PESTS, rows))
    node = U.application(application_id(rows[0]))
    assert (node, V.registeredCropName, Literal("まだ一覧にない作物", lang="ja")) in triples
    assert not any(s == node and p == V.crop for s, p, _ in triples)
    assert not any(s == node and p == V.preHarvestDays for s, p, _ in triples)


def test_applications_and_reaches_live_inside_the_document_of_their_product_or_crop() -> None:
    assert str(U.application("100-0123456789ab")) == BASE + "product/100#a-0123456789ab"
    assert str(U.reach(VEGETABLES, EGGPLANT)) == f"{BASE}crop/{EGGPLANT}#reach-{VEGETABLES}"
    assert str(U.kind("除外付き")) == BASE + "vocab#kind-exclusion"
    assert str(U.basis("除外に該当")) == BASE + "vocab#basis-excluded"
    assert str(U.qa("Q6")) == BASE + "vocab#qa-q6"
    assert str(U.qa("Q&A 基本的な考え方")) == BASE + "vocab#qa-principle"


def test_pest_name_with_two_codes_is_kept_as_text_without_a_link() -> None:
    pests = [*PESTS, {"pestsWeedCode": "00010002", "pestsName": "アブラムシ類"}]
    rows = [row()]
    triples = set(build_applications(U, master(), pests, rows))
    node = U.application(application_id(rows[0]))
    assert (node, V.registeredPestName, Literal("アブラムシ類", lang="ja")) in triples
    assert not any(s == node and p == V.pest for s, p, _ in triples)


def test_application_id_depends_on_content_not_on_order() -> None:
    first, second = row(), row(作物名称="トマト")
    assert application_id(first) != application_id(second)
    assert application_id(first) == application_id(dict(reversed(first.items())))
    assert application_id(first).startswith("100-")
    forward = set(build_applications(U, master(), PESTS, [first, second, first]))
    backward = set(build_applications(U, master(), PESTS, [second, first]))
    assert forward == backward


def test_products_carry_name_type_use_and_registration_date() -> None:
    graph = build_products(U, [row(), row(作物名称="トマト")])
    product = U.product("100")
    assert (product, RDF.type, V.Product) in graph
    assert (product, SKOS.prefLabel, Literal("しけん乳剤", lang="ja")) in graph
    assert (product, V.registrationNumber, Literal("100")) in graph
    assert (product, V.productType, Literal("試験乳剤", lang="ja")) in graph
    assert (product, V.registeredOn, Literal("1948-10-20", datatype=XSD.date)) in graph


def test_product_with_two_names_is_refused() -> None:
    with pytest.raises(SourceFileError):
        build_products(U, [row(), row(農薬の名称="別の名前")])


def test_pests_carry_name_and_code() -> None:
    graph = build_pests(U, PESTS)
    assert (U.pest("00010001"), SKOS.prefLabel, Literal("アブラムシ類", lang="ja")) in graph
    assert (U.pest("00010001"), SKOS.notation, Literal("00010001")) in graph


def test_vocabulary_defines_every_term_the_data_uses() -> None:
    vocabulary = build_vocabulary(U)
    data = build_crops(U, master()) + build_reach(U, master()) + build_products(U, [row()])
    for triple in build_applications(U, master(), PESTS, [row()]):
        data.add(triple)
    used = {p for _, p, _ in data if str(p).startswith(str(V))}
    used |= {o for _, p, o in data if p == RDF.type and str(o).startswith(str(V))}
    undefined = sorted(term for term in used if (URIRef(term), RDF.type, None) not in vocabulary)
    assert undefined == []
    assert (URIRef(str(V)[:-1]), DCTERMS.title, None) in vocabulary
