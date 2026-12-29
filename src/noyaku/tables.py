"""RDF と同じ内容を、表(CSV)にして書き出す。列の定義は CSVW のメタデータにする。

表の行は RDF のトリプルから作るので、RDF と表の内容は同じになる。
列の定義(Column)から、CSV の見出しと、CSVW のメタデータの両方を作る。
"""

import csv
import hashlib
import json
from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from rdflib import RDF, RDFS, Literal, URIRef
from rdflib.namespace import DCTERMS, SKOS

from noyaku import reach, rules
from noyaku.crops import KIND_BASE_CROP, CropMaster
from noyaku.links import OUTSIDE
from noyaku.rdf import Triple, Uris
from noyaku.source_files import REGISTER_NUMBER_COLUMN

METADATA_FILE = "csv-metadata.json"
SEPARATOR = "|"
CVO = "農作物語彙体系(CVO)"
LICENSE = "https://creativecommons.org/licenses/by/4.0/"
PRODUCT_NAME_COLUMN = "農薬の名称"

Properties = dict[URIRef, list[Any]]
Derive = Callable[[URIRef, Properties], str]


@dataclass(frozen=True)
class Column:
    name: str
    title: str
    note: str
    predicate: URIRef | None = None
    datatype: str = "string"
    ref: str | None = None  # 値が指すものの種類。URI から番号やコードを取り出す
    many: bool = False
    derive: Derive | None = None  # 行から作る値
    required: bool = False


@dataclass(frozen=True)
class Table:
    name: str
    title: str
    note: str
    columns: tuple[Column, ...]
    key: tuple[str, ...]
    about: str | None = None  # 行が表すものの URI の型。{列名} が入る
    kind: URIRef | None = None  # 行が表すもののクラス


@dataclass(frozen=True)
class TableFile:
    name: str
    title: str
    rows: int
    size: int
    sha256: str


# 表の列が指す先。(表の名前, 列の名前)
_REFERENCES = {
    "crop": ("crop_names.csv", "crop_code"),
    "pest": ("pests.csv", "pest_code"),
    "product": ("pesticides.csv", "registration_number"),
}
# 見つかり方の区分。(コード, 表示名, 対象か)
FOUND_BY = {
    reach.REACH_OWN: ("own_name", "作物の名前の行がある", True),
    reach.REACH_BASIC_GROUP: ("group", "作物群の名前の行だけ", True),
    reach.REACH_EXCLUSION_GROUP_ONLY: (
        "group_with_exclusion",
        "一部の作物を除いた作物群の行だけ",
        True,
    ),
    reach.REACH_CONDITION_GROUP_ONLY: ("group_with_condition", "条件の付いた作物群の行だけ", True),
    reach.REACH_OLD_GROUP_ONLY: ("old_group", "廃止された作物群などの行だけ", True),
    reach.REACH_UNINTERPRETED_ONLY: ("undecided", "判断できない作物名の行だけ", False),
    reach.REACH_EXCLUDED_ONLY: ("excluded", "この作物を除いた作物群の行だけ", False),
    reach.REACH_NOT_EXTENDED_ONLY: ("other_name", "品種名・別名の行だけ", False),
}


def code_of(uri: str, ref: str) -> str:
    """URI から、表に書く番号やコードを取り出す。"""
    if ref in ("kind", "basis", "qa"):
        return uri.rsplit("#", 1)[1].removeprefix(ref + "-")
    return uri.split("#", 1)[0].rsplit("/", 1)[1]


def _text(value: Any, ref: str | None) -> str:
    if isinstance(value, URIRef):
        return code_of(str(value), ref) if ref else str(value)
    if isinstance(value, Literal) and isinstance(value.value, bool):
        return "true" if value.value else "false"
    return str(value)


def _index(triples: Iterable[Triple]) -> dict[URIRef, Properties]:
    found: dict[URIRef, Properties] = defaultdict(lambda: defaultdict(list))
    for subject, predicate, value in triples:
        found[subject][predicate].append(value)
    return found


def rows_of(table: Table, triples: Iterable[Triple]) -> Iterator[list[str]]:
    """1つのクラスの表の行を、URI の順に返す。"""
    subjects = _index(triples)
    for subject in sorted(s for s, p in subjects.items() if table.kind in p.get(RDF.type, [])):
        properties = subjects[subject]
        row = []
        for column in table.columns:
            if column.derive is not None:
                row.append(column.derive(subject, properties))
                continue
            values = sorted({_text(v, column.ref) for v in properties.get(column.predicate, [])})
            if len(values) > 1 and not column.many:
                raise ValueError(f"{table.name} の {column.name} に値が複数ある: {subject}")
            row.append(SEPARATOR.join(values))
        yield row


def _tail(subject: URIRef, _: Properties) -> str:
    return str(subject).split("#", 1)[0].rsplit("/", 1)[1]


def _fragment(subject: URIRef, _: Properties) -> str:
    return str(subject).rsplit("#", 1)[1]


def _label_of(labels: dict[str, str], predicate: URIRef) -> Derive:
    def derive(_: URIRef, properties: Properties) -> str:
        return SEPARATOR.join(sorted(labels.get(str(v), "") for v in properties.get(predicate, [])))

    return derive


def _verdict(covers: URIRef, basis: URIRef, undecided: URIRef) -> Derive:
    def derive(_: URIRef, properties: Properties) -> str:
        if undecided in properties.get(basis, []):
            return "判断できない"
        return "対象" if properties[covers][0].value else "対象外"

    return derive


def table_definitions(uris: Uris, labels: dict[str, str]) -> list[Table]:
    """クラスごとの表の定義。labels は、URI から日本語の名前を引く表。"""
    vocab = uris.vocab
    written = "元データに書かれたとおりの文。"
    crop_names = Table(
        "crop_names.csv",
        "適用表の作物名",
        "適用表に書かれる作物名。作物の名前、作物群の名前、条件の付いた名前、"
        "一部の作物を除いた名前を含む。",
        (
            Column(
                "crop_code", "作物コード", "元データの作物コード。", derive=_tail, required=True
            ),
            Column("name", "作物名", "表記をそろえた作物名。", SKOS.prefLabel, required=True),
            Column("other_names", "別の表記", "元データの表記と別名。", SKOS.altLabel, many=True),
            Column("kind", "作物名の種類", "種類のコード。", vocab.kind, ref="kind", required=True),
            Column(
                "kind_label",
                "作物名の種類(名前)",
                "種類の日本語の名前。",
                derive=_label_of(labels, vocab.kind),
            ),
            Column(
                "broader_crop_code",
                "上位の作物群",
                "すぐ上の作物群の作物コード。",
                SKOS.broader,
                ref="crop",
            ),
            Column(
                "base_crop_code",
                "もとの作物名",
                "条件が付かず、作物も除かない作物名の作物コード。",
                vocab.baseItem,
                ref="crop",
            ),
            Column("conditions", "条件", "作物名に付いた条件の語。", vocab.condition, many=True),
            Column(
                "excluded_crop_codes",
                "除かれる作物名",
                "「〜を除く」で除かれる作物名の作物コード。",
                vocab.excludes,
                ref="crop",
                many=True,
            ),
            Column(
                "unresolved_exclusions",
                "対応づけられない「〜を除く」の語",
                "「〜を除く」の語のうち、作物名の一覧に見つからないもの。",
                vocab.unresolvedExclusion,
                many=True,
            ),
        ),
        ("crop_code",),
        "crop/{crop_code}",
        vocab.CropItem,
    )
    pests = Table(
        "pests.csv",
        "病害虫・雑草",
        "適用表に書かれる病害虫または雑草の名前。",
        (
            Column(
                "pest_code", "病害虫・雑草の番号", "元データの番号。", derive=_tail, required=True
            ),
            Column("name", "名前", "病害虫・雑草の名前。", SKOS.prefLabel, required=True),
        ),
        ("pest_code",),
        "pest/{pest_code}",
        vocab.Pest,
    )
    pesticides = Table(
        "pesticides.csv",
        "農薬",
        "登録番号を持つ農薬。",
        (
            Column(
                "registration_number",
                "登録番号",
                "農薬の登録番号。",
                vocab.registrationNumber,
                "integer",
                required=True,
            ),
            Column("name", "農薬の名称", "農薬の名称。", SKOS.prefLabel, required=True),
            Column("type", "農薬の種類", "有効成分と剤型を表す種類名。", vocab.productType),
            Column("use", "用途", "殺虫剤、殺菌剤、除草剤など。", vocab.use),
            Column(
                "registered_on", "登録年月日", "農薬が登録された日。", vocab.registeredOn, "date"
            ),
        ),
        ("registration_number",),
        "product/{registration_number}",
        vocab.Product,
    )
    judgments = Table(
        "judgments.csv",
        "作物名と作物の組の判定",
        "適用表の作物名が書かれているとき、ある作物がその対象に含まれるかの判定と、その根拠。",
        (
            Column(
                "target_crop_code",
                "判定する作物",
                "対象に含まれるかを判定する作物の作物コード。",
                vocab.targetCrop,
                ref="crop",
                required=True,
            ),
            Column(
                "target_crop_name",
                "判定する作物(名前)",
                "判定する作物の名前。",
                derive=_label_of(labels, vocab.targetCrop),
            ),
            Column(
                "registered_crop_code",
                "適用表の作物名",
                "適用表の作物名の作物コード。",
                vocab.registeredAs,
                ref="crop",
                required=True,
            ),
            Column(
                "registered_crop_name",
                "適用表の作物名(名前)",
                "適用表の作物名。",
                derive=_label_of(labels, vocab.registeredAs),
            ),
            Column(
                "verdict",
                "判定",
                "対象、対象外、判断できない、のどれか。",
                derive=_verdict(vocab.covers, vocab.basis, uris.basis(rules.BASIS_UNINTERPRETED)),
            ),
            Column(
                "covers",
                "対象に含む",
                "判定する作物が対象に含まれるとき true。判断できないときは false。",
                vocab.covers,
                "boolean",
                required=True,
            ),
            Column("basis", "根拠", "根拠のコード。", vocab.basis, ref="basis", required=True),
            Column(
                "basis_label",
                "根拠(名前)",
                "根拠の日本語の名前。",
                derive=_label_of(labels, vocab.basis),
            ),
            Column(
                "level",
                "作物名の広さ",
                "0 は判定する作物そのもの。数が大きいほど広い作物群。",
                vocab.level,
                "integer",
                required=True,
            ),
            Column(
                "needs_label_check",
                "ラベルで確認",
                "農薬のラベルで確認する必要があるとき true。",
                vocab.needsReview,
                "boolean",
                required=True,
            ),
            Column(
                "qa_items",
                "根拠の Q&A",
                "根拠になる、通知の Q&A の項目。",
                vocab.basedOn,
                ref="qa",
                many=True,
            ),
        ),
        ("target_crop_code", "registered_crop_code"),
        "crop/{target_crop_code}#reach-{registered_crop_code}",
        vocab.Reach,
    )
    text_columns = (
        ("method", "使用方法", vocab.method),
        ("zone", "適用地帯", vocab.zone),
        ("place", "適用場所", vocab.place),
        ("soil", "適用土壌", vocab.soil),
        ("mixed_with", "適用農薬名称", vocab.mixedWith),
        ("purpose", "使用目的", vocab.purpose),
    )
    applications = Table(
        "applications.csv",
        "適用表の行",
        "農薬の適用表の1行。",
        (
            Column(
                "registration_number",
                "登録番号",
                "この行が属する農薬の登録番号。",
                vocab.product,
                "integer",
                ref="product",
                required=True,
            ),
            Column(
                "application_id",
                "行の識別子",
                "行の内容から作った識別子。同じ農薬の中で行を区別する。",
                derive=_fragment,
                required=True,
            ),
            Column(
                "crop_code",
                "適用表の作物名",
                "行の作物名に対応する作物コード。作物名の一覧にある名前に付く。",
                vocab.crop,
                ref="crop",
            ),
            Column("registered_crop_name", "作物名(原文)", written, vocab.registeredCropName),
            Column(
                "pest_code",
                "病害虫・雑草",
                "行の病害虫・雑草名に対応する番号。番号が1つに決まる名前に付く。",
                vocab.pest,
                ref="pest",
            ),
            Column("registered_pest_name", "病害虫・雑草(原文)", written, vocab.registeredPestName),
            *(Column(name, title, written, predicate) for name, title, predicate in text_columns),
            Column("usage_time", "使用時期", written, vocab.usageTime),
            Column(
                "pre_harvest_days",
                "収穫前日数",
                "使用時期が「収穫N日前まで」または「収穫前日まで」だけのときの日数。収穫前日は 1。",
                vocab.preHarvestDays,
                "integer",
            ),
            Column("dilution", "希釈倍数・使用量", written, vocab.dilution),
            Column(
                "dilution_min", "希釈倍数・使用量(最小)", "数値。", vocab.dilutionMin, "decimal"
            ),
            Column(
                "dilution_max", "希釈倍数・使用量(最大)", "数値。", vocab.dilutionMax, "decimal"
            ),
            Column(
                "dilution_unit_code",
                "希釈倍数・使用量の単位コード",
                "元データの単位コード。",
                vocab.dilutionUnitCode,
            ),
            Column("spray_volume", "散布液量", written, vocab.sprayVolume),
            Column("spray_volume_min", "散布液量(最小)", "数値。", vocab.sprayVolumeMin, "decimal"),
            Column("spray_volume_max", "散布液量(最大)", "数値。", vocab.sprayVolumeMax, "decimal"),
            Column(
                "spray_volume_unit_code",
                "散布液量の単位コード",
                "元データの単位コード。",
                vocab.sprayVolumeUnitCode,
            ),
            Column("fumigation_time", "くん蒸時間", written, vocab.fumigationTime),
            Column("fumigation_temperature", "くん蒸温度", written, vocab.fumigationTemperature),
            Column("use_count", "本剤の使用回数", written, vocab.useCount),
            *(
                Column(
                    f"total_use_count_{n}",
                    f"総使用回数({n}番目の有効成分)",
                    f"{n}番目の有効成分を含む農薬の総使用回数。" + written,
                    vocab[f"totalUseCount{n}"],
                )
                for n in range(1, 6)
            ),
        ),
        ("registration_number", "application_id"),
        "product/{registration_number}#{application_id}",
        vocab.Application,
    )
    return [crop_names, pests, pesticides, judgments, applications]


LINKS_TABLE = Table(
    "links.csv",
    "ほかのデータへのリンク",
    "作物名から、ほかの語彙やデータへのリンク。",
    (
        Column("crop_code", "作物コード", "リンクのもとの作物名。", ref="crop", required=True),
        Column("relation", "関係", "skos:closeMatch か rdfs:seeAlso。", required=True),
        Column("target", "リンク先", "リンク先の URI。", datatype="anyURI", required=True),
        Column("target_dataset", "リンク先のデータ", "リンク先のデータの名前。", required=True),
    ),
    ("crop_code", "relation", "target"),
)
PAIRS_TABLE = Table(
    "crop_pesticides.csv",
    "作物と農薬の組",
    "適用表に、その作物に関係する行が1つ以上ある、作物と農薬の組。"
    "作物の名前の行で見つかるか、作物群の名前の行だけで見つかるかを示す。"
    "適用表の行と判定から数えた、この表だけにある内容。",
    (
        Column("crop_code", "作物", "作物の作物コード。", ref="crop", required=True),
        Column("crop_name", "作物(名前)", "作物の名前。"),
        Column(
            "registration_number",
            "登録番号",
            "農薬の登録番号。",
            datatype="integer",
            ref="product",
            required=True,
        ),
        Column("pesticide_name", "農薬の名称", "農薬の名称。"),
        Column(
            "covered",
            "対象になる行がある",
            "この作物が対象になる行が1つ以上あるとき true。",
            datatype="boolean",
            required=True,
        ),
        Column(
            "found_by",
            "見つかり方",
            "どの作物名の行で見つかるかのコード。own_name は作物の名前の行がある組。",
            required=True,
        ),
        Column("found_by_label", "見つかり方(名前)", "見つかり方の日本語の名前。"),
        Column(
            "rows",
            "関係する行の数",
            "適用表の行のうち、この作物についての判定がある作物名の行の数。",
            datatype="integer",
            required=True,
        ),
        Column(
            "rows_followed",
            "従う行の数(適用表全体で比べた場合)",
            "対象の行が複数の広さにあるとき、適用表全体で広さを比べて、従うことになる行の数。",
            datatype="integer",
            required=True,
        ),
        Column(
            "rows_followed_per_pest",
            "従う行の数(病害虫・雑草ごとに比べた場合)",
            "同じ病害虫・雑草の行どうしで広さを比べて、従うことになる行の数。",
            datatype="integer",
            required=True,
        ),
    ),
    ("crop_code", "registration_number"),
)


def link_rows(triples: Iterable[Triple]) -> Iterator[list[str]]:
    relations = {SKOS.closeMatch: "skos:closeMatch", RDFS.seeAlso: "rdfs:seeAlso"}
    rows = []
    for subject, predicate, value in triples:
        if predicate in relations:
            name = next((n for prefix, n in OUTSIDE if str(value).startswith(prefix)), CVO)
            rows.append([code_of(str(subject), "crop"), relations[predicate], str(value), name])
    yield from sorted(rows)


def pair_rows(master: CropMaster, rows: list[dict[str, str]]) -> Iterator[list[str]]:
    names = {row[REGISTER_NUMBER_COLUMN]: row[PRODUCT_NAME_COLUMN] for row in rows}
    targets = [crop for crop in master.crops if master.kind(crop.code) == KIND_BASE_CROP]
    for pair in reach.read_pairs(master, rows, sorted(targets, key=lambda crop: crop.code)):
        code, label, covered = FOUND_BY[pair.reach]
        yield [
            pair.target.code,
            pair.target.name,
            pair.product,
            names[pair.product],
            "true" if covered else "false",
            code,
            label,
            str(pair.rows),
            str(pair.followed),
            str(pair.followed_per_pest),
        ]


def _write(table: Table, rows: Iterable[list[str]], out: Path) -> TableFile:
    path = out / table.name
    count = 0
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow([column.name for column in table.columns])
        for row in rows:
            writer.writerow(row)
            count += 1
    content = path.read_bytes()
    return TableFile(
        table.name, table.title, count, len(content), hashlib.sha256(content).hexdigest()
    )


def _column_metadata(uris: Uris, table: Table, column: Column) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "name": column.name,
        "titles": column.name,
        "rdfs:label": {"@value": column.title, "@language": "ja"},
        "dc:description": {"@value": column.note, "@language": "ja"},
        "datatype": column.datatype,
    }
    if column.required:
        entry["required"] = True
    if column.many:
        entry["separator"] = SEPARATOR
    if column.predicate is None:
        entry["suppressOutput"] = True
    else:
        entry["propertyUrl"] = str(column.predicate)
        if column.ref in _REFERENCES:
            entry["valueUrl"] = f"{uris.base}{column.ref}/{{{column.name}}}"
        elif column.ref is not None:
            entry["valueUrl"] = f"{uris.vocab}{column.ref}-{{{column.name}}}"
        if column.datatype == "string" and column.ref is None:
            entry["lang"] = "ja"
    return entry


def metadata(uris: Uris, tables: list[Table], snapshot: str) -> dict[str, Any]:
    """CSVW のメタデータ。列の意味、型、鍵、RDF との対応を書く。"""
    described = []
    for table in tables:
        columns = [_column_metadata(uris, table, column) for column in table.columns]
        if table.kind is not None:
            columns.append(
                {
                    "name": "type",
                    "virtual": True,
                    "propertyUrl": str(RDF.type),
                    "valueUrl": str(table.kind),
                }
            )
        foreign = [
            {
                "columnReference": column.name,
                "reference": {
                    "resource": _REFERENCES[column.ref][0],
                    "columnReference": _REFERENCES[column.ref][1],
                },
            }
            for column in table.columns
            if column.ref in _REFERENCES
            and column.required
            and not column.many
            and (table.name, column.name) != _REFERENCES[column.ref]
        ]
        schema: dict[str, Any] = {"columns": columns, "primaryKey": list(table.key)}
        if table.about is not None:
            schema["aboutUrl"] = uris.base + table.about
        if foreign:
            schema["foreignKeys"] = foreign
        described.append(
            {
                "url": table.name,
                "dc:title": {"@value": table.title, "@language": "ja"},
                "dc:description": {"@value": table.note, "@language": "ja"},
                "tableSchema": schema,
            }
        )
    return {
        "@context": ["http://www.w3.org/ns/csvw", {"@language": "ja"}],
        "dc:title": f"農薬適用作物LOD の表({snapshot} 時点)",
        "dc:license": {"@id": LICENSE},
        "dc:source": {"@id": f"{uris.base}dataset/{snapshot}"},
        "dialect": {"encoding": "utf-8", "lineTerminators": ["\n"], "header": True},
        "tables": described,
    }


def write_tables(
    uris: Uris,
    snapshot: str,
    triples: Iterable[Triple],
    master: CropMaster,
    rows: list[dict[str, str]],
    out: Path,
) -> list[TableFile]:
    """表と CSVW のメタデータを書き出す。書いたファイルの一覧を返す。"""
    out.mkdir(parents=True, exist_ok=True)
    held = list(triples)
    labels = {
        str(subject): str(value)
        for subject, predicate, value in held
        if predicate in (SKOS.prefLabel, DCTERMS.title) and getattr(value, "language", "") == "ja"
    }
    definitions = table_definitions(uris, labels)
    wanted = {table.kind for table in definitions}
    kind_of = {s: v for s, p, v in held if p == RDF.type and v in wanted}
    by_class: dict[URIRef, list[Triple]] = defaultdict(list)
    for triple in held:
        if triple[0] in kind_of:
            by_class[kind_of[triple[0]]].append(triple)
    links = [triple for triple in held if triple[1] in (SKOS.closeMatch, RDFS.seeAlso)]
    written = [_write(table, rows_of(table, by_class[table.kind]), out) for table in definitions]
    written.append(_write(LINKS_TABLE, link_rows(links), out))
    written.append(_write(PAIRS_TABLE, pair_rows(master, rows), out))
    described = metadata(uris, [*definitions, LINKS_TABLE, PAIRS_TABLE], snapshot)
    (out / METADATA_FILE).write_text(
        json.dumps(described, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )
    return written


@dataclass(frozen=True)
class TableSummary:
    name: str
    title: str
    note: str
    rows: int


def summarize_tables(out: Path) -> list[TableSummary]:
    """書き出した表の、名前、題、説明、行の数。"""
    described = json.loads((out / METADATA_FILE).read_text(encoding="utf-8"))
    found = []
    for table in described["tables"]:
        with (out / table["url"]).open(encoding="utf-8", newline="") as handle:
            rows = sum(1 for _ in csv.reader(handle)) - 1
        found.append(
            TableSummary(
                table["url"], table["dc:title"]["@value"], table["dc:description"]["@value"], rows
            )
        )
    return found


Target = tuple[str, str]


def check_tables(out: Path) -> list[str]:
    """表が、メタデータに書いた見出し、鍵、ほかの表への参照に合うかを調べる。合わない点を返す。"""
    described = json.loads((out / METADATA_FILE).read_text(encoding="utf-8"))
    values: dict[tuple[str, str], set[str]] = {}
    problems: list[str] = []
    loaded: dict[str, list[dict[str, str]]] = {}
    for table in described["tables"]:
        schema = table["tableSchema"]
        names = [c["name"] for c in schema["columns"] if not c.get("virtual")]
        with (out / table["url"]).open(encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames != names:
                problems.append(f"{table['url']}: 見出しがメタデータと違う")
            loaded[table["url"]] = list(reader)
        seen: set[tuple[str, ...]] = set()
        required = [c["name"] for c in schema["columns"] if c.get("required")]
        for row in loaded[table["url"]]:
            key = tuple(row[name] for name in schema["primaryKey"])
            if key in seen:
                problems.append(f"{table['url']}: 鍵が重なる {key}")
            seen.add(key)
            problems.extend(
                f"{table['url']}: {name} が空 {key}" for name in required if row[name] == ""
            )
        separators = {c["name"]: c.get("separator") for c in schema["columns"] if "name" in c}
        for name in names:
            values[(table["url"], name)] = {
                value
                for row in loaded[table["url"]]
                for value in (
                    row[name].split(separators[name]) if separators[name] else [row[name]]
                )
            }
    for table in described["tables"]:
        for column, target in _references(table, described["tables"]):
            missing = values[(table["url"], column)] - values[target] - {""}
            if missing:
                problems.append(f"{table['url']}: {column} の参照先がない {sorted(missing)[:3]}")
    return problems


def _references(table: dict[str, Any], tables: list[dict[str, Any]]) -> list[tuple[str, Target]]:
    """ほかの行を指す列と、その先(表と列)。外部キーの列と、valueUrl がほかの表の行の URI になる列。

    外部キーとして宣言するのは必ず値が入る列だけなので、空欄のある列は valueUrl から先を知る。
    """
    found = {
        (foreign["columnReference"], _target(foreign["reference"]))
        for foreign in table["tableSchema"].get("foreignKeys", [])
    }
    for other in tables:
        schema = other["tableSchema"]
        if "aboutUrl" not in schema or len(schema["primaryKey"]) != 1:
            continue
        (key,) = schema["primaryKey"]
        for column in table["tableSchema"]["columns"]:
            name = column["name"]
            if column.get("valueUrl") == schema["aboutUrl"].replace(
                "{" + key + "}", "{" + name + "}"
            ):
                if (table["url"], name) != (other["url"], key):
                    found.add((name, (other["url"], key)))
    return sorted(found)


def _target(reference: dict[str, str]) -> Target:
    return (reference["resource"], reference["columnReference"])
