"""「使い方」のページ。画面で調べる方法と、データを取り出す方法を順に示す。"""

from html import escape

from noyaku.front_page import ABOUT_FILE, EXAMPLE_CROP, EXAMPLE_LOOKUP, crop_uris
from noyaku.layout import shell
from noyaku.rdf import REPOSITORY, Uris

FILE_NAME = "usage.html"


def usage_page(uris: Uris, snapshot: str, labels: dict[str, str]) -> str:
    crops = crop_uris(uris, labels)
    crop = crops.get(EXAMPLE_CROP, "")
    path = crop[len(uris.base) :]
    crop_example = f'<p>例: <a href="{path}.html">{EXAMPLE_CROP}のページ</a></p>' if crop else ""
    formats = (
        f"<p>例えば{EXAMPLE_CROP}は、"
        f'<a href="{path}.html">HTML</a>、<a href="{path}.ttl">Turtle</a>、'
        f'<a href="{path}.jsonld">JSON-LD</a> で開けます。</p>'
        if crop
        else ""
    )
    number, name = EXAMPLE_LOOKUP
    product = labels.get(uris.base + f"product/{number}")
    lookup_example = (
        f'<p>例: <a href="check.html?product={number}&amp;crop={escape(name)}">'
        f"{escape(product)}(登録番号 {number})と{name}</a></p>"
        if product and name in crops
        else ""
    )
    body = (
        "<h1>使い方</h1>"
        "<p>このサイトのデータは、画面で調べることも、URI やファイルから取り出すこともできます。</p>"
        "<h2>1. 作物名の一覧から調べる</h2>"
        '<p>「<a href="crop/index.html">作物名の一覧</a>」で名前を入れて絞り込み、作物を選びます。'
        "作物のページには、適用表の作物名が並びます。"
        "それぞれの作物名について、その作物が対象か対象外かと、その根拠が分かります。</p>"
        + crop_example
        + "<h2>2. 農薬と作物から調べる</h2>"
        '<p>「<a href="check.html">農薬と作物から調べる</a>」で農薬と作物を選ぶと、'
        "その農薬の適用表から、その作物に関係する行を取り出して表示します。"
        "使用日と収穫日を入れると、適用表の収穫前日数(収穫の何日前まで使えるか)と比べます。</p>"
        + lookup_example
        + "<p>結果の最初に、次のどれかが表示されます。</p><ul>"
        "<li>この作物は、この農薬の対象です。</li>"
        "<li>農薬のラベルで確認してください。(判断できない行がある場合や、"
        "条件の付いた作物名の行に従う場合など)</li>"
        "<li>この作物を対象にした行は見つかりませんでした。</li></ul>"
        "<h2>3. URI を開く</h2>"
        "<p>作物名、農薬、病害虫・雑草には、それぞれ URI(そのデータを指すアドレス)があります。"
        "URI を開くと HTML のページが表示されます。末尾に .ttl を付けると Turtle、"
        ".jsonld を付けると JSON-LD という、プログラム向けの形式で取り出せます。</p>"
        + formats
        + f'<p>URI の形は「<a href="{ABOUT_FILE}#uri">データの説明</a>」にあります。</p>'
        "<h2>4. まとめてダウンロードする</h2>"
        "<p>全件を、Turtle と N-Triples のファイルでダウンロードできます。"
        "同じ内容の表(CSV)もあり、表計算ソフトやデータ分析の道具でそのまま読めます。"
        f'ファイルの一覧は「<a href="{ABOUT_FILE}#files">データの説明</a>」にあります。</p>'
        "<h2>5. SPARQL で問い合わせる</h2>"
        '<p>「<a href="query.html">SPARQL で調べる</a>」の画面では、SPARQL(RDF 用の問い合わせ言語)の例を選んで、'
        "ページの上でそのまま実行できます。ファイルを手元に用意する必要はありません。"
        "適用表の全行を読むクエリは、ファイルをダウンロードして、手元の RDF ストアで実行してください"
        f'(例は <a href="{REPOSITORY}/tree/main/queries">queries</a>、説明は「<a href="{ABOUT_FILE}#query">データの説明</a>」)。</p>'
    )
    return shell("使い方", body, snapshot, current=FILE_NAME)
