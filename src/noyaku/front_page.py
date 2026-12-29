"""最初のページ。何のデータか、1つの作物の例、入口、収録数だけを短く示す。

細部は「データの説明」のページに置く。数は、書き出すデータから数える。
"""

import json
from collections import Counter, defaultdict
from html import escape
from typing import Any

from rdflib import RDF
from rdflib.namespace import RDFS, SKOS

from noyaku.build_rdf import DESCRIPTION, KEYWORDS, MAINTAINER, MAINTAINER_NAME
from noyaku.layout import APP_TITLE, APP_URL, shell
from noyaku.links import OUTSIDE
from noyaku.rdf import BASIS_SLUGS, SOURCE_SYSTEM, Uris

LICENSE_URL = "https://creativecommons.org/licenses/by/4.0/"
TERMS_URL = "https://www.digital.go.jp/resources/open_data/public_data_license_v1.0"
CVO_PAGE = "https://cavoc.org/cvo.html"
ABOUT_FILE = "about.html"
EXAMPLE_CROP = "ブロッコリー"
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
        vocab.needsReview: "review",
    }
    outside: Counter[str] = Counter()
    for subject, predicate, value in triples:
        if predicate == RDF.type:
            types[str(value)] += 1
        elif predicate in reach_properties:
            literal = predicate in (vocab.covers, vocab.level, vocab.needsReview)
            reach[str(subject)][reach_properties[predicate]] = (
                value.value if literal else str(value)
            )
            if predicate == vocab.basis:
                basis[str(value)] += 1
        elif predicate in (vocab.preHarvestDays, vocab.crop, vocab.usageTime, SKOS.closeMatch):
            predicates[str(predicate)] += 1
        elif predicate == RDFS.seeAlso:
            for prefix, name in OUTSIDE:
                if str(value).startswith(prefix):
                    outside[name] += 1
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
        "outside": {name: outside[name] for _, name in OUTSIDE},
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
    """1つの作物について、その作物が対象になる作物名を、実際の判定から抜き出して見せる。"""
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
        f"<h2>例: {EXAMPLE_CROP}が対象になる作物名</h2>"
        f"<p>適用表に次のような作物名が書かれた農薬は、{EXAMPLE_CROP}も対象です。"
        f"こうした作物名は全部で {len(covering):,} 件あり、表はその一部です。</p>"
        + table(("適用表の作物名",), rows)
        + f"<p>このほか、{EXAMPLE_CROP}を含む作物群の名前でも、「{EXAMPLE_CROP}を除く」と書かれていて対象外になる作物名や、"
        f"判断できない作物名が、合わせて {others:,} 件あります。</p>"
        f'<p><a href="{path}.html">{EXAMPLE_CROP}の判定をすべて見る</a></p>'
    )


# 作物の名前の行が1つもない作物の例として、先に挙げる名前
_FAMILIAR_CROPS = ("ゆず", "レモン")
# ほかのデータ(農作物語彙体系)とつなぐときに、名前を比べた作物名の種類
_LINKED_KINDS = ("基本の個別作物", "基本の作物群")


def problem_in_numbers(pairs: dict[str, Any] | None) -> str:
    """課題の大きさを、数えた結果で示す文。数字がなければ何も出さない。"""
    if not pairs:
        return ""
    crop, total, own = pairs["crop"], pairs["crop_pesticides"], pairs["crop_pesticides_by_own_name"]
    share = round(100 * pairs["pairs_by_own_name"] / pairs["pairs"])
    text = (
        f"<p>{crop}の場合、対象になる農薬 {total:,} 件のうち {total - own:,} 件"
        f"({round(100 * (total - own) / total)}%)は、適用表に作物群の名前だけで書かれていて、"
        f"{crop}という言葉は入っていません。"
        f"すべての作物で見ると、対象になる作物と農薬の組 {pairs['pairs']:,} のうち、"
        f"作物の名前があるのは {share}% です。</p>"
    )
    if "crops_mostly_under_group_names" not in pairs:
        return text
    without = pairs["crops_without_own_name_row"]
    familiar = [name for name in _FAMILIAR_CROPS if name in without]
    like = f"{'や'.join(familiar)}のように、" if familiar else ""
    return text + (
        "<p>対象になる農薬の9割以上が作物群の名前だけで書かれている作物は、"
        f"{pairs['crops_with_pesticides']:,} 件のうち {pairs['crops_mostly_under_group_names']:,} 件です。"
        f"{like}作物の名前の行が1つもない作物も {len(without):,} 件あります。</p>"
    )


def _data_numbers(pairs: dict[str, Any]) -> str:
    """データの課題の動画に出す、主な数字の表。"""
    names, crops = pairs["crop_names"], pairs["crops"]
    rows = [
        (f"{names:,} 通り", "適用表に書かれている作物名"),
        (
            f"{names - crops:,} 件",
            "そのうち、作物群の名前や「〜を除く」の付いた名前など、読み方が要る作物名",
        ),
        (
            f"{names * crops:,} 通り",
            f"作物名 {names:,} 件と作物 {crops:,} 件の組み合わせ。対象かどうかを、この数だけ決めることになる",
        ),
        (
            f"{pairs['names_covering_median']:,} 件",
            f"1つの作物を対象に含む作物名(中央値)。多い作物では {pairs['names_covering_max']:,} 件",
        ),
        (
            f"{pairs['pairs_with_both_rows']:,} 組",
            "同じ農薬の適用表に、作物そのものの名前の行と作物群の名前の行の両方がある、作物と農薬の組。"
            "どちらの行に従うかを決めることになる",
        ),
    ]
    return table(("数字", "意味"), rows)


def data_problem(pairs: dict[str, Any] | None, links: int) -> str:
    """同じ課題を、データを使う側から見たときの困りごと。数字があれば、主な数字を表で示す。"""
    numbers = linked = ""
    if pairs and "names_by_kind" in pairs:
        numbers = _data_numbers(pairs)
        compared = sum(pairs["names_by_kind"].get(kind, 0) for kind in _LINKED_KINDS)
        linked = (
            "このデータを農作物語彙体系(CVO)とつないだときも、名前がそのまま一致して相手が1つに決まったのは、"
            f"作物の名前と作物群の名前 {compared:,} 件のうち {links:,} 件でした。"
        )
    return (
        "<h3>データの課題</h3>"
        '<figure class="video"><video controls preload="metadata" poster="data_problem.jpg" '
        'width="1920" height="1080" aria-label="データの課題を数字で示す動画(20秒、音声なし)">'
        '<source src="data_problem.mp4" type="video/mp4"></video></figure>'
        "<p>どの作物名がどの作物を対象に含むかは、農林水産省の通知と、その Q&amp;A に文章で書かれています。</p>"
        + numbers
        + "<p>作物名は、文字で書かれているだけです。"
        "作物の語彙や分類、統計など、ほかのデータとつなぐには、"
        "作物名を1件ずつ相手のデータの名前と見比べ、表記の違いや別名を確かめることになります。"
        "この作業は利用者ごとに必要で、適用表が更新されるたびにやり直しになります。"
        f"{linked}</p>"
    )


def solved_in_numbers(pairs: dict[str, Any] | None) -> str:
    """このデータで何が変わるかの箇条書き。数字があれば、主な数字を添える。"""
    names = found = ""
    if pairs and "names_covering" in pairs:
        names = f"({pairs['crop']}では {pairs['names_covering']:,} 件)"
        found = (
            "<li>見つかる作物と農薬の組は、作物の名前だけで調べた場合の "
            f"{pairs['pairs_by_own_name']:,} 組から {pairs['pairs']:,} 組"
            f"({pairs['pairs'] / pairs['pairs_by_own_name']:.1f} 倍)になります</li>"
        )
    return (
        "<ul><li>作物を1つ選ぶと、その作物が対象になる作物名が、作物群の名前も含めてすべて分かります"
        f"{names}</li>"
        + found
        + "<li>判定には根拠と URI を付けているので、なぜ対象なのか、なぜ対象外なのかを確認できます</li></ul>"
    )


def _problem(n: dict[str, str], pairs: dict[str, Any] | None, links: int) -> str:
    """このデータがないと何に困るかと、このデータがそれをどう解決するか。"""
    return (
        '<h2 id="problem">解決したい課題</h2>'
        "<p>農薬は、国に登録された内容に従って使う必要があります。"
        "農薬ごとの「適用表」と農薬のラベルに、どの作物に使えるのか書かれています。"
        "食用や飼料用の作物の場合、適用表の対象に含まれない作物への使用は、"
        "農薬取締法にもとづく基準で禁じられています"
        "(農薬取締法第25条、農薬を使用する者が遵守すべき基準を定める省令第2条)。</p>"
        "<p>適用表には、作物の名前のほかに、"
        "「野菜類」のように複数の作物をまとめた名前(作物群)も書かれています。"
        "例えば、「野菜類」という作物群の場合、ブロッコリーもなすも対象です。"
        "一方、「野菜類(なすを除く)」と書かれていれば、なすは対象外です。</p>"
        "<p>このため、ある作物に使える農薬を漏れなく調べるには、その作物を含む作物群をすべて調べ、"
        "「〜を除く」の中身を1つずつ読む必要があります。"
        "作物の名前で調べるだけでは、作物群の名前で書かれた農薬を見落とします。</p>"
        + problem_in_numbers(pairs)
        + data_problem(pairs, links)
        + "<h2>このデータが解決すること</h2>"
        f"<p>このデータでは、適用表の作物名 {n['crop_items']} 件のそれぞれについて、"
        "どの作物が対象になるかを、あらかじめ判定してあります。"
        "内容は、農林水産省の通知とその Q&amp;A に従っています。</p>"
        + solved_in_numbers(pairs)
        + f'<p>このデータを読んで動く例が、「<a href="{APP_URL}">{APP_TITLE}</a>」です。'
        "作物を選ぶと、対象になる農薬が一覧で出ます。</p>"
    )


def search_description(
    uris: Uris, title: str, snapshot: str, dumps: dict[str, int], tables: list[str]
) -> str:
    """検索エンジンがデータセットとして読める説明(schema.org の Dataset)。"""

    def download(folder: str, name: str, kind: str) -> dict[str, str]:
        return {
            "@type": "DataDownload",
            "name": name,
            "encodingFormat": kind,
            "contentUrl": f"{uris.base}data/{folder}/{snapshot}/{name}",
        }

    described = {
        "@context": "https://schema.org/",
        "@type": "Dataset",
        "@id": f"{uris.base}dataset/{snapshot}",
        "name": title,
        "description": DESCRIPTION,
        "url": uris.base,
        "version": snapshot,
        "datePublished": snapshot,
        "inLanguage": "ja",
        "keywords": list(KEYWORDS),
        "license": LICENSE_URL.rstrip("/") + "/",
        "isAccessibleForFree": True,
        "isBasedOn": SOURCE_SYSTEM,
        "spatialCoverage": "日本",
        "creator": {"@type": "Person", "name": MAINTAINER_NAME, "url": MAINTAINER},
        "distribution": [
            download("rdf", name, "application/n-triples" if ".nt" in name else "text/turtle")
            for name in dumps
        ]
        + [download("csv", name, "text/csv") for name in tables],
    }
    text = json.dumps(described, ensure_ascii=False).replace("</", "<\\/")
    return f'<script type="application/ld+json">{text}</script>'


def front_page(
    uris: Uris,
    title: str,
    notice: str,
    snapshot: str,
    facts: dict[str, Any],
    dumps: dict[str, int],
    labels: dict[str, str],
    pairs: dict[str, Any] | None = None,
    tables: list[str] | None = None,
) -> str:
    n = {key: f"{value:,}" for key, value in facts.items() if isinstance(value, int)}
    tiles = "".join(
        f'<div class="tile"><b>{value}</b><span>{label}</span></div>'
        for value, label in (
            (n["products"], "農薬"),
            (n["applications"], "適用表の行"),
            (n["crop_items"], "適用表の作物名"),
            (n["reaches"], "作物名と作物の組の判定"),
        )
    )
    body = (
        f"<h1>{title}</h1>"
        f'<p class="lead">日本で登録されている農薬 {n["products"]} 件について、どの作物が対象かを調べやすくしたデータです。'
        "農林水産省の農薬登録情報提供システムの情報をもとに、"
        "Linked Open Data(プログラムからも使える公開データ)として公開しています。</p>"
        f'<p class="count">{snapshot} 時点のデータ</p>'
        f'<p class="notice">{notice}</p>'
        '<figure class="video"><video controls preload="metadata" poster="intro.jpg" '
        'width="1920" height="1080" aria-describedby="video-note">'
        '<source src="intro.mp4" type="video/mp4"></video>'
        '<figcaption id="video-note">紹介動画(50秒、音声なし)。解決したい課題と、このデータが解決することを、'
        "数字で説明します。同じ内容を、この下に文章で書いています。</figcaption></figure>"
        '<form class="lookup" action="crop/index.html" method="get">'
        '<label>作物名で調べる<input name="q" type="search" placeholder="例: ブロッコリー" '
        'autocomplete="off"></label><button>調べる</button></form>'
        + _problem(n, pairs, facts["links"])
        + _example(uris, facts, labels)
        + "<h2>収録しているデータ</h2>"
        f'<div class="tiles">{tiles}</div>'
        '<p>調べ方とデータの取り出し方は「<a href="usage.html">使い方</a>」に、'
        f'データの構成と形式、判定の根拠は「<a href="{ABOUT_FILE}">データの説明</a>」にまとめています。</p>'
        "<h2>出典と利用条件</h2>"
        f'<p>出典:「農薬登録情報提供システム」(農林水産省)(<a href="{SOURCE_SYSTEM}">{SOURCE_SYSTEM}</a>)'
        f'({snapshot} に利用)、<a href="{TERMS_URL}">公共データ利用規約(第1.0版)</a>。'
        "同システムの情報を tsutsuhiro が編集・加工して作成しました。"
        "農林水産省が作成・保証したものではありません。"
        f'このデータの利用条件は <a href="{LICENSE_URL}">CC BY 4.0</a> です。</p>'
    )
    head = search_description(uris, title, snapshot, dumps, tables or [])
    return shell(title, body, snapshot, current="index.html", head=head)
