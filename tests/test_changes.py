import csv
import json
from pathlib import Path

from noyaku.changes import compare_snapshots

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


def row(number: str, crop: str, time: str = "収穫前日まで") -> list[str]:
    return [
        number,
        "試験乳剤",
        f"しけん{number}",
        "殺虫剤",
        "2000/01/01",
        crop,
        "アブラムシ類",
        time,
    ]


def snapshot(folder: Path, rows: list[list[str]], crops: list[tuple[str, str]]) -> Path:
    folder.mkdir(parents=True)
    with (folder / "applications.csv").open("w", encoding="utf-8", newline="") as handle:
        csv.writer(handle).writerows([COLUMNS, *rows])
    (folder / "crops.json").write_text(
        json.dumps([{"cropsNameCode": c, "cropsName": n, "synonymNames": []} for c, n in crops]),
        encoding="utf-8",
    )
    return folder


CROPS = [("200100000000010000", "なす"), ("200100000000020000", "トマト")]


def test_identical_snapshots_have_no_changes(tmp_path: Path) -> None:
    old = snapshot(tmp_path / "2026-12-26", [row("100", "なす")], CROPS)
    new = snapshot(tmp_path / "2026-12-27", [row("100", "なす")], CROPS)
    changes = compare_snapshots(old, new)
    assert changes.is_empty
    assert (changes.old, changes.new) == ("2026-12-26", "2026-12-27")


def test_products_rows_and_crop_items_that_came_and_went_are_listed(tmp_path: Path) -> None:
    old = snapshot(
        tmp_path / "2026-12-26",
        [row("100", "なす"), row("100", "トマト", "収穫7日前まで"), row("200", "なす")],
        CROPS,
    )
    new = snapshot(
        tmp_path / "2027-01-08",
        [row("100", "なす"), row("100", "トマト", "収穫14日前まで"), row("300", "なす")],
        [*CROPS, ("200100000000030000", "ピーマン")],
    )
    changes = compare_snapshots(old, new)
    assert not changes.is_empty
    assert changes.products_added == ["300"]
    assert changes.products_removed == ["200"]
    # 行の内容が変わると、古い行がなくなり、新しい行が加わったものとして数える
    assert changes.rows_added == {"100": 1, "300": 1}
    assert changes.rows_removed == {"100": 1, "200": 1}
    assert changes.crop_items_added == [("200100000000030000", "ピーマン")]
    assert changes.crop_items_removed == []
