"""最初のページ。何のデータか、1つの作物の例、入口、収録数だけを短く示す。

細部は「データの説明」のページに置く。数は、書き出すデータから数える。
"""

from collections import Counter, defaultdict
from html import escape
from typing import Any

from rdflib import RDF
from rdflib.namespace import SKOS

from noyaku.layout import shell
from noyaku.rdf import BASIS_SLUGS, SOURCE_SYSTEM, Uris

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
    """1つの作物について、登録を使える作物名を、実際の判定から抜き出して見せる。"""
    crop, records = example_judgments(uris, facts, labels)
    covering = [r for r in records if r["covers"]]
    if not covering:
        return ""
    shown: list[dict[str, Any]] = []
    seen: set[str] = set()
    for record in covering:
        if record["basis"] not in seen and len(shown) < EXAMPLE_ROWS:
            seen.add(record["basis"])
            shown.append(record)
    rows = [(escape(labels.get(record["registered"], "")),) for record in shown]
    path = crop[len(uris.base) :]
    others = len(records) - len(covering)
    return (
        f"<h2>例: {EXAMPLE_CROP}に使える登録</h2>"
        f"<p>{EXAMPLE_CROP}に登録を使える作物名は、{len(covering):,} 件あります。次の表はその一部です。"
        f"「{EXAMPLE_CROP}」と書かれていない作物名の登録も、{EXAMPLE_CROP}に使えます。</p>"
        + table(("適用表の作物名",), rows)
        + f"<p>このほか、{EXAMPLE_CROP}を含む作物群の名前でも、{EXAMPLE_CROP}が除かれているなどの理由で"
        f"使えない作物名や、読み方を決められない作物名が {others:,} 件あります。</p>"
        f'<p><a href="{path}.html">{EXAMPLE_CROP}の判定をすべて見る</a>'
        f'(同じ内容の RDF: <a href="{path}.ttl">Turtle</a>、<a href="{path}.jsonld">JSON-LD</a>)</p>'
    )


def _problem(n: dict[str, str]) -> str:
    """このデータがないと何に困るかと、このデータがそれをどう解決するか。"""
    return (
        "<h2>解決したい課題</h2>"
        "<p>農薬を使う前には、その農薬がその作物に登録されているかを確かめます。"
        "ところが、適用表に書かれているのは、作物の名前とは限りません。"
        "「野菜類」のような作物群の名前で登録された農薬は、ブロッコリーにもなすにも使えます。"
        "一方、「野菜類(なすを除く)」と書かれていれば、なすには使えません。</p>"
        "<p>このため、ある作物に使える農薬を漏れなく調べるには、その作物を含む作物群をすべて知り、"
        "「〜を除く」の中身を1つずつ読む必要があります。"
        "作物の名前で探すだけでは、作物群の名前で登録された農薬が見つかりません。"
        "プログラムで調べる場合も、適用表の作物名は文字で書かれているため、"
        "どの作物名がどの作物を含むかの読み方を、利用者がそれぞれ実装することになります。</p>"
        "<h2>このデータが解決すること</h2>"
        f"<p>このデータでは、作物名 {n['crop_items']} 件のそれぞれについて、その登録をどの作物に使えるかを、"
        "農林水産省の通知と Q&amp;A の読み方に沿って、あらかじめ判定してあります。"
        "作物を1つ指定すれば、登録を使える作物名が、作物群の名前や除外付きの名前も含めて得られます。"
        "判定ごとに、根拠の種類と根拠にした Q&amp;A の項目を付けているので、"
        "使える理由と使えない理由を確かめられます。</p>"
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
        + _problem(n)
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
