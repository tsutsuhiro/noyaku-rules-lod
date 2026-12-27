"""「確かめたこと」のページ。数は、サイトを書き出すときに測ったもの。"""

from html import escape

from noyaku.front_page import REPOSITORY
from noyaku.layout import shell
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
        "<p>サイトを書き出している途中です。</p>"
        if links is None
        else f"<p>このページを除く {links.pages:,} ページから出る内部リンク {links.links:,} 本"
        f"(うち、ページ内の項目を指すもの {links.with_anchor:,} 本)をすべてたどり、"
        f"切れていたのは {len(links.broken):,} 本でした。"
        "リンクが1本でも切れていれば、サイトの書き出しは失敗します。</p>"
    )
    screen_text = (
        "<p>このサイトを書き出した環境では、この確認を行っていません。</p>"
        if screen is None
        else f"<p>製品と個別の作物の組を {screen.pairs:,} 組選びました"
        "(半分は無作為に、半分はその製品の適用表に作物名として出てくる作物から。乱数の種は固定)。"
        f"適用表の行ごとに両者の結果を比べました。対象になった行は {screen.rows:,} 行で、"
        f"結果が違った組は {len(screen.different):,} 組でした。"
        "違う組が1組でもあれば、サイトの書き出しは失敗します。"
        "調べたのは選んだ組だけで、全部の組ではありません。</p>"
    )
    tests = f"{REPOSITORY}/blob/main/tests"
    body = (
        "<h1>確かめたこと</h1>"
        f"<p>{snapshot} 時点のデータについて、何をどう確かめたかと、その結果をまとめます。"
        "どの確認も、下に示すコマンドで再現できます。</p>"
        f'<p class="notice">{notice}</p>'
        "<h2>1. 読み方のプログラムと、通知の Q&amp;A の事例</h2>"
        "<p>通知の Q&amp;A(Q1〜Q13)に出てくる作物名と作物の組を、テストの事例にしています。"
        "事例は2種類あります。1つは、ある作物名の登録をある作物に使えるかと、その根拠を確かめるものです。"
        "もう1つは、作物そのものへの登録と作物群への登録が重なったときに、どちらの内容に従うかを確かめるものです。"
        "重なりを適用表全体で比べるか、病害虫・雑草ごとに比べるかで結果が分かれる事例も含みます。"
        "Q&amp;A にない組み合わせでプログラムが正しく働くかは、確かめていません。</p>"
        f'<p>テスト: <a href="{tests}/test_rules_qa.py">test_rules_qa.py</a>、'
        f'<a href="{tests}/test_rules.py">test_rules.py</a></p>'
        "<h2>2. RDF の形(SHACL)</h2>"
        f"<p>書き出した RDF の全体({triples:,} トリプルと、データの説明)を読み込み、"
        f'<a href="data/rdf/{snapshot}/shapes.ttl">shapes.ttl</a>(SHACL)で検査しています。'
        "作物名、病害虫・雑草、製品、適用表の行、判定の5種類について、"
        f"必要な項目、値の型、参照先の種類を検査します。{snapshot} 時点のデータは、全件が適合しています。</p>"
        + _code(f"uv run python -m noyaku.validate_rdf data/rdf/{snapshot}")
        + "<p>SHACL で検査するのは形です。元データの列を RDF のどの項目に写すかは、"
        f'<a href="{tests}/test_rdf.py">test_rdf.py</a> の事例で確かめています。'
        "全部の値を元データと1つずつ照らし合わせる検査はしていません。</p>"
        "<h2>3. サイト内のリンク</h2>"
        + link_text
        + "<h2>4. 「使えるか調べる」画面と読み方のプログラムの一致</h2>"
        "<p>画面は JavaScript で、データを書き出す読み方のプログラムは Python で書いています。"
        "両者が食い違うと画面が誤った結論を出すため、同じ組を両方で判定し、結果を比べています。</p>"
        + screen_text
        + f'<p>「ラベルでの確認が必要です」と表示する条件は <a href="{tests}/test_lookup_screen.py">'
        "test_lookup_screen.py</a> で確かめています。</p>"
        "<p>3 と 4 の確認はサイトを書き出すたびに行い、このページの数はその結果です。</p>"
        + _code(f"uv run python -m noyaku.site data/source/{snapshot} <書き出し先>")
        + "<h2>5. 同じ元データから同じファイルを書き出せること</h2>"
        "<p>RDF の行は並べ替えてから書き出しています。"
        "同じ元データから2回書き出し、すべてのファイルが1バイトも違わないことをテストで確かめています。"
        "リポジトリの RDF は、次のコマンドで作り直して比べられます。</p>"
        + _code(
            f"uv run python -m noyaku.build_rdf data/source/{snapshot} data/rdf/{snapshot}\n"
            "git status --short data/rdf"
        )
        + "<h2>6. 農作物語彙体系へのリンク</h2>"
        "<p>作物名を CVO の概念につなぐ条件(作物名が CVO の概念1つの優先ラベルと一致し、"
        "ほかの概念のラベルとは一致しない)は、"
        f'<a href="{tests}/test_links.py">test_links.py</a> で確かめています。'
        "つないだ組はすべて、CVO の注記(科の名前など)と並べて確認しています。"
        "その際、同じ名前で別のものを指す組(パパイヤ)が1組見つかったため、条件を厳しくしました。"
        "CVO の概念と登録の作物名で範囲が同じかは確かめていないため、"
        "skos:exactMatch ではなく skos:closeMatch を使っています。</p>"
        "<h2>確かめていないこと</h2><ul>"
        "<li>元データそのものの正しさ</li>"
        "<li>読み方を決められない作物名の、正しい読み方</li>"
        "</ul>"
        "<h2>テストの実行</h2>"
        + _code("uv sync\nuv run pytest\nuv run ruff check .")
        + f'<p>処理とテスト: <a href="{REPOSITORY}">{REPOSITORY}</a></p>'
    )
    return shell("確かめたこと", body, snapshot, current=FILE_NAME)
