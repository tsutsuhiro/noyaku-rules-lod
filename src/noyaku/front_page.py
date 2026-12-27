"""最初のページ。何のデータか、どこに何があるか、どこまで確かめたかを1ページで示す。

数は、書き出すデータから数える。文に数を書き込まない。
"""

from collections import Counter
from html import escape
from typing import Any

from rdflib import RDF
from rdflib.namespace import SKOS

from noyaku.layout import shell
from noyaku.rdf import BASIS_SLUGS, QA_DOCUMENT, SOURCE_SYSTEM, Uris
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
    for _, predicate, value in triples:
        if predicate == RDF.type:
            types[str(value)] += 1
        elif predicate == vocab.basis:
            basis[str(value)] += 1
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
    }


def _table(head: tuple[str, ...], rows: list[tuple[str, ...]]) -> str:
    cells = "".join(f"<th>{title}</th>" for title in head)
    body = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows)
    return f'<div class="scroll"><table><tr>{cells}</tr>{body}</table></div>'


def _examples(uris: Uris, labels: dict[str, str]) -> str:
    """名前から実在の URI を引いて、例を作る。データにないものは出さない。"""
    by_label = {label: uri for uri, label in labels.items() if uri.startswith(uris.base + "crop/")}
    items = []
    crop = by_label.get(EXAMPLE_CROP)
    if crop:
        path = crop[len(uris.base) :]
        items.append(
            f'<li><a href="{path}.html">{EXAMPLE_CROP}のページ</a>。'
            "この作物に関係する登録名が、及ぶか及ばないかと根拠つきで並びます。"
            f'同じ内容の RDF は <a href="{path}.ttl">Turtle</a> と '
            f'<a href="{path}.jsonld">JSON-LD</a> です。</li>'
        )
    number, name = EXAMPLE_LOOKUP
    if uris.base + f"product/{number}" in labels and name in by_label:
        items.append(
            f'<li><a href="check.html?product={number}&amp;crop={escape(name)}">'
            f"登録番号 {number} の製品と{name}を引いた結果</a>。"
            "作物そのものの登録と作物群の登録が重なり、収穫前日数が違う例です。"
            "個別の登録内容に従うと読みます。</li>"
        )
    return f"<h2>例</h2><ul>{''.join(items)}</ul>" if items else ""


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
        (escape(label), f"{count:,}", "及ぶ" if label in COVERING_BASES else "及ばない")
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
            (n["products"], "製品"),
            (n["applications"], "適用情報(登録内容の行)"),
            (n["crop_items"], "作物項目(登録に使う作物名)"),
            (n["reaches"], "登録の及び方(登録名と作物の組)"),
            (n["links"], "外の語彙へのリンク"),
            (f"{total:,}", "トリプル"),
        )
    )
    cards = (
        '<div class="cards">'
        '<div class="card"><h3><a href="check.html">登録の根拠を引く</a></h3>'
        "<p>製品と作物を1組入れると、関係する登録行を、読み方の根拠つきで並べます。公開している JSON-LD だけを読んで動きます。</p></div>"
        '<div class="card"><h3><a href="crop/index.html">作物から見る</a></h3>'
        "<p>作物ごとに、どの登録名での登録が及び、どれが及ばないかを見られます。</p></div>"
        '<div class="card"><h3><a href="#files">データをまとめて読む</a></h3>'
        "<p>Turtle と N-Triples のファイル、語彙、データの形(SHACL)、SPARQL の例があります。</p></div>"
        "</div>"
    )
    body = (
        f"<h1>{title}</h1>"
        '<p class="lead">農薬の登録内容と、「この登録名での登録は、この作物に及ぶか」という読み方の結果を、'
        "根拠をたどれる Linked Open Data にしたものです。</p>"
        f'<p class="count">{snapshot} 時点のデータ</p>'
        f'<p class="notice">{notice}</p>'
        f'<div class="tiles">{tiles}</div>' + cards + "<h2>何のデータか</h2>"
        "<p>農薬は、登録された作物に、決められた時期と回数でしか使えません。"
        "登録に書かれた作物名には読み方の規則があります。作物群への登録はそこに含まれる作物に及び、"
        "「〜を除く」と書かれた作物には及ばず、個別の作物に登録があればそちらの内容に従います。"
        f'この規則は、農林水産省の通知の Q&amp;A(<a href="{QA_DOCUMENT}">PDF</a>)に文章で書かれています。</p>'
        "<p>このデータは、登録の内容と、その読み方を当てた結果を、1つずつ URI を持つ形で開いたものです。"
        "「この登録名での登録は、この作物に及ぶか。根拠は何か」を、作物ごとにたどれます。</p>"
        + _examples(uris, labels)
        + "<h2>中身</h2>"
        + _table(
            ("表すもの", "数", "URI の形", "一覧"),
            [
                (
                    "作物項目(登録に使われる作物名)",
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
                    "製品",
                    n["products"],
                    "product/&lt;登録番号&gt;",
                    '<a href="product/index.html">一覧</a>',
                ),
                ("適用情報(登録内容の1行)", n["applications"], "product/&lt;登録番号&gt;#a-…", ""),
                (
                    "登録の及び方(登録名と作物の組)",
                    n["reaches"],
                    "crop/&lt;対象の作物&gt;#reach-&lt;登録名&gt;",
                    "",
                ),
            ],
        )
        + f'<p class="uri">URI の先頭: {escape(uris.base)}</p>'
        "<p>作物項目・病害虫雑草・製品の URI を開くと、人が読むページが返ります。"
        "同じ場所に .ttl を付けると Turtle、.jsonld を付けると JSON-LD が返ります。"
        "適用情報は製品のページの中、登録の及び方は対象の作物のページの中の項目です。</p>"
        "<h2>外の語彙へのリンク</h2>"
        f"<p>作物項目のうち {n['links']} 件を、"
        f'<a href="{CVO_PAGE}">農作物語彙体系(CVO)</a>の概念に skos:closeMatch でつないでいます。'
        "つなぐのは、名前が相手の概念1つの日本語の優先ラベルと同じで、ほかの概念の名前と重ならないときだけです。"
        "相手の概念からは、AGROVOC などへのリンクをたどれます。"
        f'対応の表は <a href="{REPOSITORY}/blob/main/data/links/cvo.csv">cvo.csv</a> にあります。</p>'
        "<h2>登録の及び方の内訳</h2>"
        "<p>登録名と個別の作物の組を、読み方の根拠で分けた数です。</p>"
        + _table(("根拠の種類", "組の数", "読み"), basis_rows)
        + '<h2 id="files">まとめて読むファイル</h2>'
        + _table(("ファイル", "トリプル数"), dump_rows)
        + f'<p><a href="vocab.html">語彙</a>、<a href="dataset/{snapshot}.html">データの説明</a>、'
        f'<a href="data/rdf/{snapshot}/shapes.ttl">データの形(SHACL)</a>、'
        f'<a href="{REPOSITORY}/tree/main/queries">問い合わせの例(SPARQL)</a>。</p>'
        '<h2>確かめたこと</h2><p><a href="verify.html">何を、どう確かめたか(数と手順)</a></p><ul>'
        f"<li>読み方の規則が、通知の Q&amp;A の Q1〜Q13 の事例どおりに働くこと"
        f'(<a href="{REPOSITORY}/blob/main/tests/test_rules_qa.py">テスト</a>)</li>'
        "<li>書き出した RDF の全件が、データの形(SHACL)に合うこと</li>"
        "<li>このページ群の中のリンクが、すべて実在するページと項目を指すこと</li>"
        "<li>登録の根拠を引く画面の読み方が、規則と同じ結果を返すこと</li>"
        "<li>同じ元データからは、いつ書き出しても同じ内容のファイルになること</li></ul>"
        "<h2>このデータでは分からないこと</h2><ul>"
        "<li>示すのは登録上の根拠で、使用の可否ではありません</li>"
        f"<li>収穫前日数は、使用時期の文の全体が「収穫N日前まで」「収穫前日まで」の {n['with_days']} 件に"
        f"だけ付けています。使用時期の文があるのは {n['with_usage_time']} 件で、文はそのまま残しています</li>"
        f"<li>読み方を決められない作物名は「解釈未確定」とし、及ぶとは扱いません"
        f"(登録の及び方のうち {facts['basis'].get('解釈未確定', 0):,} 組)</li>"
        f"<li>作物名が作物の一覧にない適用情報が {n['without_crop_item']} 件あります。"
        "作物名の文だけを持ち、作物項目にはつながっていません</li>"
        "<li>個別の登録と作物群の登録が重なるとき、段を製品の全部の行で比べるか、"
        "同じ病害虫・雑草の行どうしで比べるかは、Q&amp;A の文面から決まりません。両方の読みを出しています</li>"
        "<li>有効成分、剤型、登録者の情報は入っていません</li></ul>"
        "<h2>出典と利用条件</h2>"
        f'<p>出典:「農薬登録情報提供システム」(農林水産省)(<a href="{SOURCE_SYSTEM}">{SOURCE_SYSTEM}</a>)'
        f'({snapshot} に利用)、<a href="{TERMS_URL}">公共データ利用規約(第1.0版)</a>。'
        "同システムの情報を tsutsuhiro が編集・加工して作成しました。"
        "農林水産省が作成・保証したものではありません。</p>"
        f'<p>リンク先の <a href="{CVO_PAGE}">農作物語彙体系(CVO)</a> ver.3.12 は、'
        f'<a href="{LICENSE_URL}">CC BY 4.0</a> で公開されています。'
        "対応の表には、相手の概念の URI と日本語の名前を入れています。</p>"
        f'<p>このデータの利用条件は <a href="{LICENSE_URL}">CC BY 4.0</a> です。'
        f'書き出す処理とテストは <a href="{REPOSITORY}">{REPOSITORY}</a> にあります(MIT License)。'
        "新しい時点の元データを置けば、同じ処理でこのページ群の全部を書き出せます。</p>"
    )
    return shell(title, body, snapshot, current="index.html")
