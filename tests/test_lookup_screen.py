"""画面が使う読み方(JavaScript)が、規則(Python)と同じ結果を返すことを確かめる。"""

import csv
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from noyaku.rdf import Uris
from noyaku.site import build_site
from noyaku.site_checks import expected_rows, run_screen
from noyaku.source_files import load_crop_master, read_applications

BASE = "https://example.org/n/"
COLUMNS = [
    "登録番号",
    "農薬の種類",
    "農薬の名称",
    "用途",
    "登録年月日",
    "作物名称",
    "病害虫雑草",
    "使用時期",
]
VEGETABLES = "200000000000000000"
EGGPLANT = "200100000000010000"
TOMATO = "200100000000020000"
CROPS = [
    (VEGETABLES, "野菜類"),
    ("200000000000000001", "野菜類(なすを除く)"),
    ("200000000000000002", "野菜類[ふじを除く]"),
    (EGGPLANT, "なす"),
    (TOMATO, "トマト"),
]


def product(number: str, *lines: tuple[str, str, str]) -> list[list[str]]:
    return [
        [number, "試験乳剤", f"しけん{number}", "殺虫剤", "2000/01/01", *line] for line in lines
    ]


ROWS = [
    # 100: 個別の登録と作物群の登録が、別の病害虫で重なる(2つの読みで結果が違う)
    *product(
        "100", ("なす", "アブラムシ類", "収穫7日前まで"), ("野菜類", "ハダニ類", "収穫前日まで")
    ),
    # 200: 作物群の登録だけ
    *product("200", ("野菜類", "アブラムシ類", "収穫前日まで")),
    # 300: 除外付きの作物群の登録だけ
    *product("300", ("野菜類(なすを除く)", "アブラムシ類", "収穫前日まで")),
    # 400: 読み方を決められない作物名だけ
    *product("400", ("野菜類[ふじを除く]", "アブラムシ類", "収穫前日まで")),
    # 500: 関係のない作物だけ
    *product("500", ("トマト", "アブラムシ類", "収穫前日まで")),
    # 600: 作物の一覧にない作物名と、トマト
    *product(
        "600",
        ("野菜類(一覧にない書き方)", "アブラムシ類", "収穫前日まで"),
        ("トマト", "アブラムシ類", "収穫前日まで"),
    ),
]
CASES = [
    (number, code)
    for number in ("100", "200", "300", "400", "500", "600")
    for code in (EGGPLANT, TOMATO)
]


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path]:
    tmp_path = tmp_path_factory.mktemp("lookup")
    source = tmp_path / "source" / "2026-12-26"
    source.mkdir(parents=True)
    (source / "crops.json").write_text(
        json.dumps([{"cropsNameCode": c, "cropsName": n, "synonymNames": []} for c, n in CROPS]),
        encoding="utf-8",
    )
    pests = [("00010001", "アブラムシ類"), ("00010002", "ハダニ類")]
    (source / "pests.json").write_text(
        json.dumps([{"pestsWeedCode": c, "pestsName": n} for c, n in pests]), encoding="utf-8"
    )
    with (source / "applications.csv").open("w", encoding="utf-8", newline="") as handle:
        csv.writer(handle).writerows([COLUMNS, *ROWS])
    out = tmp_path / "out"
    build_site(source, out, BASE)
    return source, out


def expected(source: Path) -> list[list[list[str]]]:
    uris = Uris(BASE)
    master = load_crop_master(source / "crops.json")
    rows = read_applications(source / "applications.csv")
    return [expected_rows(uris, master, rows, pair) for pair in CASES]


def from_screen(site: Path, tmp_path: Path) -> list[dict]:
    results = run_screen(site, CASES)
    assert results is not None, "node が要る"
    return results


def test_screen_reads_every_row_as_the_rules_do(built: tuple[Path, Path], tmp_path: Path) -> None:
    source, site = built
    results = from_screen(site, tmp_path)
    assert [result["rows"] for result in results] == expected(source)
    assert sum(len(result["rows"]) for result in results) >= 6


def test_screen_never_says_there_is_a_basis_when_it_is_unsure(
    built: tuple[Path, Path], tmp_path: Path
) -> None:
    _, site = built
    conclusions = dict(
        zip(CASES, [r["conclusion"] for r in from_screen(site, tmp_path)], strict=True)
    )
    assert (
        conclusions[("100", EGGPLANT)] == "農薬のラベルで確認してください。"
    )  # 2つの読みで結果が違う
    assert conclusions[("200", EGGPLANT)] == "この作物は、この農薬の対象です。"
    assert (
        conclusions[("300", EGGPLANT)] == "この作物を対象にした行は見つかりませんでした。"
    )  # 除外に該当
    assert (
        conclusions[("300", TOMATO)] == "農薬のラベルで確認してください。"
    )  # 除外付きの作物群を通す
    assert (
        conclusions[("400", EGGPLANT)] == "農薬のラベルで確認してください。"
    )  # 読み方を決められない
    assert (
        conclusions[("500", EGGPLANT)] == "この作物を対象にした行は見つかりませんでした。"
    )  # 関係する行がない
    assert conclusions[("500", TOMATO)] == "この作物は、この農薬の対象です。"
    # 作物名を読めない行がある製品では、「見つかりません」とは言わない
    assert conclusions[("600", EGGPLANT)] == "農薬のラベルで確認してください。"
    assert conclusions[("600", TOMATO)] == "この作物は、この農薬の対象です。"


def test_screen_lists_rows_whose_crop_name_it_cannot_read(
    built: tuple[Path, Path], tmp_path: Path
) -> None:
    _, site = built
    unreadable = dict(
        zip(CASES, [r["unreadable"] for r in from_screen(site, tmp_path)], strict=True)
    )
    assert unreadable[("600", EGGPLANT)] == ["野菜類(一覧にない書き方)"]
    assert unreadable[("500", EGGPLANT)] == []


def node_values(expression: str) -> list:
    """judge.js の関数を node で呼んで、結果を返す。"""
    node = shutil.which("node")
    assert node, "node が要る"
    judge = (Path(__file__).parent.parent / "src" / "noyaku" / "web" / "judge.js").as_uri()
    script = f'const m = await import("{judge}"); console.log(JSON.stringify({expression}));'
    done = subprocess.run(
        [node, "--input-type=module", "-e", script], capture_output=True, text=True, check=True
    )
    return json.loads(done.stdout)


def test_days_between_use_and_harvest() -> None:
    assert node_values(
        """[
        m.daysBetween("2027-06-01", "2027-06-08"),
        m.daysBetween("2027-06-08", "2027-06-08"),
        m.daysBetween("2027-02-28", "2027-03-01"),
        m.daysBetween("2027-06-08", "2027-06-01"),
        m.daysBetween("", "2027-06-01"),
        m.daysBetween("2027/06/01", "2027-06-08"),
        ]"""
    ) == [7, 0, 1, None, None, None]


def test_days_are_compared_only_when_the_row_has_a_number() -> None:
    assert node_values(
        """[
        m.compareDays({"nrl:preHarvestDays": 7}, 7),
        m.compareDays({"nrl:preHarvestDays": 7}, 6),
        m.compareDays({"nrl:preHarvestDays": 1}, 1),
        m.compareDays({"nrl:preHarvestDays": 1}, 0),
        m.compareDays({"nrl:usageTime": "発生初期 但し､収穫前日まで"}, 30),
        m.compareDays({"nrl:preHarvestDays": 7}, null),
        ]"""
    ) == [
        "収穫前日数を満たす",
        "収穫前日数を満たさない",
        "収穫前日数を満たす",
        "収穫前日数を満たさない",
        "使用時期の文で確認",
        "使用時期の文で確認",
    ]


def test_screen_files_are_published_with_the_lists_they_need(built: tuple[Path, Path]) -> None:
    _, site = built
    for name in ("check.html", "check.js", "judge.js", "index/products.json", "index/crops.json"):
        assert (site / name).exists(), name
    crops = json.loads((site / "index/crops.json").read_text(encoding="utf-8"))
    assert [EGGPLANT, "なす"] in crops
    assert all(code != VEGETABLES for code, _ in crops)
    assert json.loads((site / "index/site.json").read_text(encoding="utf-8"))["base"] == BASE
