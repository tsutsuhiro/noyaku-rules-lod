"""元データを読んで分かったことを数える処理の仕様。"""

from noyaku.crops import CropMaster
from noyaku.findings import source_findings
from noyaku.source_files import CROP_NAME_COLUMN, PEST_COLUMN, REGISTER_NUMBER_COLUMN


def row(number: str, crop: str, pest: str) -> dict[str, str]:
    return {REGISTER_NUMBER_COLUMN: number, CROP_NAME_COLUMN: crop, PEST_COLUMN: pest}


def test_counts_what_a_reader_of_the_source_should_know() -> None:
    master = CropMaster.from_items(
        [
            {"cropsNameCode": "200000000000000000", "cropsName": "野菜類", "synonymNames": []},
            {"cropsNameCode": "200100000000010000", "cropsName": "なす", "synonymNames": []},
        ]
    )
    pests = [
        {"pestsWeedCode": "1", "pestsName": "アブラムシ類"},
        {"pestsWeedCode": "2", "pestsName": "ハダニ類"},
        {"pestsWeedCode": "3", "pestsName": "ハダニ類"},
    ]
    rows = [
        row("100", "なす", "アブラムシ類"),
        row("100", "なす", "アブラムシ類"),  # 全部の列が同じ行
        row("100", "一覧にない名前", "ハダニ類"),
        row("200", "一覧にない名前", "アブラムシ類"),
    ]
    found = source_findings(master, pests, rows)
    assert found.rows == 4
    assert found.duplicate_rows == 1
    assert found.unlisted_crop_names == ["一覧にない名前"]
    assert found.rows_with_unlisted_crop_name == 2
    assert found.pest_names_with_two_numbers == ["ハダニ類"]
    assert found.rows_with_such_pest_name == 1
