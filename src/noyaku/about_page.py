"""「データの説明」のページ。背景、構成、URI、判定の根拠、問い合わせの例、扱いの範囲をまとめる。"""

from html import escape
from typing import Any

from noyaku import rules
from noyaku.front_page import (
    ABOUT_FILE,
    CVO_PAGE,
    EXAMPLE_CROP,
    LICENSE_URL,
    REPOSITORY,
    TERMS_URL,
    crop_uris,
    example_judgments,
    table,
)
from noyaku.layout import shell
from noyaku.rdf import BASIS_LABELS, QA_DOCUMENT, SOURCE_SYSTEM, Uris
from noyaku.rules import COVERING_BASES

SECTIONS = (
    ("background", "1. 背景"),
    ("model", "2. データの構成"),
    ("uri", "3. URI と形式"),
    ("basis", "4. 判定の根拠"),
    ("links", "5. 農作物語彙体系へのリンク"),
    ("query", "6. 問い合わせの例"),
    ("files", "7. ダウンロード"),
    ("scope", "8. 扱いの範囲"),
    ("source", "9. 出典と利用条件"),
)

_BOXES = (
    (20, 30, 150, "農薬の製品"),
    (240, 30, 150, "適用表の行"),
    (240, 150, 150, "病害虫・雑草"),
    (470, 30, 170, "作物名(作物群を含む)"),
    (470, 150, 170, "判定"),
    (700, 30, 130, "CVO の概念"),
    (700, 150, 130, "Q&A の項目"),
)
_ARROWS = (
    (240, 55, 170, 55, 205, 47, "製品"),
    (390, 55, 470, 55, 430, 47, "作物名"),
    (315, 80, 315, 150, 372, 120, "病害虫・雑草"),
    (555, 150, 555, 80, 598, 112, "登録の作物名"),
    (640, 55, 700, 55, 670, 47, "近い概念"),
    (640, 175, 700, 175, 670, 167, "根拠"),
)


def _figure() -> str:
    boxes = "".join(
        f'<rect x="{x}" y="{y}" width="{w}" height="50" rx="6" fill="#fff" stroke="#2f6b3a"/>'
        f'<text x="{x + w / 2}" y="{y + 30}" text-anchor="middle">{escape(label)}</text>'
        for x, y, w, label in _BOXES
    )
    arrows = "".join(
        f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="#5b6770" marker-end="url(#tip)"/>'
        f'<text x="{tx}" y="{ty}" text-anchor="middle" font-size="12" fill="#5b6770">{label}</text>'
        for x1, y1, x2, y2, tx, ty, label in _ARROWS
    )
    return (
        '<figure><svg viewBox="0 0 850 230" role="img" aria-labelledby="model-title" '
        'style="max-width:100%;height:auto;font-size:14px">'
        '<title id="model-title">データの構成。適用表の行は製品・作物名・病害虫・雑草を指し、'
        "判定は登録の作物名と対象の作物を指す。</title>"
        '<defs><marker id="tip" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">'
        '<path d="M0,0 L8,4 L0,8 z" fill="#5b6770"/></marker></defs>'
        + boxes
        + arrows
        + '<text x="598" y="130" text-anchor="middle" font-size="12" fill="#5b6770">対象の作物</text>'
        "</svg><figcaption>矢印は、どの項目がどの項目を指すかを表します。"
        "判定は、登録の作物名と対象の作物の2つを指します。</figcaption></figure>"
    )


def _query(crop: str) -> str:
    return (
        "PREFIX nrl: <https://tsutsuhiro.github.io/noyaku-rules-lod/vocab#>\n"
        "PREFIX skos: <http://www.w3.org/2004/02/skos/core#>\n\n"
        "SELECT ?registeredName ?basis ?level ?needsReview WHERE {\n"
        f'  VALUES ?cropName {{ "{crop}"@ja }}\n'
        "  ?crop skos:prefLabel ?cropName .\n"
        "  ?reach nrl:targetCrop ?crop ;\n"
        "         nrl:covers true ;\n"
        "         nrl:registeredAs/skos:prefLabel ?registeredName ;\n"
        "         nrl:basis/skos:prefLabel ?basis ;\n"
        "         nrl:level ?level ;\n"
        "         nrl:needsReview ?needsReview .\n"
        "}\n"
        "ORDER BY ?level ?registeredName"
    )


def _reading(label: str) -> str:
    if label == rules.BASIS_UNINTERPRETED:
        return "使えるとは扱わない"
    return "使える" if label in COVERING_BASES else "使えない"


def about_page(
    uris: Uris,
    notice: str,
    snapshot: str,
    facts: dict[str, Any],
    dumps: dict[str, int],
    labels: dict[str, str],
) -> str:
    n = {key: f"{value:,}" for key, value in facts.items() if isinstance(value, int)}
    crop, judgments = example_judgments(uris, facts, labels)
    covering = sum(1 for record in judgments if record["covers"])
    path = crop[len(uris.base) :] if crop in crop_uris(uris, labels).values() else ""
    contents = "".join(f'<li><a href="#{anchor}">{title}</a></li>' for anchor, title in SECTIONS)
    heading = {anchor: f'<h2 id="{anchor}">{title}</h2>' for anchor, title in SECTIONS}
    basis_rows = [
        (escape(BASIS_LABELS[label]), f"{count:,}", _reading(label))
        for label, count in facts["basis"].items()
        if count
    ]
    dump_rows = [
        (f'<a href="data/rdf/{snapshot}/{escape(name)}">{escape(name)}</a>', f"{count:,}")
        for name, count in dumps.items()
    ]
    example = (
        f"<p>例えば{EXAMPLE_CROP}は、"
        f'<a href="{path}.html">HTML</a>、<a href="{path}.ttl">Turtle</a>、'
        f'<a href="{path}.jsonld">JSON-LD</a> の3つの形式で開けます。</p>'
        if path
        else ""
    )
    result = (
        f"<p>{snapshot} 時点のデータでは、結果は {covering:,} 件です。"
        f'<a href="{path}.html">{EXAMPLE_CROP}のページ</a>で「使える」と表示される行と同じ内容です。</p>'
        if path
        else ""
    )
    body = (
        "<h1>データの説明</h1>"
        f"<p>農薬 {n['products']} 製品の適用表 {n['applications']} 行と、"
        f"適用表の作物名を個別の作物に使えるかの判定 {n['reaches']} 組を収めた Linked Open Data です"
        f"({snapshot} 時点)。</p>"
        f'<p class="notice">{notice}</p>'
        f'<nav aria-label="このページの目次"><ul class="list">{contents}</ul></nav>'
        + heading["background"]
        + "<p>農薬は、ラベルの適用表に書かれた作物に、書かれた使用方法で使います。"
        "適用表の作物名には、個別の作物の名前のほかに、「野菜類」のような作物群の名前や、"
        "「〜を除く」で一部の作物を除いた名前、栽培条件の付いた名前があります。</p>"
        "<p>作物群に登録された農薬は、その作物群に含まれる作物にも使えます。"
        "このため、ある作物に使える登録を調べるには、その作物を含む作物群の登録まで集め、"
        "除外に当たらないかを1つずつ確かめる必要があります。"
        "適用表の作物名は文字で書かれているため、プログラムでこの作業を行うには、名前の読み方を実装する必要があります。</p>"
        "<p>読み方は、農林水産省の通知と、その "
        f'Q&amp;A(<a href="{QA_DOCUMENT}">PDF</a>)に書かれています。主なものは次のとおりです。</p><ul>'
        "<li>作物群への登録は、その作物群に含まれる作物に使える</li>"
        "<li>「〜を除く」と書かれた作物には、その登録を使えない</li>"
        "<li>作物そのものと作物群の両方に登録があるときは、作物そのものへの登録の内容に従う</li>"
        "<li>品種名や別名への登録は、その名前の作物にだけ使える</li></ul>"
        "<p>このデータは、この読み方を作物名と作物のすべての組に当てはめた結果です。"
        "プログラムからは、ある作物に使える登録を、作物名の文字を読まずに取り出せます。</p>"
        + heading["model"]
        + _figure()
        + table(
            ("対象", "数", "内容", "一覧"),
            [
                (
                    "農薬の製品",
                    n["products"],
                    "名称、登録番号、農薬の種類、用途、登録年月日",
                    '<a href="product/index.html">一覧</a>',
                ),
                (
                    "適用表の行",
                    n["applications"],
                    "作物名、病害虫・雑草、使用方法、希釈倍数、使用時期、使用回数など。製品のページに載っています",
                    "",
                ),
                (
                    "作物名(作物群を含む)",
                    n["crop_items"],
                    "名前、作物コード、種類、上位の作物群、除外する作物名、条件",
                    '<a href="crop/index.html">一覧</a>',
                ),
                (
                    "病害虫・雑草",
                    n["pests"],
                    "名前、番号",
                    '<a href="pest/index.html">一覧</a>',
                ),
                (
                    "作物名と作物の組の判定",
                    n["reaches"],
                    "使えるかどうか、根拠の種類、上位の段数、根拠の Q&amp;A の項目。対象の作物のページに載っています",
                    "",
                ),
            ],
        )
        + '<p>項目の定義は<a href="vocab.html">語彙</a>に、このデータ全体の説明は'
        f'<a href="dataset/{snapshot}.html">データセットのページ</a>にあります。</p>'
        + heading["uri"]
        + f'<p class="uri">URI の先頭: {escape(uris.base)}</p>'
        + table(
            ("対象", "URI の形"),
            [
                ("作物名(作物群を含む)", "crop/&lt;作物コード&gt;"),
                ("病害虫・雑草", "pest/&lt;番号&gt;"),
                ("農薬の製品", "product/&lt;登録番号&gt;"),
                ("適用表の行", "product/&lt;登録番号&gt;#a-&lt;行の内容から作った12桁&gt;"),
                (
                    "作物名と作物の組の判定",
                    "crop/&lt;対象の作物の作物コード&gt;#reach-&lt;登録の作物名の作物コード&gt;",
                ),
            ],
        )
        + "<p>作物名・病害虫・雑草・製品の URI を開くと HTML のページが返ります。"
        "末尾に .ttl を付けると Turtle が、.jsonld を付けると JSON-LD が返ります。</p>"
        + example
        + heading["basis"]
        + f"<p>判定 {n['reaches']} 組を、根拠の種類で分けた数です。</p>"
        + table(("根拠の種類", "組の数", "判定"), basis_rows)
        + "<p>判定には「上位の段数」も付けています。0 は作物そのもの、1 はすぐ上の作物群で、"
        "数が大きいほど広い作物群です。作物そのものと作物群の両方に登録があるときは、"
        "段数の小さい登録の内容に従います。</p>"
        + heading["links"]
        + f"<p>作物名のうち {n['links']} 件を、"
        f'<a href="{CVO_PAGE}">農作物語彙体系(CVO)</a>の概念に skos:closeMatch でつないでいます。'
        "つなぐのは、作物名が CVO の概念1つの日本語の優先ラベルと一致し、"
        "ほかの概念のラベルとは一致しない場合だけです。"
        "CVO の概念からは、AGROVOC などの語彙へのリンクをたどれます。"
        f'対応表は <a href="{REPOSITORY}/blob/main/data/links/cvo.csv">cvo.csv</a> です。</p>'
        + heading["query"]
        + f"<p>問い: {EXAMPLE_CROP}に登録を使える作物名は、どれか。</p>"
        + f"<pre><code>{escape(_query(EXAMPLE_CROP))}</code></pre>"
        + result
        + "<p>crops.ttl、vocab.ttl、reach.nt.gz を RDF ストアに読み込むと実行できます。"
        f'ほかの例は <a href="{REPOSITORY}/tree/main/queries">queries</a> にあります。</p>'
        + heading["files"]
        + table(("ファイル", "トリプル数"), dump_rows)
        + f'<p>形の定義は <a href="data/rdf/{snapshot}/shapes.ttl">shapes.ttl</a>(SHACL)です。'
        "全件がこの形に合うことを確かめています"
        '(<a href="verify.html">確かめたこと</a>)。</p>' + heading["scope"] + "<ul>"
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
        + heading["source"]
        + f'<p>出典:「農薬登録情報提供システム」(農林水産省)(<a href="{SOURCE_SYSTEM}">{SOURCE_SYSTEM}</a>)'
        f'({snapshot} に利用)、<a href="{TERMS_URL}">公共データ利用規約(第1.0版)</a>。'
        "同システムの情報を tsutsuhiro が編集・加工して作成しました。"
        "農林水産省が作成・保証したものではありません。</p>"
        f'<p>このデータの利用条件は <a href="{LICENSE_URL}">CC BY 4.0</a> です。'
        f'リンク先の<a href="{CVO_PAGE}">農作物語彙体系(CVO)</a> ver.3.12 も CC BY 4.0 で公開されており、'
        "対応表には CVO の概念の URI と日本語の名前を収めています。</p>"
        f'<p>データを書き出す処理とテストは <a href="{REPOSITORY}">{REPOSITORY}</a> にあります(MIT License)。'
        "新しい時点の元データを置けば、同じ処理でサイト全体を書き出せます。</p>"
    )
    return shell("データの説明", body, snapshot, current=ABOUT_FILE)
