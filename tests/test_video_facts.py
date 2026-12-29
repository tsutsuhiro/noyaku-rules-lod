"""動画に出す数字を、元データから数える処理の仕様。"""

from pathlib import Path

from noyaku.video_facts import video_facts
from tests.test_build_rdf import source_dir


def test_counts_names_and_pesticides_for_one_crop_and_for_all_crops(tmp_path: Path) -> None:
    facts = video_facts(source_dir(tmp_path), "なす")
    assert facts["crop"] == "なす"
    # なす が対象になる作物名は「なす」と「野菜類」。作物の名前が入っているのは「なす」だけ
    assert facts["names_covering"] == 2
    assert facts["names_with_crop_name"] == 1
    assert [n["name"] for n in facts["names"]] == ["なす", "野菜類"]
    # 農薬 100 は「なす」の行と「野菜類」の行を持つ。作物の名前で見つかる
    assert facts["crop_pesticides"] == 1
    assert facts["crop_pesticides_by_own_name"] == 1
    assert facts["pairs"] == 1
    assert facts["pairs_by_own_name"] == 1
    assert facts["pesticides"] == 1
    assert facts["rows"] == 2
    assert facts["crop_names"] == 2


def test_counts_how_much_of_each_crop_is_written_under_group_names(tmp_path: Path) -> None:
    facts = video_facts(source_dir(tmp_path), "なす")
    # 作物は「なす」だけ。対象に含む作物名は2つで、農薬 100 には「なす」の行がある
    assert facts["crops"] == 1
    assert facts["names_covering_median"] == 2
    assert facts["crops_with_pesticides"] == 1
    assert facts["crops_without_own_name_row"] == []
    assert facts["crops_mostly_under_group_names"] == 0
