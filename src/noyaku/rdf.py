"""元データと読み方の規則を RDF にする。

URI は、元データが持つ番号(作物コード、病害虫コード、登録番号)から作る。
適用情報の行には番号がないので、行の内容から作る。内容が同じなら、いつ作っても同じ URI になる。

文書になるのは、作物項目・病害虫雑草・製品・語彙・データの説明。
適用情報は製品の文書の中、登録の及び方は対象の作物の文書の中の項目(# 付きの URI)にする。
"""

import hashlib
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from importlib import resources
from typing import Any

from rdflib import OWL, RDF, RDFS, Graph, Literal, Namespace, URIRef
from rdflib.namespace import DCTERMS, SKOS, XSD

from noyaku import crops as crop_kinds
from noyaku import rules
from noyaku.crops import CropMaster, normalize_name, parse_crop_name
from noyaku.source_files import (
    CROP_NAME_COLUMN,
    PEST_COLUMN,
    REGISTER_NUMBER_COLUMN,
    SourceFileError,
)
from noyaku.usage_time import parse_pre_harvest_days

DEFAULT_BASE = "https://tsutsuhiro.github.io/noyaku-rules-lod/"
QA_DOCUMENT = "https://www.maff.go.jp/j/nouyaku/attach/pdf/index-2.pdf"
SOURCE_SYSTEM = "https://pesticide.maff.go.jp/"
LANG = "ja"

Triple = tuple[Any, Any, Any]

KIND_SLUGS = {
    crop_kinds.KIND_BASE_GROUP: "base-group",
    crop_kinds.KIND_BASE_CROP: "base-crop",
    crop_kinds.KIND_EXCLUSION: "exclusion",
    crop_kinds.KIND_CONDITION: "condition",
    crop_kinds.KIND_EXCLUSION_WITH_CONDITION: "condition-and-exclusion",
    crop_kinds.KIND_ALIAS: "alias",
    crop_kinds.KIND_UNINTERPRETED: "uninterpreted",
}

BASIS_SLUGS = {
    rules.BASIS_DIRECT: "direct",
    rules.BASIS_OWN_CONDITION: "direct-with-condition",
    rules.BASIS_MUTUAL_ALIAS: "mutual-alias",
    rules.BASIS_BASE_OF_ALIAS: "base-of-alias",
    rules.BASIS_GROUP: "group",
    rules.BASIS_GROUP_EXCLUSION: "group-with-exclusion",
    rules.BASIS_GROUP_CONDITION: "group-with-condition",
    rules.BASIS_OLD_GROUP: "old-group",
    rules.BASIS_FORMER_CLASS: "former-class",
    rules.BASIS_EXCLUDED: "excluded",
    rules.BASIS_NOT_EXTENDED: "not-extended",
    rules.BASIS_UNINTERPRETED: "uninterpreted",
}

_QA_ITEM = re.compile(r"Q([0-9]+)")
_DATE = re.compile(r"([0-9]{4})/([0-9]{2})/([0-9]{2})")
_DECIMAL = re.compile(r"[0-9]+(\.[0-9]+)?")


@dataclass(frozen=True)
class Uris:
    base: str

    @property
    def vocab(self) -> Namespace:
        return Namespace(self.base + "vocab#")

    @property
    def crop_scheme(self) -> URIRef:
        return URIRef(self.base + "crop/")

    def crop(self, code: str) -> URIRef:
        return URIRef(f"{self.base}crop/{code}")

    def pest(self, code: str) -> URIRef:
        return URIRef(f"{self.base}pest/{code}")

    def product(self, number: str) -> URIRef:
        return URIRef(f"{self.base}product/{number}")

    def application(self, identifier: str) -> URIRef:
        """適用情報は、製品の文書の中の1項目。"""
        number, digest = identifier.split("-")
        return URIRef(f"{self.base}product/{number}#a-{digest}")

    def reach(self, registered: str, target: str) -> URIRef:
        """登録の及び方は、対象の作物の文書の中の1項目。"""
        return URIRef(f"{self.base}crop/{target}#reach-{registered}")

    def kind(self, label: str) -> URIRef:
        return self.vocab[f"kind-{KIND_SLUGS[label]}"]

    def basis(self, label: str) -> URIRef:
        return self.vocab[f"basis-{BASIS_SLUGS[label]}"]

    def qa(self, ref: str) -> URIRef:
        matched = _QA_ITEM.fullmatch(ref)
        return self.vocab[f"qa-{'q' + matched.group(1) if matched else 'principle'}"]


def _ja(text: str) -> Literal:
    return Literal(text, lang=LANG)


def _graph(uris: Uris) -> Graph:
    graph = Graph()
    graph.bind("nrl", uris.vocab)
    graph.bind("skos", SKOS)
    graph.bind("dcterms", DCTERMS)
    return graph


# 語彙。(名前, 日本語の名前, 英語の名前, 説明)
_CLASSES = [
    (
        "CropItem",
        "作物項目",
        "Crop item",
        "登録に使われる作物名の1つ。作物群、個別の作物、除外や条件の付いた名前を含む。",
    ),
    ("Pest", "病害虫・雑草", "Pest or weed", "適用の対象になる病害虫または雑草の名前。"),
    ("Product", "農薬の製品", "Pesticide product", "登録番号を持つ農薬の製品。"),
    (
        "Application",
        "適用情報",
        "Registered application",
        "ある製品の登録内容の1行。作物名、病害虫、使用方法、時期、回数など。",
    ),
    (
        "Reach",
        "登録の及び方",
        "Reach of a registered crop name",
        "ある作物名での登録が、ある作物に及ぶかどうかと、その根拠。",
    ),
    (
        "QaItem",
        "通知の Q&A の項目",
        "Item of the official Q&A",
        "読み方の根拠になる、通知の Q&A の項目。",
    ),
]

_PROPERTIES = [
    (
        "kind",
        "項目の種類",
        "kind of crop item",
        "作物項目が、基本の作物群・個別作物・除外付きなどのどれか。",
    ),
    ("baseItem", "基本の項目", "base item", "同じ分類の、条件も除外も付かない作物項目。"),
    (
        "excludes",
        "除外する作物",
        "excludes",
        "「〜を除く」と書かれた作物項目。作物群のこともある。",
    ),
    ("condition", "条件", "condition", "名前に付いた栽培条件などの語。"),
    (
        "unresolvedExclusion",
        "解決できない除外の語",
        "unresolved exclusion term",
        "作物項目に対応づけられなかった、除外の語。",
    ),
    ("registeredAs", "登録された作物名", "registered as", "登録に書かれた作物項目。"),
    ("targetCrop", "対象の作物", "target crop", "及ぶかどうかを見る、個別の作物。"),
    ("basis", "根拠", "basis", "及ぶ、または及ばないと読む根拠の種類。"),
    ("covers", "及ぶ", "covers", "登録が対象の作物に及ぶと読めるとき true。"),
    (
        "level",
        "段",
        "level",
        "0 は作物そのもの。数が大きいほど広い作物群を経由する。小さい段の登録が優先する。",
    ),
    (
        "needsReview",
        "確かめが要る",
        "needs review",
        "除外や条件、旧い作物群を経由するため、製品のラベルで確かめるべきとき true。",
    ),
    ("basedOn", "根拠の項目", "based on", "読み方の根拠になる Q&A の項目。"),
    ("product", "製品", "product", "この適用情報が属する製品。"),
    (
        "crop",
        "作物項目",
        "crop item",
        "登録された作物名に対応する作物項目。一覧にない名前には付かない。",
    ),
    (
        "registeredCropName",
        "登録された作物名(原文)",
        "registered crop name",
        "元データに書かれた作物名のまま。",
    ),
    (
        "pest",
        "病害虫・雑草",
        "pest or weed",
        "登録された名前に対応する病害虫・雑草。同じ名前が2つの番号を持つときは付かない。",
    ),
    (
        "registeredPestName",
        "登録された病害虫・雑草の名前(原文)",
        "registered pest name",
        "元データに書かれた名前のまま。",
    ),
    ("registrationNumber", "登録番号", "registration number", "農薬の登録番号。"),
    ("productType", "農薬の種類", "type of pesticide", "有効成分と剤型による種類の名前。"),
    ("use", "用途", "use", "殺虫剤、殺菌剤、除草剤など。"),
    ("registeredOn", "登録年月日", "date of registration", "製品が登録された日。"),
    ("method", "使用方法", "method of use", "散布、土壌混和など。"),
    ("zone", "適用地帯", "zone", "適用される地帯。"),
    ("place", "適用場所", "place", "適用される場所。"),
    ("soil", "適用土壌", "soil", "適用される土壌。"),
    (
        "mixedWith",
        "適用農薬名称",
        "pesticide it is applied with",
        "展着剤などで、一緒に使う農薬の名称。",
    ),
    ("dilution", "希釈倍数・使用量", "dilution or dose", "元データの文のまま。"),
    ("dilutionMin", "希釈倍数・使用量(最小)", "dilution or dose, minimum", "元データの数値。"),
    ("dilutionMax", "希釈倍数・使用量(最大)", "dilution or dose, maximum", "元データの数値。"),
    (
        "dilutionUnitCode",
        "希釈倍数・使用量(単位の番号)",
        "dilution or dose, unit code",
        "元データの単位の番号。",
    ),
    ("usageTime", "使用時期", "time of use", "元データの文のまま。"),
    (
        "preHarvestDays",
        "収穫前日数",
        "days before harvest",
        "使用時期の文の全体が「収穫N日前まで」または「収穫前日まで」のときだけ付く日数。前日は 1。",
    ),
    ("purpose", "使用目的", "purpose", "植物成長調整剤などの使用目的。"),
    ("sprayVolume", "散布液量", "spray volume", "元データの文のまま。"),
    ("sprayVolumeMin", "散布液量(最小)", "spray volume, minimum", "元データの数値。"),
    ("sprayVolumeMax", "散布液量(最大)", "spray volume, maximum", "元データの数値。"),
    (
        "sprayVolumeUnitCode",
        "散布液量(単位の番号)",
        "spray volume, unit code",
        "元データの単位の番号。",
    ),
    ("fumigationTime", "くん蒸時間", "fumigation time", "元データの文のまま。"),
    ("fumigationTemperature", "くん蒸温度", "fumigation temperature", "元データの文のまま。"),
    ("useCount", "本剤の使用回数", "number of uses of this product", "元データの文のまま。"),
    *[
        (
            f"totalUseCount{n}",
            f"総使用回数{n}",
            f"total number of uses, ingredient {n}",
            f"{n}番目の有効成分を含む農薬の総使用回数。元データの文のまま。",
        )
        for n in range(1, 6)
    ],
]

_KIND_NOTES = {
    crop_kinds.KIND_BASE_GROUP: "作物群そのもの。",
    crop_kinds.KIND_BASE_CROP: "個別の作物そのもの。",
    crop_kinds.KIND_EXCLUSION: "作物群から、名指しした作物を除いたもの。",
    crop_kinds.KIND_CONDITION: "栽培条件などが付いたもの。",
    crop_kinds.KIND_EXCLUSION_WITH_CONDITION: "条件と除外の両方が付いたもの。",
    crop_kinds.KIND_ALIAS: "別名、廃止された作物群、品種名など。",
    crop_kinds.KIND_UNINTERPRETED: "名前の読み方を決められないもの。及ぶとは扱わない。",
}


def build_vocabulary(uris: Uris) -> Graph:
    graph = _graph(uris)
    vocab = uris.vocab
    ontology = URIRef(str(vocab)[:-1])
    graph.add((ontology, RDF.type, OWL.Ontology))
    graph.add((ontology, DCTERMS.title, _ja("農薬登録の読み方の語彙")))
    graph.add(
        (
            ontology,
            DCTERMS.title,
            Literal("Vocabulary for reading pesticide registrations", lang="en"),
        )
    )
    for kind, entries in ((OWL.Class, _CLASSES), (RDF.Property, _PROPERTIES)):
        for name, ja, en, comment in entries:
            term = vocab[name]
            graph.add((term, RDF.type, kind))
            graph.add((term, RDFS.label, _ja(ja)))
            graph.add((term, RDFS.label, Literal(en, lang="en")))
            graph.add((term, RDFS.comment, _ja(comment)))
            graph.add((term, RDFS.isDefinedBy, ontology))
    for label, note in _KIND_NOTES.items():
        graph.add((uris.kind(label), RDF.type, SKOS.Concept))
        graph.add((uris.kind(label), SKOS.prefLabel, _ja(label)))
        graph.add((uris.kind(label), SKOS.definition, _ja(note)))
    for label in BASIS_SLUGS:
        graph.add((uris.basis(label), RDF.type, SKOS.Concept))
        graph.add((uris.basis(label), SKOS.prefLabel, _ja(label)))
    for ref in (rules.REF_PRINCIPLE, *(f"Q{n}" for n in range(1, 14))):
        graph.add((uris.qa(ref), RDF.type, vocab.QaItem))
        graph.add((uris.qa(ref), RDFS.label, _ja(ref)))
        graph.add((uris.qa(ref), DCTERMS.isPartOf, URIRef(QA_DOCUMENT)))
    return graph


def build_shapes(uris: Uris) -> Graph:
    """データが満たすべき形(SHACL)。"""
    template = resources.files("noyaku").joinpath("shapes.ttl").read_text(encoding="utf-8")
    text = template.replace("{vocab}", str(uris.vocab)).replace("{base}", uris.base)
    return Graph().parse(data=text, format="turtle")


def build_crops(uris: Uris, master: CropMaster) -> Graph:
    graph = _graph(uris)
    vocab = uris.vocab
    graph.add((uris.crop_scheme, RDF.type, SKOS.ConceptScheme))
    graph.add((uris.crop_scheme, DCTERMS.title, _ja("農薬登録の作物項目")))
    graph.add((uris.crop_scheme, DCTERMS.source, URIRef(SOURCE_SYSTEM)))
    for crop in master.crops:
        node = uris.crop(crop.code)
        kind = master.kind(crop.code)
        graph.add((node, RDF.type, vocab.CropItem))
        graph.add((node, RDF.type, SKOS.Concept))
        graph.add((node, SKOS.inScheme, uris.crop_scheme))
        graph.add((node, SKOS.prefLabel, _ja(crop.name)))
        if crop.raw_name != crop.name:
            graph.add((node, SKOS.altLabel, _ja(crop.raw_name)))
        for synonym in crop.synonyms:
            graph.add((node, SKOS.altLabel, _ja(synonym)))
        graph.add((node, SKOS.notation, Literal(crop.code)))
        graph.add((node, vocab.kind, uris.kind(kind)))
        if crop.is_base:
            parents = master.ancestor_groups(crop.code)
            if parents:
                graph.add((node, SKOS.broader, uris.crop(parents[0].code)))
            else:
                graph.add((node, SKOS.topConceptOf, uris.crop_scheme))
            continue
        base = master.base_of(crop.code)
        if base is not None:
            graph.add((node, vocab.baseItem, uris.crop(base.code)))
        if kind == crop_kinds.KIND_UNINTERPRETED:
            continue
        for condition in parse_crop_name(crop.name).conditions:
            graph.add((node, vocab.condition, _ja(condition)))
        resolved, unresolved = master.resolve_exclusions(crop.code)
        for excluded in resolved:
            graph.add((node, vocab.excludes, uris.crop(excluded.code)))
        for term in unresolved:
            graph.add((node, vocab.unresolvedExclusion, _ja(term)))
    return graph


def build_reach(uris: Uris, master: CropMaster) -> Graph:
    """登録された作物名ごとに、どの個別の作物に及ぶかを書き出す。"""
    graph = _graph(uris)
    vocab = uris.vocab
    targets = [c for c in master.crops if master.kind(c.code) == crop_kinds.KIND_BASE_CROP]
    for registered in master.crops:
        for target in targets:
            coverage = rules.relate(master, registered, target)
            if coverage is None:
                continue
            node = uris.reach(registered.code, target.code)
            graph.add((node, RDF.type, vocab.Reach))
            graph.add((node, vocab.registeredAs, uris.crop(registered.code)))
            graph.add((node, vocab.targetCrop, uris.crop(target.code)))
            graph.add((node, vocab.basis, uris.basis(coverage.basis)))
            graph.add((node, vocab.covers, Literal(coverage.covers)))
            graph.add((node, vocab.level, Literal(coverage.level)))
            graph.add((node, vocab.needsReview, Literal(coverage.needs_review)))
            for ref in coverage.refs:
                graph.add((node, vocab.basedOn, uris.qa(ref)))
    return graph


def build_pests(uris: Uris, pests: list[dict[str, Any]]) -> Graph:
    graph = _graph(uris)
    for pest in pests:
        node = uris.pest(pest["pestsWeedCode"])
        graph.add((node, RDF.type, uris.vocab.Pest))
        graph.add((node, SKOS.prefLabel, _ja(pest["pestsName"])))
        graph.add((node, SKOS.notation, Literal(pest["pestsWeedCode"])))
    return graph


_PRODUCT_COLUMNS = ("農薬の名称", "農薬の種類", "用途", "登録年月日")


def build_products(uris: Uris, rows: Iterable[dict[str, str]]) -> Graph:
    graph = _graph(uris)
    vocab = uris.vocab
    seen: dict[str, tuple[str, ...]] = {}
    for row in rows:
        number = row[REGISTER_NUMBER_COLUMN]
        values = tuple(row[column] for column in _PRODUCT_COLUMNS)
        if seen.setdefault(number, values) != values:
            raise SourceFileError(f"登録番号 {number} の製品の情報が、行によって違う")
    for number, (name, product_type, use, registered_on) in seen.items():
        node = uris.product(number)
        graph.add((node, RDF.type, vocab.Product))
        graph.add((node, SKOS.prefLabel, _ja(name)))
        graph.add((node, vocab.registrationNumber, Literal(number)))
        graph.add((node, vocab.productType, _ja(product_type)))
        graph.add((node, vocab.use, _ja(use)))
        matched = _DATE.fullmatch(registered_on)
        if matched:
            graph.add(
                (node, vocab.registeredOn, Literal("-".join(matched.groups()), datatype=XSD.date))
            )
    return graph


def application_id(row: dict[str, str]) -> str:
    """登録番号と、行の内容の要約。列の並びにはよらない。"""
    content = "\x1f".join(f"{column}\x1e{row[column]}" for column in sorted(row))
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()[:12]
    return f"{row[REGISTER_NUMBER_COLUMN]}-{digest}"


_TEXT_COLUMNS = {
    "使用方法": "method",
    "適用地帯": "zone",
    "適用場所": "place",
    "適用土壌": "soil",
    "適用農薬名称": "mixedWith",
    "希釈倍数使用量": "dilution",
    "使用時期": "usageTime",
    "使用目的": "purpose",
    "散布液量": "sprayVolume",
    "くん蒸時間": "fumigationTime",
    "くん蒸温度": "fumigationTemperature",
    "本剤の使用回数": "useCount",
    "総使用回数１": "totalUseCount1",
    "総使用回数２": "totalUseCount2",
    "総使用回数３": "totalUseCount3",
    "総使用回数４": "totalUseCount4",
    "総使用回数５": "totalUseCount5",
}
_DECIMAL_COLUMNS = {
    "希釈倍数使用量(最小)": "dilutionMin",
    "希釈倍数使用量(最大)": "dilutionMax",
    "散布液量(最小)": "sprayVolumeMin",
    "散布液量(最大)": "sprayVolumeMax",
}
_CODE_COLUMNS = {
    "希釈倍数使用量(単位)": "dilutionUnitCode",
    "散布液量(単位)": "sprayVolumeUnitCode",
}


def pest_index(pests: list[dict[str, Any]]) -> dict[str, str | None]:
    """名前から病害虫の番号を引く表。同じ名前が2つの番号を持つときは、どちらにもつながない。"""
    index: dict[str, str | None] = {}
    for pest in pests:
        name = normalize_name(pest["pestsName"])
        index[name] = None if name in index else pest["pestsWeedCode"]
    return index


def build_applications(
    uris: Uris,
    master: CropMaster,
    pests: list[dict[str, Any]],
    rows: Iterable[dict[str, str]],
) -> Iterator[Triple]:
    vocab = uris.vocab
    pest_codes = pest_index(pests)
    for row in rows:
        node = uris.application(application_id(row))
        yield node, RDF.type, vocab.Application
        yield node, vocab.product, uris.product(row[REGISTER_NUMBER_COLUMN])
        crop_name = row[CROP_NAME_COLUMN]
        if crop_name:
            yield node, vocab.registeredCropName, _ja(crop_name)
            crop = master.by_name(crop_name)
            if crop is not None:
                yield node, vocab.crop, uris.crop(crop.code)
        pest_name = row.get(PEST_COLUMN, "")
        if pest_name:
            yield node, vocab.registeredPestName, _ja(pest_name)
            code = pest_codes.get(normalize_name(pest_name))
            if code is not None:
                yield node, vocab.pest, uris.pest(code)
        for column, name in _TEXT_COLUMNS.items():
            if row.get(column):
                yield node, vocab[name], _ja(row[column])
        for column, name in _DECIMAL_COLUMNS.items():
            if _DECIMAL.fullmatch(row.get(column, "")):
                yield node, vocab[name], Literal(row[column], datatype=XSD.decimal)
        for column, name in _CODE_COLUMNS.items():
            if row.get(column):
                yield node, vocab[name], Literal(row[column])
        days = parse_pre_harvest_days(row.get("使用時期", ""))
        if days is not None:
            yield node, vocab.preHarvestDays, Literal(days)
