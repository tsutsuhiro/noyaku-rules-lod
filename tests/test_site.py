from pathlib import Path

import pytest
from rdflib import RDF, Graph
from rdflib.namespace import VOID

from noyaku.phrases import plain
from noyaku.rdf import Uris, application_id
from noyaku.site import build_site
from noyaku.site_checks import check_links
from tests.test_build_rdf import BASE, COLUMNS, ROWS, source_dir

U = Uris(BASE)
V = U.vocab
VEGETABLES = "200000000000000000"
EGGPLANT = "200100000000010000"


def page_text(path: Path) -> str:
    """書き出したページを、折り返しの印を除いて読む。"""
    return plain(path.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def site(tmp_path_factory: pytest.TempPathFactory) -> Path:
    tmp_path = tmp_path_factory.mktemp("site")
    out = tmp_path / "out"
    counts = build_site(source_dir(tmp_path), out, BASE)
    assert counts == {"vocab": 1, "crop": 2, "pest": 1, "product": 1, "dataset": 1}
    return out


def test_every_document_has_html_turtle_and_json_ld(site: Path) -> None:
    for name in (f"crop/{EGGPLANT}", "pest/00010001", "product/100", "vocab", "dataset/2026-12-26"):
        for extension in (".html", ".ttl", ".jsonld"):
            assert (site / (name + extension)).exists(), name + extension


def test_turtle_and_json_ld_of_a_document_hold_the_same_triples(site: Path) -> None:
    turtle = Graph().parse(site / "product/100.ttl", format="turtle")
    json_ld = Graph().parse(site / "product/100.jsonld", format="json-ld")
    assert len(turtle) > 0
    assert set(turtle) == set(json_ld)


def test_product_document_holds_its_applications_as_items(site: Path) -> None:
    graph = Graph().parse(site / "product/100.ttl", format="turtle")
    row = dict(zip(COLUMNS, ROWS[0], strict=True))
    node = U.application(application_id(row))
    assert (node, RDF.type, V.Application) in graph
    assert len(set(graph.subjects(RDF.type, V.Application))) == 2
    fragment = str(node).split("#")[1]
    assert f'id="{fragment}"' in page_text(site / "product/100.html")


def test_crop_document_holds_the_names_that_reach_it(site: Path) -> None:
    graph = Graph().parse(site / f"crop/{EGGPLANT}.ttl", format="turtle")
    assert (U.reach(VEGETABLES, EGGPLANT), V.registeredAs, U.crop(VEGETABLES)) in graph
    html = page_text(site / f"crop/{EGGPLANT}.html")
    assert f'id="reach-{VEGETABLES}"' in html
    assert "この作物を含む作物群" in html


def test_registered_name_page_lists_the_crops_and_products_it_concerns(site: Path) -> None:
    html = page_text(site / f"crop/{VEGETABLES}.html")
    assert f'href="../crop/{EGGPLANT}.html#reach-{VEGETABLES}"' in html
    assert 'href="../product/100.html"' in html
    assert "しけん乳剤(100)" in html


def test_every_page_carries_the_notice_and_the_source(site: Path) -> None:
    pages = [p for p in site.rglob("*.html") if p.name not in ("index.html", "en.html")]
    assert pages
    for page in pages:
        text = page_text(page)
        assert "農林水産省が作成・保証したものではありません" in text, page
        assert "を加工して作成" in text, page


def test_every_internal_link_points_to_a_file_and_anchor_that_exist(site: Path) -> None:
    result = check_links(site)
    assert result.broken == []
    assert result.links > 20
    assert result.with_anchor > 0


def test_site_has_no_verification_page_but_still_checks_itself(site: Path) -> None:
    assert not (site / "verify.html").exists()
    for name in ("index.html", "about.html", "usage.html", "query.html", "en.html"):
        assert "verify.html" not in page_text(site / name), name


def test_notice_is_on_the_front_page_only(site: Path) -> None:
    assert 'class="notice"' in page_text(site / "index.html")
    for name in ("about.html", "usage.html", "query.html", f"crop/{EGGPLANT}.html"):
        assert 'class="notice"' not in page_text(site / name), name


def test_ways_to_use_are_on_their_own_page(site: Path) -> None:
    front = page_text(site / "index.html")
    assert "<h2>使い方</h2>" not in front
    assert 'href="usage.html"' in front
    html = page_text(site / "usage.html")
    assert '<a href="usage.html" aria-current="page">使い方</a>' in html
    for target in (
        "crop/index.html",
        "https://tsutsuhiro.github.io/noyaku-check/",
        "about.html#files",
        "about.html#query",
    ):
        assert f'href="{target}"' in html, target


def test_listing_has_a_filter_and_marks_where_you_are(site: Path) -> None:
    html = page_text(site / "product/index.html")
    assert 'id="filter"' in html
    assert '<a href="../product/index.html" aria-current="page">農薬の一覧</a>' in html
    assert 'href="../product/100.html"' in html


def test_link_to_an_item_on_the_same_page_is_checked(tmp_path: Path) -> None:
    (tmp_path / "a.html").write_text('<a href="#here">x</a><p id="here">y</p>', encoding="utf-8")
    assert check_links(tmp_path).broken == []
    (tmp_path / "b.html").write_text('<a href="#nowhere">x</a>', encoding="utf-8")
    assert check_links(tmp_path).broken == ["b.html: #nowhere"]


def test_build_fails_when_a_page_has_a_broken_link(tmp_path: Path) -> None:
    out = tmp_path / "out"
    build_site(source_dir(tmp_path), out, BASE)
    (out / "pest" / "00010001.html").unlink()
    assert check_links(out).broken


def test_english_page_states_the_same_counts_and_the_notice(site: Path) -> None:
    html = page_text(site / "en.html")
    assert '<html lang="en">' in html
    assert "<td>Products</td><td>1</td>" in html
    assert "It is not made or endorsed by MAFF" in html
    assert "Always check the product label before use" in html
    assert 'href="en.html"' in page_text(site / "index.html")


def test_crop_page_links_out_to_the_crop_vocabulary(site: Path) -> None:
    html = page_text(site / f"crop/{EGGPLANT}.html")
    assert 'href="http://cavoc.org/cvo/ns/3/C1"' in html
    assert "農作物語彙体系(CVO)の「ナス」" in html
    turtle = (site / f"crop/{EGGPLANT}.ttl").read_text(encoding="utf-8")
    assert "skos:closeMatch <http://cavoc.org/cvo/ns/3/C1>" in turtle


def test_front_page_is_short_and_leads_to_the_ways_in(site: Path) -> None:
    html = page_text(site / "index.html")
    assert '<form class="lookup" action="crop/index.html"' in html
    assert 'name="q"' in html
    assert 'href="about.html"' in html
    assert "農林水産省が作成・保証したものではありません" in html
    assert "CC BY 4.0" in html


def test_front_page_shows_the_judgments_of_one_crop(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("noyaku.front_page.EXAMPLE_CROP", "なす")
    out = tmp_path / "out"
    build_site(source_dir(tmp_path), out, BASE)
    html = page_text(out / "index.html")
    assert "<td>野菜類</td></tr>" in html
    assert "<th>根拠</th>" not in html
    assert (
        html.index("解決したい課題")
        < html.index("このデータが解決すること")
        < html.index("例: なす")
    )
    assert f'href="crop/{EGGPLANT}.html"' in html


def test_about_page_explains_the_data_with_counts_a_figure_and_a_query(site: Path) -> None:
    html = page_text(site / "about.html")
    assert "<td>適用表の作物名</td><td>2</td>" in html
    assert "<td>適用表の行</td><td>2</td>" in html
    assert "<td>この作物を含む作物群</td><td>1</td><td>対象</td>" in html
    assert "<svg" in html
    assert "SELECT ?registeredName" in html
    assert '<a href="about.html" aria-current="page">データの説明</a>' in html


def test_resource_page_has_a_trail_back_to_its_listing_and_group(site: Path) -> None:
    html = page_text(site / f"crop/{EGGPLANT}.html")
    start = html.index('<nav class="trail"')
    trail = html[start : html.index("</nav>", start)]
    assert 'href="../index.html"' in trail
    assert 'href="../crop/index.html"' in trail
    assert f'href="../crop/{VEGETABLES}.html"' in trail


def test_listing_can_be_opened_already_filtered(site: Path) -> None:
    html = page_text(site / "crop/index.html")
    assert "URLSearchParams" in html


def test_dataset_page_and_dataset_file_state_the_same_triple_count(site: Path) -> None:
    file = Graph().parse(site / "data/rdf/2026-12-26/dataset.ttl", format="turtle")
    page = Graph().parse(site / "dataset/2026-12-26.ttl", format="turtle")
    assert set(file.objects(None, VOID.triples)) == set(page.objects(None, VOID.triples))
    assert set(file.objects(None, VOID.dataDump)) == set(page.objects(None, VOID.dataDump))


def test_dumps_are_served_from_the_place_the_description_names(site: Path) -> None:
    description = (site / "dataset/2026-12-26.ttl").read_text(encoding="utf-8")
    for name in ("crops.ttl", "applications.nt.gz", "reach.nt.gz"):
        assert f"{BASE}data/rdf/2026-12-26/{name}" in description
        assert (site / "data/rdf/2026-12-26" / name).exists()


def test_crop_page_says_in_the_reader_s_words_whether_the_crop_is_covered(site: Path) -> None:
    html = page_text(site / f"crop/{EGGPLANT}.html")
    assert "<th>なすは対象か</th>" in html
    assert '<span class="badge yes">対象</span>' in html
    assert "適用表に下の作物名が書かれているとき" in html


def test_front_page_plays_the_introduction_video(site: Path) -> None:
    html = page_text(site / "index.html")
    assert '<video controls preload="metadata" poster="intro.jpg"' in html
    assert '<source src="intro.mp4" type="video/mp4">' in html
    assert (site / "intro.mp4").stat().st_size > 100_000
    assert (site / "intro.jpg").exists()
    assert html.index("<video") < html.index("解決したい課題")


def test_about_page_tells_findings_update_policy_and_outside_links(site: Path) -> None:
    html = page_text(site / "about.html")
    for anchor in ("findings", "updates", "links"):
        assert f'<h2 id="{anchor}">' in html, anchor
    assert "この時点の元データでは、該当するものは 0 件です" in html
    assert 'href="data/csv/2026-12-26/judgments.csv"' in html
    assert 'href="query.html?example=0&amp;run=1"' in html


def test_judgments_are_also_offered_as_a_plain_table(site: Path) -> None:
    folder = site / "data/csv/2026-12-26"
    lines = (folder / "judgments.csv").read_text(encoding="utf-8").splitlines()
    assert lines[0].startswith("target_crop_code,target_crop_name,registered_crop_code,")
    assert (
        f"{EGGPLANT},なす,{VEGETABLES},野菜類,対象,true,group,この作物を含む作物群,1,false,principle"
        in lines
    )
    assert (folder / "csv-metadata.json").exists()
    assert (folder / "crop_pesticides.csv").exists()


def test_front_page_states_the_problem_in_numbers_when_they_are_given() -> None:
    from noyaku.front_page import problem_in_numbers

    text = problem_in_numbers(
        {
            "crop": "ブロッコリー",
            "crop_pesticides": 567,
            "crop_pesticides_by_own_name": 313,
            "pairs": 180690,
            "pairs_by_own_name": 25967,
        }
    )
    assert "567 件のうち 254 件(45%)" in text
    assert "180,690 のうち、作物の名前の行があるのは 14%" in text
    assert problem_in_numbers(None) == ""


def test_front_page_states_the_problem_of_the_data_in_numbers() -> None:
    from noyaku.front_page import data_problem, problem_in_numbers

    pairs = {
        "crop": "ブロッコリー",
        "crop_pesticides": 567,
        "crop_pesticides_by_own_name": 313,
        "pairs": 180690,
        "pairs_by_own_name": 25967,
        "crops": 574,
        "crop_names": 1560,
        "names_covering_median": 52,
        "crops_with_pesticides": 571,
        "crops_without_own_name_row": ["ゆず", "レモン"] + ["x"] * 78,
        "crops_mostly_under_group_names": 390,
        "rows": 100272,
        "judgments": 34311,
        "names_covering": 45,
        "names_covering_max": 87,
        "pairs_with_both_rows": 1813,
        "pairs_readings_differ": 1489,
        "names_by_kind": {"基本の個別作物": 574, "基本の作物群": 82, "除外付き": 349},
        "judgments_by_result": {"covering": 28958, "excluded": 1901, "undecided": 3452},
    }
    numbers = problem_in_numbers(pairs)
    assert "571 件のうち 390 件" in numbers
    assert "ゆずやレモンのように、作物の名前の行が1つもない作物も 80 件" in numbers
    text = data_problem(pairs)
    assert "<h3>データの課題</h3>" in text
    assert "残りの 986 件は、読み方が要る名前" in text
    assert "中央値で 52 件" in text
    assert "<h3>データの課題</h3>" in data_problem(None)
    assert "行は 100,272、作物名は 1,560 通り" in text
    assert "<td>一部の作物を除いた名前</td><td>349</td>" in text
    assert "895,440 通り" in text
    assert "多い作物では 87 件" in text
    assert "1,813 あります。そのうち 1,489 組" in text


def test_front_page_states_what_the_data_changes_in_numbers() -> None:
    from noyaku.front_page import _solved_in_numbers

    pairs = {
        "crop": "ブロッコリー",
        "crop_pesticides": 567,
        "crop_pesticides_by_own_name": 313,
        "pairs": 180690,
        "pairs_by_own_name": 25967,
        "crops": 574,
        "crop_names": 1560,
        "judgments": 34311,
        "names_covering": 45,
        "pairs_with_both_rows": 1813,
        "judgments_by_result": {"covering": 28958, "excluded": 1901, "undecided": 3452},
    }
    text = _solved_in_numbers(pairs)
    assert "895,440 通りのうち、関係のある 34,311 組" in text
    assert "対象が 28,958 組、対象外が 1,901 組、判断できないが 3,452 組" in text
    assert "25,967 です。このデータの判定を使うと 180,690 組になり、7.0 倍" in text
    assert "ブロッコリーでは 313 件が 567 件になります" in text
    assert _solved_in_numbers(None) == ""


def test_front_page_plays_a_video_in_the_section_on_the_problem_of_the_data(site: Path) -> None:
    html = page_text(site / "index.html")
    section = html[html.index("<h3>データの課題") : html.index("<h2>このデータが解決すること")]
    assert '<video controls preload="metadata" poster="data_problem.jpg"' in section
    assert '<source src="data_problem.mp4" type="video/mp4">' in section
    assert "20秒、音声なし" in section
    assert (site / "data_problem.mp4").stat().st_size > 100_000
    assert (site / "data_problem.jpg").exists()


def test_front_page_has_the_shared_problem_then_the_problem_of_the_data(site: Path) -> None:
    html = page_text(site / "index.html")
    assert (
        html.index("<h2>解決したい課題")
        < html.index("<h3>データの課題")
        < html.index("<h2>このデータが解決すること")
    )


def test_about_page_lists_the_tables_with_their_columns_defined(site: Path) -> None:
    html = page_text(site / "about.html")
    assert 'href="data/csv/2026-12-26/crop_pesticides.csv"' in html
    assert 'href="data/csv/2026-12-26/csv-metadata.json"' in html
    assert "<td>作物と農薬の組</td><td>1</td>" in html
    assert "read_csv(" in html
    assert "DCAT" in html and "VoID" in html and "PROV" in html


def test_front_page_describes_the_dataset_for_search_engines(site: Path) -> None:
    import json
    import re

    html = page_text(site / "index.html")
    found = re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
    assert found is not None
    described = json.loads(found.group(1))
    assert described["@type"] == "Dataset"
    assert described["license"] == "https://creativecommons.org/licenses/by/4.0/"
    assert described["isBasedOn"] == "https://pesticide.maff.go.jp/"
    urls = [item["contentUrl"] for item in described["distribution"]]
    assert BASE + "data/rdf/2026-12-26/reach.nt.gz" in urls
    assert BASE + "data/csv/2026-12-26/judgments.csv" in urls


def test_rows_are_also_published_in_one_file_per_crop_name(site: Path) -> None:
    import json

    folder = site / "data/rdf/2026-12-26/by-crop"
    document = json.loads((folder / f"{VEGETABLES}.jsonld").read_text(encoding="utf-8"))
    nodes = document["@graph"]
    rows = [node for node in nodes if node["@type"] == "nrl:Application"]
    assert len(rows) == 1
    assert rows[0]["nrl:crop"]["@id"] == BASE + "crop/" + VEGETABLES
    products = [node for node in nodes if node["@type"] == "nrl:Product"]
    assert [node["nrl:registrationNumber"] for node in products] == [{"@value": "100"}]
    assert (folder / f"{EGGPLANT}.jsonld").exists()
    info = json.loads((site / "index/site.json").read_text(encoding="utf-8"))
    assert info["byCrop"] == "data/rdf/2026-12-26/by-crop/"
    names = json.loads((site / "index/row_files.json").read_text(encoding="utf-8"))
    assert names == sorted([EGGPLANT, VEGETABLES])
    assert "by-crop" in page_text(site / "about.html")


def test_lookup_screen_lives_on_another_site_and_every_page_links_to_it(site: Path) -> None:
    assert not (site / "check.html").exists()
    for name in ("index.html", "usage.html", "query.html", f"crop/{EGGPLANT}.html"):
        html = page_text(site / name)
        assert 'href="https://tsutsuhiro.github.io/noyaku-check/"' in html, name
        assert "check.html" not in html, name


def test_english_page_lists_the_tables_and_the_query_page(site: Path) -> None:
    html = page_text(site / "en.html")
    assert "crop_pesticides.csv" in html
    assert "csv-metadata.json" in html
    assert 'href="query.html"' in html
    assert "by-crop/" in html


def test_japanese_pages_break_lines_only_between_phrases(site: Path) -> None:
    html = (site / "index.html").read_text(encoding="utf-8")
    assert "<wbr>" in html
    assert "word-break: keep-all" in (site / "style.css").read_text(encoding="utf-8")
    assert "<wbr>" in (site / "query.html").read_text(encoding="utf-8")
    assert "<wbr>" not in (site / "en.html").read_text(encoding="utf-8")
