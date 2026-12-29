"""「データの説明」のページ。背景、構成、URI、判定の根拠、問い合わせの例、扱いの範囲をまとめる。"""

from html import escape
from typing import Any

from noyaku import rules
from noyaku.findings import Findings
from noyaku.front_page import (
    ABOUT_FILE,
    CVO_PAGE,
    EXAMPLE_CROP,
    LICENSE_URL,
    TERMS_URL,
    crop_uris,
    example_judgments,
    table,
)
from noyaku.layout import APP_TITLE, APP_URL, shell
from noyaku.rdf import BASIS_LABELS, QA_DOCUMENT, REPOSITORY, SOURCE_SYSTEM, Uris
from noyaku.rules import COVERING_BASES
from noyaku.tables import METADATA_FILE, TableSummary

SECTIONS = (
    ("background", "1. 背景"),
    ("model", "2. データの構成"),
    ("uri", "3. URI と形式"),
    ("basis", "4. 判定の根拠"),
    ("links", "5. ほかのデータへのリンク"),
    ("query", "6. 問い合わせの例"),
    ("files", "7. ダウンロード"),
    ("scope", "8. 扱いの範囲"),
    ("findings", "9. 元データを読んで分かったこと"),
    ("updates", "10. 更新の方針"),
    ("source", "11. 出典と利用条件"),
)

_BOXES = (
    (20, 30, 150, "農薬"),
    (240, 30, 150, "適用表の行"),
    (240, 150, 150, "病害虫・雑草"),
    (470, 30, 170, "適用表の作物名"),
    (470, 150, 170, "判定"),
    (700, 30, 130, "CVO の概念"),
    (700, 150, 130, "Q&A の項目"),
)
_ARROWS = (
    (240, 55, 170, 55, 205, 47, "農薬"),
    (390, 55, 470, 55, 430, 47, "作物名"),
    (315, 80, 315, 150, 372, 120, "病害虫・雑草"),
    (555, 150, 555, 80, 604, 112, "適用表の作物名"),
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
        '<title id="model-title">データの構成。適用表の行は農薬・作物名・病害虫・雑草を指し、'
        "判定は適用表の作物名と判定する作物を指す。</title>"
        '<defs><marker id="tip" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">'
        '<path d="M0,0 L8,4 L0,8 z" fill="#5b6770"/></marker></defs>'
        + boxes
        + arrows
        + '<text x="604" y="130" text-anchor="middle" font-size="12" fill="#5b6770">判定する作物</text>'
        "</svg><figcaption>矢印は、どの項目がどの項目を指すかを表します。"
        "判定は、適用表の作物名と判定する作物の2つを指します。</figcaption></figure>"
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


def _findings(found: Findings | None) -> str:
    """元データを読む人が知っておくとよいこと。数は元データから数える。"""
    if found is None:
        return "<p>元データをすべて置いた環境で書き出すと、ここに数を表示します。</p>"
    items = []
    if found.duplicate_rows:
        items.append(
            f"<li>適用表 {found.rows:,} 行のうち、全部の列が同じ行が {found.duplicate_rows:,} 行あります。"
            "このデータでは1行にまとめています。</li>"
        )
    if found.unlisted_crop_names:
        names = "、".join(f"「{escape(name)}」" for name in found.unlisted_crop_names)
        items.append(
            f"<li>適用表にあって、作物名の一覧にない作物名が {len(found.unlisted_crop_names):,} 件あります"
            f"({names})。この作物名の行は {found.rows_with_unlisted_crop_name:,} 行で、"
            "作物名の文だけを持ちます。</li>"
        )
    if found.pest_names_with_two_numbers:
        names = "、".join(f"「{escape(name)}」" for name in found.pest_names_with_two_numbers)
        items.append(
            f"<li>病害虫・雑草の一覧で、同じ名前に番号が2つあるものが "
            f"{len(found.pest_names_with_two_numbers):,} 件あります({names})。"
            "病害虫・雑草の URI につなぐのは番号が1つに決まる名前の行で、この名前の行は名前の文だけを持ちます。</li>"
        )
    if not items:
        return "<p>この時点の元データでは、該当するものは 0 件です。</p>"
    return (
        "<p>元データを RDF にする過程で分かったことです。元データをそのまま使う人にも関係します。</p>"
        f"<ul>{''.join(items)}</ul>"
    )


def _updates(snapshot: str) -> str:
    return (
        "<ul>"
        "<li>作物名、農薬、病害虫・雑草の URI は、作物コード、登録番号、番号から作っています。"
        "元データの時点が変わっても、同じものは同じ URI で指せます。</li>"
        f"<li>データセットの URI とファイルの置き場所は、時点ごとに分けています(いまは {snapshot})。"
        "新しい時点を足しても、前の時点のファイルは残ります。</li>"
        "<li>新しい時点の元データを置くと、同じ処理で RDF とサイトを書き出せます。"
        "前の時点との違い(加わった農薬、なくなった農薬、行の出入り)を出す処理もあります。</li>"
        "<li>公開の前に、毎回、読み方のテスト、RDF の形の検査、サイト内のリンクの検査、"
        "表(CSV)とその定義の照合を行い、すべて通ったときだけ公開されます。</li>"
        "<li>通知や Q&amp;A が改められたときは、読み方の実装と、Q&amp;A の事例から作ったテストを直します。</li>"
        f'<li>誤りの報告や要望は、<a href="{REPOSITORY}/issues">GitHub の Issues</a> で受け付けます。</li>'
        "</ul>"
    )


def _tables(snapshot: str, uris: Uris, tables: list[TableSummary]) -> str:
    if not tables:
        return ""
    folder = f"data/csv/{snapshot}/"
    rows = [
        (
            f'<a href="{folder}{escape(t.name)}">{escape(t.name)}</a>',
            escape(t.title),
            f"{t.rows:,}",
            escape(t.note),
        )
        for t in tables
    ]
    query = (
        f"-- {EXAMPLE_CROP}が対象になる農薬を、どの作物名の行で見つかるかで分けて数える\n"
        "SELECT found_by_label, count(*) AS pesticides\n"
        f"FROM read_csv('{uris.base}{folder}crop_pesticides.csv')\n"
        f"WHERE crop_name = '{EXAMPLE_CROP}' AND covered\n"
        "GROUP BY found_by_label\n"
        "ORDER BY pesticides DESC;"
    )
    return (
        "<h3>表のファイル(CSV)</h3>"
        "<p>RDF と同じ内容を、表計算ソフトやデータ分析の道具でそのまま読める表にしています。"
        "文字コードは UTF-8 で、1行目は列の名前です。表の行は RDF から作っているので、内容は RDF と同じです。</p>"
        + table(("ファイル", "内容", "行の数", "説明"), rows)
        + f'<p>列の意味、型、行を区別する列、ほかの表を指す列は、<a href="{folder}{METADATA_FILE}">{METADATA_FILE}</a> に'
        "書いています(W3C の CSV on the Web の形式)。列ごとに、対応する RDF のプロパティと URI の形も書いています。"
        "書き出しのたびに、列の名前、行の重なり、ほかの表を指す値が実際にあることを検査しています。</p>"
        "<p>例えば DuckDB では、公開しているファイルをそのまま読んで集計できます。</p>"
        f"<pre><code>{escape(query)}</code></pre>"
    )


def _reading(label: str) -> str:
    if label == rules.BASIS_UNINTERPRETED:
        return "判断できない"
    return "対象" if label in COVERING_BASES else "対象外"


def about_page(
    uris: Uris,
    snapshot: str,
    facts: dict[str, Any],
    dumps: dict[str, int],
    labels: dict[str, str],
    findings: Findings | None = None,
    tables: list[TableSummary] | None = None,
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
        f'<a href="{path}.html">{EXAMPLE_CROP}のページ</a>で「対象」と表示される行と同じ内容です。</p>'
        if path
        else ""
    )
    body = (
        "<h1>データの説明</h1>"
        f"<p>農薬 {n['products']} 件の適用表 {n['applications']} 行と、"
        f"適用表の作物名ごとにどの作物が対象になるかの判定 {n['reaches']} 組を収録した Linked Open Data です"
        f"({snapshot} 時点)。</p>"
        f'<nav aria-label="このページの目次"><ul class="list">{contents}</ul></nav>'
        + heading["background"]
        + "<p>農薬は、国に登録された内容に従って使います。"
        "どの作物に使えるかは、農薬ごとの適用表に書かれています。"
        "適用表の作物名には、作物の名前のほかに、「野菜類」のような作物群(複数の作物をまとめた名前)や、"
        "「〜を除く」で一部の作物を除いた名前、栽培条件の付いた名前があります。</p>"
        "<p>適用表に作物群の名前が書かれていれば、その作物群に含まれる作物はすべて対象です。"
        "このため、ある作物に使える農薬を調べるには、その作物を含む作物群をすべて知り、"
        "「〜を除く」にその作物が入っているかを1つずつ確認する必要があります。"
        "適用表の作物名は文字で書かれているため、プログラムでこの作業を行うには、作物名の読み方を作り込む必要があります。</p>"
        "<p>作物名の読み方は、農林水産省の通知と、その "
        f'Q&amp;A(<a href="{QA_DOCUMENT}">PDF</a>)に書かれています。主なものは次のとおりです。</p><ul>'
        "<li>作物群の名前が書かれていれば、その作物群に含まれる作物が対象になる</li>"
        "<li>「〜を除く」と書かれた作物は、対象外になる</li>"
        "<li>同じ農薬の適用表に、作物そのものの名前の行と作物群の名前の行の両方があるときは、"
        "作物そのものの名前の行に従う</li>"
        "<li>品種名や別名が書かれていれば、その名前の作物だけが対象になる</li></ul>"
        "<p>このデータは、この読み方を作物名と作物のすべての組に当てはめた結果です。"
        "プログラムからは、ある作物が対象になる作物名を、判定の結果からそのまま取り出せます。</p>"
        + heading["model"]
        + _figure()
        + table(
            ("対象", "数", "内容", "一覧"),
            [
                (
                    "農薬",
                    n["products"],
                    "名称、登録番号、農薬の種類、用途、登録年月日",
                    '<a href="product/index.html">一覧</a>',
                ),
                (
                    "適用表の行",
                    n["applications"],
                    "作物名、病害虫・雑草、使用方法、希釈倍数、使用時期、使用回数など。農薬のページに載っています",
                    "",
                ),
                (
                    "適用表の作物名",
                    n["crop_items"],
                    "名前、作物コード、種類、上位の作物群、除かれる作物名、条件",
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
                    "対象かどうか、根拠の種類、作物名の広さ、根拠の Q&amp;A の項目。判定する作物のページに載っています",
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
                ("適用表の作物名", "crop/&lt;作物コード&gt;"),
                ("病害虫・雑草", "pest/&lt;番号&gt;"),
                ("農薬", "product/&lt;登録番号&gt;"),
                ("適用表の行", "product/&lt;登録番号&gt;#a-&lt;行の内容から作った12桁&gt;"),
                (
                    "作物名と作物の組の判定",
                    "crop/&lt;判定する作物の作物コード&gt;#reach-&lt;適用表の作物名の作物コード&gt;",
                ),
            ],
        )
        + "<p>作物名、農薬、病害虫・雑草の URI を開くと HTML のページが返ります。"
        "末尾に .ttl を付けると Turtle が、.jsonld を付けると JSON-LD が返ります。</p>"
        + example
        + heading["basis"]
        + f"<p>判定 {n['reaches']} 組を、根拠で分けた数です。</p>"
        + table(("根拠", "組の数", "作物は対象か"), basis_rows)
        + "<p>判定には「作物名の広さ」も付けています。0 は判定する作物そのもの、1 はすぐ上の作物群で、"
        "数が大きいほど広い作物群です。同じ農薬の適用表に複数の作物名の行があるときは、"
        "広さの小さい行に従います。</p>" + heading["links"] + f"<p>作物名のうち {n['links']} 件を、"
        f'<a href="{CVO_PAGE}">農作物語彙体系(CVO)</a>の概念に skos:closeMatch でつないでいます。'
        "つなぐのは、作物名が CVO の概念の日本語の優先ラベルと一致し、"
        "その名前をラベルに持つ概念がその1つだけの場合です。"
        f'対応表は <a href="{REPOSITORY}/blob/main/data/links/cvo.csv">cvo.csv</a> です。</p>'
        "<p>つないだ CVO の概念が示す、CVO の外のデータへも、作物名から rdfs:seeAlso でたどれます。"
        + "、".join(f"{name} へ {count:,} 件" for name, count in facts["outside"].items())
        + "です。こちらは CVO の対応をそのまま引いたもので、対応表は "
        f'<a href="{REPOSITORY}/blob/main/data/links/via_cvo.csv">via_cvo.csv</a> です。</p>'
        "<p>判定の根拠は、農林水産省の通知の Q&amp;A の項目を指します。"
        "作物名の分類(上位の作物群)は SKOS の skos:broader で表しています。</p>"
        + heading["query"]
        + f"<p>問い: 適用表にどの作物名が書かれていれば、{EXAMPLE_CROP}は対象になるか。</p>"
        + f"<pre><code>{escape(_query(EXAMPLE_CROP))}</code></pre>"
        + result
        + '<p><a href="query.html?example=0&amp;run=1">この問いを、ページの上で実行する</a>。'
        "「SPARQL で調べる」の画面が、crops.ttl、vocab.ttl、reach.nt.gz をブラウザの中の RDF ストアに読み込んで実行します。"
        f'ほかの例もこの画面で選べます(元のファイルは <a href="{REPOSITORY}/tree/main/queries">queries</a>)。</p>'
        + heading["files"]
        + "<h3>RDF のファイル</h3>"
        + table(("ファイル", "トリプル数"), dump_rows)
        + f'<p>形の定義は <a href="data/rdf/{snapshot}/shapes.ttl">shapes.ttl</a>(SHACL)です。'
        "データの全件が、この形に合っています。</p>"
        f"<p>ファイルごとの場所、種類、大きさ、ハッシュ値(SHA-256)と、クラスごとの項目の数、データの出どころ、"
        f'ほかのデータへのリンクの数は、<a href="dataset/{snapshot}.html">データセットのページ</a>に、'
        "DCAT、VoID、PROV の語彙で書いています。</p>"
        + "<p>適用表の行は、作物名ごとに分けたファイルでも取り出せます。"
        f"場所は data/rdf/{snapshot}/by-crop/&lt;作物コード&gt;.jsonld で、その作物名の行と、行が属する農薬が入っています。"
        "1つの作物に関係する行だけを読みたいプログラムは、判定で分かった作物名のファイルだけを読めば済みます。</p>"
        + _tables(snapshot, uris, tables or [])
        + heading["scope"]
        + "<ul>"
        f"<li>収穫前日数を数値にしたのは、使用時期の欄が「収穫N日前まで」「収穫前日まで」だけの {n['with_days']} 行です"
        f"(使用時期のある {n['with_usage_time']} 行のうち)。ほかの行は、使用時期の文だけを持ちます。</li>"
        "<li>判断できない作物名の判定は、「判断できない」として、対象の判定と分けています"
        f"(判定 {facts['basis'].get(rules.BASIS_UNINTERPRETED, 0):,} 組)。</li>"
        f"<li>作物名の一覧にない作物名を使う適用表の行が {n['without_crop_item']} 行あり、"
        "これらの行は作物名の文だけを持ちます。</li>"
        "<li>同じ農薬の適用表に、作物そのものの名前の行と作物群の名前の行の両方があるときの比べ方は、"
        "適用表全体で比べる読み方と、同じ病害虫・雑草の行どうしで比べる読み方の2通りが考えられます。"
        f'「<a href="{APP_URL}">{APP_TITLE}</a>」(アプリケーション)では、両方の結果を表示します。</li>'
        "<li>農薬について収録しているのは、登録番号、名前、種類、用途、登録日と適用表です。有効成分、剤型、登録者は範囲の外です。</li></ul>"
        + heading["findings"]
        + _findings(findings)
        + heading["updates"]
        + _updates(snapshot)
        + heading["source"]
        + f'<p>出典:「農薬登録情報提供システム」(農林水産省)(<a href="{SOURCE_SYSTEM}">{SOURCE_SYSTEM}</a>)'
        f'({snapshot} に利用)、<a href="{TERMS_URL}">公共データ利用規約(第1.0版)</a>。'
        "同システムの情報を tsutsuhiro が編集・加工して作成しました。"
        "農林水産省が作成・保証したものではありません。</p>"
        f'<p>このデータの利用条件は <a href="{LICENSE_URL}">CC BY 4.0</a> です。'
        f'リンク先の<a href="{CVO_PAGE}">農作物語彙体系(CVO)</a> ver.3.12 も CC BY 4.0 で公開されており、'
        "対応表には CVO の概念の URI と日本語の名前を収録しています。</p>"
        f'<p>データを書き出す処理とテストは <a href="{REPOSITORY}">{REPOSITORY}</a> にあります(MIT License)。'
        "新しい時点の元データを置けば、同じ処理でサイト全体を書き出せます。</p>"
    )
    return shell("データの説明", body, snapshot, current=ABOUT_FILE)
