"""「確かめたこと」のページ。数は、このページ群を書き出すときに測ったもの。"""

from html import escape

from noyaku.front_page import REPOSITORY
from noyaku.rdf import SOURCE_SYSTEM
from noyaku.site_checks import LinkCheck, ScreenCheck

FILE_NAME = "verify.html"


def _code(text: str) -> str:
    return f"<pre><code>{escape(text)}</code></pre>"


def verify_page(
    title: str,
    notice: str,
    snapshot: str,
    triples: int,
    links: LinkCheck | None,
    screen: ScreenCheck | None,
) -> str:
    link_text = (
        "<p>このページ群を書き出している途中です。</p>"
        if links is None
        else f"<p>このページを除く {links.pages:,} ページから出る内部リンク {links.links:,} 本"
        f"(うち、ページの中の項目を指すもの {links.with_anchor:,} 本)をすべてたどり、"
        f"切れているものは {len(links.broken):,} 本でした。"
        "切れたリンクが1本でもあれば、ページ群の書き出しは失敗します。</p>"
    )
    screen_text = (
        "<p>このページ群を書き出した環境では、この確認を行っていません。</p>"
        if screen is None
        else f"<p>製品と個別の作物の組を {screen.pairs:,} 組選び"
        "(半分は無作為、半分はその製品が登録を持つ作物から。乱数の種は固定)、"
        "画面の読み方を公開する JSON-LD に当てた結果と、規則をそのまま当てた結果を、"
        f"登録行ごとに比べました。関係する登録行は {screen.rows:,} 件で、"
        f"結果が違う組は {len(screen.different):,} 組でした。"
        "違う組が1組でもあれば、ページ群の書き出しは失敗します。</p>"
        "<p>全部の組を調べたものではありません。</p>"
    )
    tests = f"{REPOSITORY}/blob/main/tests"
    return (
        '<!DOCTYPE html><html lang="ja"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<title>確かめたこと - {title}</title><link rel="stylesheet" href="style.css"></head><body>'
        f'<nav><a href="index.html">{title}</a></nav>'
        "<h1>確かめたこと</h1>"
        f"<p>{snapshot} 時点のデータについて、何を、どう確かめたかをまとめます。"
        "どれも、下の手順で同じ結果を出せます。</p>"
        f'<p class="notice">{notice}</p>'
        "<h2>1. 読み方の規則が、通知の Q&amp;A の事例どおりに働くこと</h2>"
        "<p>通知の Q&amp;A(Q1〜Q13)に出てくる作物名と作物の組を、事例としてテストにしています。"
        "「登録名がその作物に及ぶか、根拠は何か」の事例と、"
        "「個別の登録と作物群の登録が重なったとき、どちらに従うか」の事例があります。"
        "優先の2つの読み(製品単位、病害虫単位)で結果が分かれる事例も含みます。</p>"
        f'<p><a href="{tests}/test_rules_qa.py">test_rules_qa.py</a>、'
        f'<a href="{tests}/test_rules.py">test_rules.py</a></p>'
        "<p>確かめているのは、Q&amp;A に書かれた事例と同じ結果になることです。"
        "Q&amp;A に書かれていない組み合わせについて、読み方が正しいことまでは確かめていません。</p>"
        "<h2>2. RDF の全件が、データの形に合うこと</h2>"
        f"<p>書き出した RDF の全体({triples:,} トリプルと、データの説明)を読み戻し、"
        f'<a href="data/rdf/{snapshot}/shapes.ttl">shapes.ttl</a>(SHACL)に当てています。'
        "作物項目、病害虫・雑草、製品、適用情報、登録の及び方の5種類について、"
        "持つべき項目、値の型、指す先の種類を見ます。</p>"
        + _code(f"uv run python -m noyaku.validate_rdf data/rdf/{snapshot}")
        + "<p>確かめているのは形です。元データの列をどの項目に写すかは、"
        f'<a href="{tests}/test_rdf.py">test_rdf.py</a> の事例で確かめています。'
        "全部の値を元データと1つずつ比べる検査は、行っていません。</p>"
        "<h2>3. ページの中のリンクが、実在するページと項目を指すこと</h2>"
        + link_text
        + "<h2>4. 登録の根拠を引く画面が、規則と同じ結果を返すこと</h2>"
        "<p>画面の読み方は JavaScript、規則の本体は Python で書いています。"
        "食い違うと画面が誤った結論を出すので、同じ組に両方を当てて比べています。</p>"
        + screen_text
        + f'<p>結論の出し方(「要確認」にする条件)は <a href="{tests}/test_lookup_screen.py">'
        "test_lookup_screen.py</a> で確かめています。</p>"
        "<h2>5. 同じ元データからは、同じ内容のファイルになること</h2>"
        "<p>RDF のファイルは、行を並べ替えてから書き出しています。"
        "同じ元データから2回書き出して、全部のファイルが1バイトも違わないことをテストで確かめています。"
        "リポジトリにある RDF は、次の手順で作り直して比べられます。</p>"
        + _code(
            f"uv run python -m noyaku.build_rdf data/source/{snapshot} data/rdf/{snapshot}\n"
            "git status --short data/rdf"
        )
        + "<h2>6. 外の語彙へのリンク</h2>"
        "<p>つなぐ条件(名前が相手の概念1つの優先ラベルと同じで、ほかの概念の名前と重ならない)は"
        f'<a href="{tests}/test_links.py">test_links.py</a> で確かめています。'
        "つないだ組は、相手の語彙の注記(科の名前など)と並べて全部を読みました。"
        "この読み通しで、同じ名前の別のもの(パパイヤ)が1組見つかり、条件を厳しくしています。</p>"
        "<h2>確かめていないこと</h2><ul>"
        "<li>読み方の規則が、Q&amp;A にない組み合わせでも正しいこと</li>"
        "<li>「解釈未確定」とした作物名の、本当の読み方</li>"
        "<li>元データそのものの正しさ</li>"
        "<li>外の語彙の概念と、登録に使う作物名の範囲が同じであること(そのため skos:closeMatch にしています)</li>"
        "</ul>"
        "<h2>全部のテストを動かす</h2>"
        + _code("uv sync\nuv run pytest\nuv run ruff check .")
        + f'<footer>出典:「農薬登録情報提供システム」(農林水産省)(<a href="{SOURCE_SYSTEM}">{SOURCE_SYSTEM}</a>)'
        f'を加工して作成。{snapshot} 時点。<a href="{REPOSITORY}">{REPOSITORY}</a></footer></body></html>'
    )
