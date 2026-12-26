"""元データのファイルを読む処理の仕様。

検証する範囲: 適用情報の CSV(UTF-8、見出し行つき)を1行 = 1辞書で読むこと、
作物の一覧(JSON)から作物体系を作ること。
検証しない範囲: 元データの内容の正しさ。
"""

import json

import pytest

from noyaku.source_files import (
    REGISTER_NUMBER_COLUMN,
    SourceFileError,
    count_products,
    load_crop_master,
    read_applications,
)

HEADER = f"{REGISTER_NUMBER_COLUMN},農薬の種類,作物名称\n"


def test_read_applications_keeps_every_row_and_column(tmp_path):
    path = tmp_path / "applications.csv"
    path.write_text(
        HEADER + '123,銅水和剤,みずな\n123,銅水和剤,"野菜類(トマト、ミニトマトを除く)"\n', "utf-8"
    )
    rows = read_applications(path)
    assert [row["作物名称"] for row in rows] == ["みずな", "野菜類(トマト、ミニトマトを除く)"]
    assert rows[0][REGISTER_NUMBER_COLUMN] == "123"


def test_read_applications_fails_without_register_number_column(tmp_path):
    path = tmp_path / "applications.csv"
    path.write_text("農薬の種類,作物名称\n銅水和剤,みずな\n", "utf-8")
    with pytest.raises(SourceFileError):
        read_applications(path)


@pytest.mark.parametrize(
    ("numbers", "expected"),
    [(["1", "1", "2"], 2), (["7"], 1), ([], 0)],
)
def test_count_products_counts_distinct_register_numbers(numbers, expected):
    assert count_products([{REGISTER_NUMBER_COLUMN: number} for number in numbers]) == expected


def test_load_crop_master(tmp_path):
    path = tmp_path / "crops.json"
    items = [{"cropsNameCode": "150801000000160000", "cropsName": "みずな", "synonymNames": []}]
    path.write_text(json.dumps(items, ensure_ascii=False), "utf-8")
    assert load_crop_master(path).by_name("みずな").code == "150801000000160000"
