"""「使い方」のページ。画面で調べる方法と、データを取り出す方法を順に示す。"""

from html import escape

from noyaku.front_page import ABOUT_FILE, EXAMPLE_CROP, EXAMPLE_LOOKUP, REPOSITORY, crop_uris
from noyaku.layout import shell
from noyaku.rdf import Uris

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
        "<h2>1. 作物から調べる</h2>"
        '<p><a href="crop/index.html">作物名の一覧</a>で、名前を入れて絞り込み、作物を選びます。'
        "作物のページには、その作物に関係する作物名が並びます。"
        "それぞれの作物名について、その登録をこの作物に使えるかと、根拠が分かります。</p>"
        + crop_example
        + "<h2>2. 製品と作物から調べる</h2>"
        '<p>「<a href="check.html">使えるか調べる</a>」で製品と作物を選ぶと、'
        "その製品の適用表から作物に関係する行を取り出し、行ごとに使えるかを示します。"
        "使用日と収穫日を入れると、収穫前日数と比べます。</p>"
        + lookup_example
        + "<p>結果の最初に、次のどれかが表示されます。</p><ul>"
        "<li>この作物に使える登録があります。</li>"
        "<li>ラベルでの確認が必要です。(読み方を決められない行がある場合や、"
        "除外や条件の付いた作物名の行に従う場合など)</li>"
        "<li>この作物に使える登録は見つかりませんでした。</li></ul>"
        "<h2>3. URI を開く</h2>"
        "<p>作物名、製品、病害虫・雑草には、それぞれ URI があります。"
        "URI を開くと HTML のページが返ります。末尾に .ttl を付けると Turtle が、"
        ".jsonld を付けると JSON-LD が返ります。</p>"
        + formats
        + f'<p>URI の形は「<a href="{ABOUT_FILE}#uri">データの説明</a>」にあります。</p>'
        "<h2>4. まとめてダウンロードする</h2>"
        "<p>全件を、Turtle と N-Triples のファイルでダウンロードできます。"
        f'ファイルの一覧は「<a href="{ABOUT_FILE}#files">データの説明</a>」にあります。</p>'
        "<h2>5. SPARQL で問い合わせる</h2>"
        "<p>ダウンロードしたファイルを RDF ストアに読み込むと、SPARQL で問い合わせできます。"
        f'問いとクエリの例は「<a href="{ABOUT_FILE}#query">データの説明</a>」に、'
        f'ほかの例は <a href="{REPOSITORY}/tree/main/queries">queries</a> にあります。</p>'
    )
    return shell("使い方", body, snapshot, current=FILE_NAME)
