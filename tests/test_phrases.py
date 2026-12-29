from noyaku.phrases import keep_whole, phrase_html, plain


def test_a_sentence_breaks_only_between_phrases() -> None:
    html = phrase_html("<p>農林水産省の情報をもとに、公開しています。</p>")
    assert html == "<p>農林水産省の<wbr>情報を<wbr>もとに、<wbr>公開しています。</p>"


def test_text_comes_back_unchanged_when_the_marks_are_removed() -> None:
    source = '<p class="lead">農薬 <a href="a.html">野菜類</a>を&amp;調べやすくしたデータです。</p>'
    assert plain(phrase_html(source)) == source


def test_tags_scripts_and_code_are_left_alone() -> None:
    source = (
        '<a title="作物の名前で調べると見落とします">x</a>'
        "<script>const s = '作物の名前で調べると見落とします';</script>"
        "<pre>作物の名前で調べると見落とします</pre>"
        "<title>作物の名前で調べると見落とします</title>"
    )
    assert phrase_html(source) == source


def test_a_number_stays_with_its_counter() -> None:
    assert "3,736\u00a0件に" in phrase_html("<p>登録されている農薬 3,736 件について</p>")


def test_no_break_next_to_a_bracket() -> None:
    html = phrase_html(
        "<p>野菜類(なすを除く)と、この作物を含む作物群(この作物は除かれていない)</p>"
    )
    assert "<wbr>)" not in html
    assert "(<wbr>" not in html


def test_a_registered_name_is_kept_whole() -> None:
    assert "はつかだい<wbr>こん" in phrase_html(
        "<p>はつかだいこんが対象になる作物名と、対象外の作物名</p>"
    )
    keep_whole(["はつかだいこん", "ブロッコリー"])
    try:
        html = phrase_html("<p>はつかだいこんが対象になる作物名と、対象外の作物名</p>")
        assert html.startswith("<p>はつかだいこんが<wbr>")
    finally:
        keep_whole([])


def test_text_without_japanese_is_left_alone() -> None:
    assert phrase_html("<p>Linked Open Data 2026-12-26</p>") == "<p>Linked Open Data 2026-12-26</p>"


def test_a_particle_stays_with_the_word_before_it() -> None:
    html = phrase_html("<p>対応表は cvo.csv です。254 件(45%)は、適用表に書かれています。</p>")
    assert "cvo.csv\u00a0です。" in html
    assert "(45%)\u2060は、" in html


def test_a_drawing_is_left_alone() -> None:
    source = "<svg><text>農林水産省の情報をもとに公開しています</text></svg>"
    assert phrase_html(source) == source


def test_a_particle_after_a_link_stays_with_the_link() -> None:
    assert (
        phrase_html('<a href="cvo.csv">cvo.csv</a> です。')
        == '<a href="cvo.csv">cvo.csv</a>\u00a0です。'
    )
