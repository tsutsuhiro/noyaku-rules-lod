"""元データと読み方の規則を RDF にする。

URI は、元データが持つ番号(作物コード、病害虫コード、登録番号)から作る。
適用表の行には番号がないので、行の内容から作る。内容が同じなら、いつ作っても同じ URI になる。

文書になるのは、作物名・病害虫雑草・製品・語彙・データの説明。
適用表の行は製品の文書の中、判定は対象の作物の文書の中の項目(# 付きの URI)にする。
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
REPOSITORY = "https://github.com/tsutsuhiro/noyaku-rules-lod"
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
        """適用表の行は、製品の文書の中の1項目。"""
        number, digest = identifier.split("-")
        return URIRef(f"{self.base}product/{number}#a-{digest}")

    def reach(self, registered: str, target: str) -> URIRef:
        """作物名の登録を作物に使えるかの判定は、対象の作物の文書の中の1項目。"""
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
        "作物名",
        "Crop name in registrations",
        "適用表に書かれる作物名。作物の名前のほか、作物群の名前や、条件の付いた名前、一部の作物を除いた名前を含む。",
    ),
    ("Pest", "病害虫・雑草", "Pest or weed", "適用表に書かれる病害虫または雑草の名前。"),
    ("Product", "農薬", "Pesticide product", "登録番号を持つ農薬(1つの製品)。"),
    (
        "Application",
        "適用表の行",
        "Row of the application table",
        "農薬の適用表の1行。作物名、病害虫・雑草、使用方法、使用時期、使用回数などを持つ。",
    ),
    (
        "Reach",
        "作物名が作物を対象に含むかの判定",
        "Whether a registered crop name covers a crop",
        "適用表にある作物名が書かれているとき、ある作物がその対象に含まれるかと、その根拠。",
    ),
    (
        "QaItem",
        "通知の Q&A の項目",
        "Item of the official Q&A",
        "判定の根拠になる、農林水産省の通知の Q&A の項目。",
    ),
]

_AS_WRITTEN = "元データに書かれたとおりの文。"
_AS_NUMBER = "元データの数値。"
_PROPERTIES = [
    (
        "kind",
        "作物名の種類",
        "kind of crop name",
        "作物群、個別の作物、一部の作物を除いた名前など、作物名の種類。",
    ),
    (
        "baseItem",
        "もとの作物名",
        "base crop name",
        "同じ分類で、条件が付かず、作物も除かない作物名。",
    ),
    (
        "excludes",
        "除かれる作物名",
        "excludes",
        "「〜を除く」で除かれる作物名。作物群のこともある。",
    ),
    ("condition", "条件", "condition", "作物名に付いた栽培条件などの語。"),
    (
        "unresolvedExclusion",
        "「〜を除く」の語のうち、作物名に対応づけられないもの",
        "unresolved exclusion term",
        "「〜を除く」に書かれた語のうち、作物名の一覧に見つからないもの。",
    ),
    ("registeredAs", "適用表の作物名", "registered crop name", "判定する、適用表の作物名。"),
    ("targetCrop", "判定する作物", "target crop", "対象に含まれるかを判定する作物。"),
    ("basis", "根拠", "basis", "対象、または対象外と判定した根拠の種類。"),
    ("covers", "対象に含む", "covers", "判定する作物が、その作物名の対象に含まれるとき true。"),
    (
        "level",
        "作物名の広さ",
        "levels up",
        "0 は判定する作物そのもの、1 はすぐ上の作物群で、数が大きいほど広い作物群。"
        "同じ農薬の適用表に複数の作物名の行があるときは、広さの小さい行に従う。",
    ),
    (
        "needsReview",
        "ラベルで確認",
        "needs checking on the label",
        "条件の付いた作物名、一部の作物を除いた作物名、廃止された作物群による判定と、"
        "判断できない判定のとき true。農薬のラベルで確認する必要がある。",
    ),
    ("basedOn", "根拠の Q&A", "based on", "判定の根拠になる Q&A の項目。"),
    ("product", "農薬", "product", "この行が属する農薬。"),
    (
        "crop",
        "作物名",
        "crop name",
        "行の作物名に対応する作物名。作物名の一覧にない名前には付かない。",
    ),
    (
        "registeredCropName",
        "作物名(原文)",
        "crop name as written",
        "元データに書かれたとおりの作物名。",
    ),
    (
        "pest",
        "病害虫・雑草",
        "pest or weed",
        "行の病害虫・雑草名に対応する病害虫・雑草。同じ名前に番号が2つあるときは付かない。",
    ),
    (
        "registeredPestName",
        "病害虫・雑草(原文)",
        "pest name as written",
        "元データに書かれたとおりの病害虫・雑草名。",
    ),
    ("registrationNumber", "登録番号", "registration number", "農薬の登録番号。"),
    ("productType", "農薬の種類", "type of pesticide", "有効成分と剤型を表す種類名。"),
    ("use", "用途", "use", "殺虫剤、殺菌剤、除草剤など。"),
    ("registeredOn", "登録年月日", "date of registration", "農薬が登録された日。"),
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
    ("dilution", "希釈倍数・使用量", "dilution or dose", _AS_WRITTEN),
    ("dilutionMin", "希釈倍数・使用量(最小)", "dilution or dose, minimum", _AS_NUMBER),
    ("dilutionMax", "希釈倍数・使用量(最大)", "dilution or dose, maximum", _AS_NUMBER),
    (
        "dilutionUnitCode",
        "希釈倍数・使用量の単位コード",
        "dilution or dose, unit code",
        "元データの単位コード。",
    ),
    ("usageTime", "使用時期", "time of use", _AS_WRITTEN),
    (
        "preHarvestDays",
        "収穫前日数",
        "days before harvest",
        "使用時期の欄が「収穫N日前まで」または「収穫前日まで」だけのときに付く日数。収穫前日は 1。",
    ),
    ("purpose", "使用目的", "purpose", "植物成長調整剤などの使用目的。"),
    ("sprayVolume", "散布液量", "spray volume", _AS_WRITTEN),
    ("sprayVolumeMin", "散布液量(最小)", "spray volume, minimum", _AS_NUMBER),
    ("sprayVolumeMax", "散布液量(最大)", "spray volume, maximum", _AS_NUMBER),
    (
        "sprayVolumeUnitCode",
        "散布液量の単位コード",
        "spray volume, unit code",
        "元データの単位コード。",
    ),
    ("fumigationTime", "くん蒸時間", "fumigation time", _AS_WRITTEN),
    ("fumigationTemperature", "くん蒸温度", "fumigation temperature", _AS_WRITTEN),
    ("useCount", "本剤の使用回数", "number of uses of this product", _AS_WRITTEN),
    *[
        (
            f"totalUseCount{n}",
            f"総使用回数({n}番目の有効成分)",
            f"total number of uses, ingredient {n}",
            f"{n}番目の有効成分を含む農薬の総使用回数。元データに書かれたとおりの文。",
        )
        for n in range(1, 6)
    ],
]

_TEXT = "text"
_CODE_LIST = "code list"
# 属性ごとの (主語のクラス, 値の種類)。値の種類は、クラスの名前か、下の _RANGES の鍵
_SIGNATURES = {
    "kind": ("CropItem", _CODE_LIST),
    "baseItem": ("CropItem", "CropItem"),
    "excludes": ("CropItem", "CropItem"),
    "condition": ("CropItem", _TEXT),
    "unresolvedExclusion": ("CropItem", _TEXT),
    "registeredAs": ("Reach", "CropItem"),
    "targetCrop": ("Reach", "CropItem"),
    "basis": ("Reach", _CODE_LIST),
    "covers": ("Reach", "boolean"),
    "level": ("Reach", "integer"),
    "needsReview": ("Reach", "boolean"),
    "basedOn": ("Reach", "QaItem"),
    "product": ("Application", "Product"),
    "crop": ("Application", "CropItem"),
    "pest": ("Application", "Pest"),
    "registrationNumber": ("Product", "string"),
    "productType": ("Product", _TEXT),
    "use": ("Product", _TEXT),
    "registeredOn": ("Product", "date"),
    "dilutionMin": ("Application", "decimal"),
    "dilutionMax": ("Application", "decimal"),
    "dilutionUnitCode": ("Application", "string"),
    "sprayVolumeMin": ("Application", "decimal"),
    "sprayVolumeMax": ("Application", "decimal"),
    "sprayVolumeUnitCode": ("Application", "string"),
    "preHarvestDays": ("Application", "integer"),
}
_RANGES = {
    _TEXT: RDF.langString,
    _CODE_LIST: SKOS.Concept,
    "boolean": XSD.boolean,
    "integer": XSD.integer,
    "decimal": XSD.decimal,
    "date": XSD.date,
    "string": XSD.string,
}
# 既存の語彙との関係
_SUPERCLASSES = {"CropItem": SKOS.Concept, "Pest": SKOS.Concept}
_SUPERPROPERTIES = {"registrationNumber": DCTERMS.identifier}
VOCABULARY_LICENSE = "https://creativecommons.org/licenses/by/4.0/"
VANN = Namespace("http://purl.org/vocab/vann/")
VOCABULARY_NOTE = (
    "農薬の適用表の行と、適用表の作物名がどの作物を対象に含むかの判定を書き表すための語彙。"
    "作物名と病害虫・雑草は SKOS の概念として扱う。"
)

# 公開する表示名。内部の識別子(crops.KIND_*、rules.BASIS_*)とは別に持つ
KIND_LABELS = {
    crop_kinds.KIND_BASE_GROUP: "作物群",
    crop_kinds.KIND_BASE_CROP: "個別の作物",
    crop_kinds.KIND_EXCLUSION: "一部の作物を除いた作物名",
    crop_kinds.KIND_CONDITION: "条件の付いた作物名",
    crop_kinds.KIND_EXCLUSION_WITH_CONDITION: "条件が付き、一部の作物を除いた作物名",
    crop_kinds.KIND_ALIAS: "別名・廃止された作物群・品種名",
    crop_kinds.KIND_UNINTERPRETED: "判断できない作物名",
}
_KIND_NOTES = {
    crop_kinds.KIND_BASE_GROUP: "条件が付かず、作物も除かない作物群。",
    crop_kinds.KIND_BASE_CROP: "条件の付かない、1つの作物。",
    crop_kinds.KIND_EXCLUSION: "作物群などから、「〜を除く」で一部の作物を除いた作物名。",
    crop_kinds.KIND_CONDITION: "栽培条件などが付いた作物名。",
    crop_kinds.KIND_EXCLUSION_WITH_CONDITION: "条件と「〜を除く」の両方が付いた作物名。",
    crop_kinds.KIND_ALIAS: "別名、廃止された作物群、品種名など。",
    crop_kinds.KIND_UNINTERPRETED: "書き方から対象を判断できない作物名。対象とは扱わない。",
}
BASIS_LABELS = {
    rules.BASIS_DIRECT: "この作物そのものの名前",
    rules.BASIS_OWN_CONDITION: "この作物そのものの名前(条件付き)",
    rules.BASIS_MUTUAL_ALIAS: "同じ作物として扱う別名(みずなとみぶな)",
    rules.BASIS_BASE_OF_ALIAS: "もとの作物の名前(別名の作物も対象)",
    rules.BASIS_GROUP: "この作物を含む作物群",
    rules.BASIS_GROUP_EXCLUSION: "この作物を含む作物群(この作物は除かれていない)",
    rules.BASIS_GROUP_CONDITION: "この作物を含む作物群(条件付き)",
    rules.BASIS_OLD_GROUP: "廃止された作物群(廃止前にこの作物を含んでいた)",
    rules.BASIS_FORMER_CLASS: "分類が移る前にこの作物を含んでいた作物群",
    rules.BASIS_EXCLUDED: "この作物を含む作物群(この作物は除かれている)",
    rules.BASIS_NOT_EXTENDED: "品種名・別名(その名前の作物だけが対象)",
    rules.BASIS_UNINTERPRETED: "判断できない作物名",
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
    graph.add((ontology, DCTERMS.description, _ja(VOCABULARY_NOTE)))
    graph.add((ontology, DCTERMS.license, URIRef(VOCABULARY_LICENSE)))
    graph.add((ontology, VANN.preferredNamespacePrefix, Literal("nrl")))
    graph.add((ontology, VANN.preferredNamespaceUri, Literal(str(vocab))))

    def describe_term(name: str, ja: str, en: str, comment: str) -> URIRef:
        term = vocab[name]
        graph.add((term, RDFS.label, _ja(ja)))
        graph.add((term, RDFS.label, Literal(en, lang="en")))
        graph.add((term, RDFS.comment, _ja(comment)))
        graph.add((term, RDFS.isDefinedBy, ontology))
        return term

    for name, ja, en, comment in _CLASSES:
        term = describe_term(name, ja, en, comment)
        graph.add((term, RDF.type, OWL.Class))
        if name in _SUPERCLASSES:
            graph.add((term, RDFS.subClassOf, _SUPERCLASSES[name]))
    for name, ja, en, comment in _PROPERTIES:
        term = describe_term(name, ja, en, comment)
        domain, value = _SIGNATURES.get(name, ("Application", _TEXT))
        linked = value not in _RANGES or value == _CODE_LIST
        graph.add((term, RDF.type, OWL.ObjectProperty if linked else OWL.DatatypeProperty))
        graph.add((term, RDFS.domain, vocab[domain]))
        graph.add((term, RDFS.range, _RANGES.get(value) or vocab[value]))
        if name in _SUPERPROPERTIES:
            graph.add((term, RDFS.subPropertyOf, _SUPERPROPERTIES[name]))
    schemes = (
        (vocab.kinds, "作物名の種類", "Kinds of crop name", [uris.kind(k) for k in _KIND_NOTES]),
        (vocab.bases, "判定の根拠", "Bases of a judgment", [uris.basis(b) for b in BASIS_SLUGS]),
    )
    for scheme, ja, en, members in schemes:
        graph.add((scheme, RDF.type, SKOS.ConceptScheme))
        graph.add((scheme, SKOS.prefLabel, _ja(ja)))
        graph.add((scheme, SKOS.prefLabel, Literal(en, lang="en")))
        graph.add((scheme, RDFS.isDefinedBy, ontology))
        for member in members:
            graph.add((member, RDF.type, SKOS.Concept))
            graph.add((member, SKOS.inScheme, scheme))
            graph.add((member, SKOS.topConceptOf, scheme))
    for kind_id, note in _KIND_NOTES.items():
        graph.add((uris.kind(kind_id), SKOS.prefLabel, _ja(KIND_LABELS[kind_id])))
        graph.add((uris.kind(kind_id), SKOS.definition, _ja(note)))
    for basis_id in BASIS_SLUGS:
        graph.add((uris.basis(basis_id), SKOS.prefLabel, _ja(BASIS_LABELS[basis_id])))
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
    graph.add((uris.crop_scheme, DCTERMS.title, _ja("農薬登録の作物名")))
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
    """登録された作物名ごとに、どの個別の作物に使えるかを書き出す。"""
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
