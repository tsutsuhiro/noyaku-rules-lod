"""最初のページ。何のデータか、1つの作物の例、入口、収録数だけを短く示す。

細部は「データの説明」のページに置く。数は、書き出すデータから数える。
"""

from collections import Counter, defaultdict
from html import escape
from typing import Any

from rdflib import RDF
from rdflib.namespace import SKOS

from noyaku.layout import shell
from noyaku.rdf import BASIS_LABELS, BASIS_SLUGS, SOURCE_SYSTEM, Uris

REPOSITORY = "https://github.com/tsutsuhiro/noyaku-rules-lod"
LICENSE_URL = "https://creativecommons.org/licenses/by/4.0/"
TERMS_URL = "https://www.digital.go.jp/resources/open_data/public_data_license_v1.0"
CVO_PAGE = "https://cavoc.org/cvo.html"
ABOUT_FILE = "about.html"
EXAMPLE_CROP = "ブロッコリー"
EXAMPLE_LOOKUP = ("20624", "畑わさび")
EXAMPLE_ROWS = 6


def count_facts(uris: Uris, triples: Any) -> dict[str, Any]:
    vocab = uris.vocab
    types: Counter[str] = Counter()
    basis: Counter[str] = Counter()
    predicates: Counter[str] = Counter()
    reach: dict[str, dict[str, Any]] = defaultdict(dict)
    reach_properties = {
        vocab.targetCrop: "target",
        vocab.registeredAs: "registered",
        vocab.covers: "covers",
        vocab.basis: "basis",
        vocab.level: "level",
    }
    for subject, predicate, value in triples:
        if predicate == RDF.type:
            types[str(value)] += 1
        elif predicate in reach_properties:
            literal = predicate in (vocab.covers, vocab.level)
            reach[str(subject)][reach_properties[predicate]] = (
                value.value if literal else str(value)
            )
            if predicate == vocab.basis:
                basis[str(value)] += 1
        elif predicate in (vocab.preHarvestDays, vocab.crop, vocab.usageTime, SKOS.closeMatch):
            predicates[str(predicate)] += 1
    applications = types[str(vocab.Application)]
    by_target: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in reach.values():
        if "target" in record:
            by_target[record["target"]].append(record)
    return {
        "crop_items": types[str(vocab.CropItem)],
        "pests": types[str(vocab.Pest)],
        "products": types[str(vocab.Product)],
        "applications": applications,
        "reaches": types[str(vocab.Reach)],
        "with_days": predicates[str(vocab.preHarvestDays)],
        "with_usage_time": predicates[str(vocab.usageTime)],
        "without_crop_item": applications - predicates[str(vocab.crop)],
        "links": predicates[str(SKOS.closeMatch)],
        "basis": {label: basis[str(uris.basis(label))] for label in BASIS_SLUGS},
        "judgments": by_target,
    }


def table(head: tuple[str, ...], rows: list[tuple[str, ...]]) -> str:
    cells = "".join(f"<th>{title}</th>" for title in head)
    body = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows)
    return f'<div class="scroll"><table><tr>{cells}</tr>{body}</table></div>'


def crop_uris(uris: Uris, labels: dict[str, str]) -> dict[str, str]:
    return {label: uri for uri, label in labels.items() if uri.startswith(uris.base + "crop/")}


def example_judgments(
    uris: Uris, facts: dict[str, Any], labels: dict[str, str]
) -> tuple[str, list[dict[str, Any]]]:
    """例にする作物の URI と、その作物の判定(使えるもの、段数の小さいものが先)。"""
    crop = crop_uris(uris, labels).get(EXAMPLE_CROP, "")
    records = list(facts["judgments"].get(crop, []))
    records.sort(key=lambda r: (not r["covers"], r["level"], len(labels.get(r["registered"], ""))))
    return crop, records


def _example(uris: Uris, facts: dict[str, Any], labels: dict[str, str]) -> str:
    """1つの作物について、関係する作物名の登録を使えるかを、実際の判定で見せる。"""
    crop, records = example_judgments(uris, facts, labels)
    if not records:
        return ""
    label_of = {str(uris.basis(label)): label for label in BASIS_SLUGS}
    covering = [r for r in records if r["covers"]]
    shown: list[dict[str, Any]] = []
    seen: set[str] = set()
    for record in records:
        if record["basis"] not in seen and len(shown) < EXAMPLE_ROWS:
            seen.add(record["basis"])
            shown.append(record)
    rows = [
        (
            escape(labels.get(record["registered"], "")),
            escape(BASIS_LABELS[label_of[record["basis"]]]),
            "使える" if record["covers"] else "使えない",
        )
        for record in shown
        if label_of[record["basis"]] in BASIS_LABELS
    ]
    path = crop[len(uris.base) :]
    others = len(records) - len(covering)
    return (
        f"<h2>例: {EXAMPLE_CROP}に使える登録</h2>"
        f"<p>適用表の作物名には、「{EXAMPLE_CROP}」のような個別の作物の名前のほかに、"
        "作物群の名前があります。作物群に登録された農薬は、その作物群に含まれる作物にも使えます。"
        "「〜を除く」と書かれた作物は、その登録から除かれます。"
        f"{EXAMPLE_CROP}に関係する作物名から、根拠の種類ごとに1件ずつ抜き出すと、次のようになります。</p>"
        + table(("適用表の作物名", "根拠", f"{EXAMPLE_CROP}に使えるか"), rows)
        + f"<p>{EXAMPLE_CROP}に登録を使える作物名は {len(covering):,} 件、"
        f"関係はあっても使えない、または読み方を決められない作物名は {others:,} 件です。"
        "作物の名前だけで登録を探すと、作物群への登録を見落とします。</p>"
        f'<p><a href="{path}.html">{EXAMPLE_CROP}の判定をすべて見る</a>'
        f'(同じ内容の RDF: <a href="{path}.ttl">Turtle</a>、<a href="{path}.jsonld">JSON-LD</a>)</p>'
    )


def _lookup_example(uris: Uris, labels: dict[str, str]) -> str:
    number, name = EXAMPLE_LOOKUP
    product = labels.get(uris.base + f"product/{number}")
    if not product or name not in crop_uris(uris, labels):
        return ""
    return (
        f'<p>例: <a href="check.html?product={number}&amp;crop={escape(name)}">'
        f"{escape(product)}と{name}</a></p>"
    )


def front_page(
    uris: Uris,
    title: str,
    notice: str,
    snapshot: str,
    facts: dict[str, Any],
    dumps: dict[str, int],
    labels: dict[str, str],
) -> str:
    n = {key: f"{value:,}" for key, value in facts.items() if isinstance(value, int)}
    total = sum(c for name, c in dumps.items() if name not in ("dataset.ttl", "shapes.ttl"))
    tiles = "".join(
        f'<div class="tile"><b>{value}</b><span>{label}</span></div>'
        for value, label in (
            (n["products"], "農薬の製品"),
            (n["applications"], "適用表の行"),
            (n["crop_items"], "作物名(作物群を含む)"),
            (n["reaches"], "作物名と作物の組の判定"),
            (n["links"], "農作物語彙体系へのリンク"),
            (f"{total:,}", "トリプル"),
        )
    )
    cards = (
        '<div class="cards">'
        '<div class="card"><h3><a href="crop/index.html">作物から調べる</a></h3>'
        "<p>作物を選ぶと、関係する作物名と、その作物名の登録を使えるかを一覧できます。</p></div>"
        '<div class="card"><h3><a href="check.html">製品と作物から調べる</a></h3>'
        "<p>製品と作物を選ぶと、その製品の適用表から作物に関係する行を取り出し、"
        "行ごとに使えるかを示します。</p>" + _lookup_example(uris, labels) + "</div>"
        f'<div class="card"><h3><a href="{ABOUT_FILE}#files">データを使う</a></h3>'
        "<p>全件を Turtle と N-Triples でダウンロードできます。"
        "作物名・製品・病害虫の URI は、HTML、Turtle、JSON-LD で開けます。</p></div>"
        "</div>"
    )
    body = (
        f"<h1>{title}</h1>"
        f'<p class="lead">農薬登録情報提供システム(農林水産省)に載っている農薬 {n["products"]} 製品の適用表を、'
        "Linked Open Data にしました。適用表の作物名ごとに、その登録をどの作物に使えるかを、"
        "農林水産省の通知と Q&amp;A に沿って判定し、根拠とともに収めています。</p>"
        f'<p class="count">{snapshot} 時点のデータ</p>'
        f'<p class="notice">{notice}</p>'
        '<form class="lookup" action="crop/index.html" method="get">'
        '<label>作物名から探す<input name="q" type="search" placeholder="例: ブロッコリー" '
        'autocomplete="off"></label><button>探す</button></form>'
        + _example(uris, facts, labels)
        + "<h2>使い方</h2>"
        + cards
        + "<h2>収録しているデータ</h2>"
        f'<div class="tiles">{tiles}</div>'
        f'<p>データの構成、URI の形、判定の根拠、扱いの範囲は「<a href="{ABOUT_FILE}">データの説明</a>」に、'
        '検査の方法と結果は「<a href="verify.html">確かめたこと</a>」にまとめています。</p>'
        "<h2>出典と利用条件</h2>"
        f'<p>出典:「農薬登録情報提供システム」(農林水産省)(<a href="{SOURCE_SYSTEM}">{SOURCE_SYSTEM}</a>)'
        f'({snapshot} に利用)、<a href="{TERMS_URL}">公共データ利用規約(第1.0版)</a>。'
        "同システムの情報を tsutsuhiro が編集・加工して作成しました。"
        "農林水産省が作成・保証したものではありません。"
        f'このデータの利用条件は <a href="{LICENSE_URL}">CC BY 4.0</a> です。</p>'
    )
    return shell(title, body, snapshot, current="index.html")
