"""最初のページ。何の問題を解くデータか、中身、使い方、確かめたこと、扱いの範囲を1ページで示す。

数は、書き出すデータから数える。文に数を書き込まない。
"""

from collections import Counter
from html import escape
from typing import Any

from rdflib import RDF
from rdflib.namespace import SKOS

from noyaku import rules
from noyaku.layout import shell
from noyaku.rdf import BASIS_LABELS, BASIS_SLUGS, QA_DOCUMENT, SOURCE_SYSTEM, Uris
from noyaku.rules import COVERING_BASES

REPOSITORY = "https://github.com/tsutsuhiro/noyaku-rules-lod"
LICENSE_URL = "https://creativecommons.org/licenses/by/4.0/"
TERMS_URL = "https://www.digital.go.jp/resources/open_data/public_data_license_v1.0"
CVO_PAGE = "https://cavoc.org/cvo.html"
EXAMPLE_CROP = "ブロッコリー"
EXAMPLE_LOOKUP = ("20624", "畑わさび")


def count_facts(uris: Uris, triples: Any) -> dict[str, Any]:
    vocab = uris.vocab
    types: Counter[str] = Counter()
    basis: Counter[str] = Counter()
    predicates: Counter[str] = Counter()
    target_of: dict[str, str] = {}
    covering: set[str] = set()
    for subject, predicate, value in triples:
        if predicate == RDF.type:
            types[str(value)] += 1
        elif predicate == vocab.basis:
            basis[str(value)] += 1
        elif predicate == vocab.targetCrop:
            target_of[str(subject)] = str(value)
        elif predicate == vocab.covers and value.value is True:
            covering.add(str(subject))
        elif predicate in (vocab.preHarvestDays, vocab.crop, vocab.usageTime, SKOS.closeMatch):
            predicates[str(predicate)] += 1
    applications = types[str(vocab.Application)]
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
        "covering_names": Counter(target_of[r] for r in covering if r in target_of),
    }


def _table(head: tuple[str, ...], rows: list[tuple[str, ...]]) -> str:
    cells = "".join(f"<th>{title}</th>" for title in head)
    body = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows)
    return f'<div class="scroll"><table><tr>{cells}</tr>{body}</table></div>'


def _crop_uris(uris: Uris, labels: dict[str, str]) -> dict[str, str]:
    return {label: uri for uri, label in labels.items() if uri.startswith(uris.base + "crop/")}


def _problem(uris: Uris, facts: dict[str, Any], labels: dict[str, str]) -> str:
    """作物名だけで探すと見落とす、ということを、例の作物の数で示す。"""
    crop = _crop_uris(uris, labels).get(EXAMPLE_CROP)
    count = facts["covering_names"].get(crop, 0) if crop else 0
    if not count:
        return ""
    return f"例えば{EXAMPLE_CROP}には、作物群の名前を含め、{count:,} の作物名の登録を使えます。"


def _examples(uris: Uris, labels: dict[str, str]) -> str:
    """名前から実在の URI を引いて、例を作る。データにないものは出さない。"""
    crops = _crop_uris(uris, labels)
    items = []
    crop = crops.get(EXAMPLE_CROP)
    if crop:
        path = crop[len(uris.base) :]
        items.append(
            f'<li><a href="{path}.html">{EXAMPLE_CROP}のページ</a>: '
            f"関係する作物名と、その作物名の登録を{EXAMPLE_CROP}に使えるかを、根拠とともに並べています"
            f'(<a href="{path}.ttl">Turtle</a>、<a href="{path}.jsonld">JSON-LD</a>)。</li>'
        )
    number, name = EXAMPLE_LOOKUP
    product = labels.get(uris.base + f"product/{number}")
    if product and name in crops:
        items.append(
            f'<li><a href="check.html?product={number}&amp;crop={escape(name)}">'
            f"{escape(product)}(登録番号 {number})と{name}を調べた結果</a>: "
            f"{name}への登録と作物群への登録で収穫前日数が違い、{name}への登録の内容に従う例です。</li>"
        )
    return f"<h2>例</h2><ul>{''.join(items)}</ul>" if items else ""


def _reading(label: str) -> str:
    if label == rules.BASIS_UNINTERPRETED:
        return "使えるとは扱わない"
    return "使える" if label in COVERING_BASES else "使えない"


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
    basis_rows = [
        (escape(BASIS_LABELS[label]), f"{count:,}", _reading(label))
        for label, count in facts["basis"].items()
        if count
    ]
    dump_rows = [
        (f'<a href="data/rdf/{snapshot}/{escape(name)}">{escape(name)}</a>', f"{count:,}")
        for name, count in dumps.items()
    ]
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
        '<div class="card"><h3><a href="check.html">製品と作物から調べる</a></h3>'
        "<p>製品と作物を選ぶと、その製品の適用表のうち作物に関係する行を取り出し、行ごとに、その作物に使えるかを示します。"
        "画面は、公開している JSON-LD を読んで動きます。</p></div>"
        '<div class="card"><h3><a href="crop/index.html">作物から調べる</a></h3>'
        "<p>作物ごとに、関係する作物名と、その作物名の登録を使えるかを一覧できます。</p></div>"
        '<div class="card"><h3><a href="#files">データをダウンロードする</a></h3>'
        "<p>Turtle と N-Triples のファイル、語彙、SHACL、SPARQL の例があります。</p></div>"
        "</div>"
    )
    body = (
        f"<h1>{title}</h1>"
        '<p class="lead">ある作物に使える農薬の登録を、作物群への登録も含めて、'
        "根拠とともに調べられる Linked Open Data です。</p>"
        f'<p class="count">{snapshot} 時点のデータ</p>'
        f'<p class="notice">{notice}</p>'
        f'<div class="tiles">{tiles}</div>' + cards + "<h2>作物名だけでは見つからない登録</h2>"
        "<p>農薬は、ラベルの適用表に書かれた作物に、書かれた使用方法で使います。"
        "適用表の作物名には、「ブロッコリー」のような個別の作物の名前のほか、"
        "「野菜類」のような作物群の名前もあります。作物群に登録された農薬は、"
        "その作物群に含まれる作物にも使えます。そのため、作物の名前で登録を探すだけでは、"
        "作物群への登録を見落とします。" + _problem(uris, facts, labels) + "</p>"
        "<p>どの作物群にどの作物が含まれるかは、農林水産省の通知が作物名の分類として示しています。"
        "「〜を除く」と書かれた作物には作物群の登録を使えないことや、"
        "作物そのものと作物群の両方に登録があるときは作物そのものへの登録の内容に従うことは、"
        f'その通知の Q&amp;A(<a href="{QA_DOCUMENT}">PDF</a>)に書かれています。</p>'
        "<p>このデータでは、適用表に出てくる作物名と個別の作物の組ごとに、その作物名の登録をその作物に使えるかを、"
        "分類と Q&amp;A に従って判定しています。判定ごとに URI を付け、根拠の種類と根拠になる Q&amp;A の項目を示しています。</p>"
        + _examples(uris, labels)
        + "<h2>データの中身と URI</h2>"
        + _table(
            ("対象", "数", "URI の形", "一覧"),
            [
                (
                    "作物名(作物群を含む)",
                    n["crop_items"],
                    "crop/&lt;作物コード&gt;",
                    '<a href="crop/index.html">一覧</a>',
                ),
                (
                    "病害虫・雑草",
                    n["pests"],
                    "pest/&lt;番号&gt;",
                    '<a href="pest/index.html">一覧</a>',
                ),
                (
                    "農薬の製品",
                    n["products"],
                    "product/&lt;登録番号&gt;",
                    '<a href="product/index.html">一覧</a>',
                ),
                ("適用表の行", n["applications"], "product/&lt;登録番号&gt;#a-…", ""),
                (
                    "作物名と作物の組の判定",
                    n["reaches"],
                    "crop/&lt;作物の作物コード&gt;#reach-&lt;作物名の作物コード&gt;",
                    "",
                ),
            ],
        )
        + f'<p class="uri">URI の先頭: {escape(uris.base)}</p>'
        "<p>作物名・病害虫・雑草・製品の URI を開くと HTML のページが、末尾に .ttl を付けると Turtle が、"
        ".jsonld を付けると JSON-LD が返ります。適用表の行は製品のページに、判定は作物のページに載っています。</p>"
        "<h2>農作物語彙体系へのリンク</h2>"
        f"<p>作物名のうち {n['links']} 件を、"
        f'<a href="{CVO_PAGE}">農作物語彙体系(CVO)</a>の概念に skos:closeMatch でつないでいます。'
        "つなぐのは、作物名が CVO の概念1つの日本語の優先ラベルと一致し、ほかの概念のラベルとは一致しない場合だけです。"
        "CVO の概念からは、AGROVOC などの語彙へのリンクをたどれます。"
        f'対応表は <a href="{REPOSITORY}/blob/main/data/links/cvo.csv">cvo.csv</a> です。</p>'
        "<h2>判定の内訳</h2>"
        f"<p>作物名と個別の作物の組 {n['reaches']} 組を、根拠の種類で分けた数です。</p>"
        + _table(("根拠の種類", "組の数", "判定"), basis_rows)
        + '<h2 id="files">ダウンロード</h2>'
        + _table(("ファイル", "トリプル数"), dump_rows)
        + f'<p>このほか、<a href="vocab.html">語彙</a>、<a href="dataset/{snapshot}.html">データの説明</a>、'
        f'<a href="data/rdf/{snapshot}/shapes.ttl">SHACL</a>、'
        f'<a href="{REPOSITORY}/tree/main/queries">SPARQL の例</a>を公開しています。</p>'
        "<h2>確かめたこと</h2>"
        '<p>それぞれの方法と結果は「<a href="verify.html">確かめたこと</a>」のページに載せています。</p><ul>'
        "<li>作物名の読み方を実装したプログラムが、通知の Q&amp;A(Q1〜Q13)の事例と同じ結果を返すこと"
        f'(<a href="{REPOSITORY}/blob/main/tests/test_rules_qa.py">テスト</a>)</li>'
        "<li>書き出した RDF の全件が、SHACL で定めた形に合うこと</li>"
        "<li>このサイトの内部リンクが、すべて実在するページと項目を指すこと</li>"
        "<li>「使えるか調べる」画面が、読み方のプログラムと同じ結果を返すこと</li>"
        "<li>同じ元データからは、何度書き出しても同じファイルになること</li></ul>"
        "<h2>扱いの範囲</h2><ul>"
        f"<li>収穫前日数を数値にしたのは、使用時期の欄が「収穫N日前まで」「収穫前日まで」だけの {n['with_days']} 行です"
        f"(使用時期のある {n['with_usage_time']} 行のうち)。ほかの行は、使用時期の文だけを持ちます。</li>"
        "<li>読み方を決められない作物名は、どの作物にも使えるとは扱いません"
        f"(判定 {facts['basis'].get(rules.BASIS_UNINTERPRETED, 0):,} 組)。</li>"
        f"<li>作物名の一覧にない作物名を使う適用表の行が {n['without_crop_item']} 行あり、"
        "これらの行は判定していません。</li>"
        "<li>作物そのものへの登録と作物群への登録が重なるとき、適用表全体で比べるか、"
        "同じ病害虫・雑草の行どうしで比べるかは、Q&amp;A の文面から決まりません。"
        "「使えるか調べる」画面では、両方の結果を示します。</li>"
        "<li>有効成分、剤型、登録者の情報は含みません。</li></ul>"
        "<h2>出典と利用条件</h2>"
        f'<p>出典:「農薬登録情報提供システム」(農林水産省)(<a href="{SOURCE_SYSTEM}">{SOURCE_SYSTEM}</a>)'
        f'({snapshot} に利用)、<a href="{TERMS_URL}">公共データ利用規約(第1.0版)</a>。'
        "同システムの情報を tsutsuhiro が編集・加工して作成しました。"
        "農林水産省が作成・保証したものではありません。</p>"
        f'<p>このデータの利用条件は <a href="{LICENSE_URL}">CC BY 4.0</a> です。'
        f'リンク先の<a href="{CVO_PAGE}">農作物語彙体系(CVO)</a> ver.3.12 も CC BY 4.0 で公開されており、'
        "対応表には CVO の概念の URI と日本語の名前を収めています。</p>"
        f'<p>データを書き出す処理とテストは <a href="{REPOSITORY}">{REPOSITORY}</a> にあります(MIT License)。'
        "新しい時点の元データを置けば、同じ処理でサイト全体を書き出せます。</p>"
    )
    return shell(title, body, snapshot, current="index.html")
