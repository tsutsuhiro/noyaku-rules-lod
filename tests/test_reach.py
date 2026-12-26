"""作物と製品の組を、登録がどの経路で届くかで分ける集計の仕様。

検証する範囲: 1つの製品の行ごとの結果から、その組の区分を決めること。作物と製品の全組を
数えること。優先の2つの読みで結果が変わる組を数えること。
検証しない範囲: 行ごとの読み方そのもの(test_rules.py と test_rules_qa.py)。
"""

from pathlib import Path

import pytest

from noyaku.reach import (
    REACH_BASIC_GROUP,
    REACH_CONDITION_GROUP_ONLY,
    REACH_EXCLUDED_ONLY,
    REACH_EXCLUSION_GROUP_ONLY,
    REACH_NOT_EXTENDED_ONLY,
    REACH_OLD_GROUP_ONLY,
    REACH_OWN,
    REACH_UNINTERPRETED_ONLY,
    classify_pair,
    summarize_reach,
)
from noyaku.rules import (
    BASIS_DIRECT,
    BASIS_EXCLUDED,
    BASIS_GROUP,
    BASIS_GROUP_CONDITION,
    BASIS_GROUP_EXCLUSION,
    BASIS_NOT_EXTENDED,
    BASIS_OLD_GROUP,
    BASIS_OWN_CONDITION,
    BASIS_UNINTERPRETED,
    Coverage,
)
from noyaku.source_files import (
    CROP_NAME_COLUMN,
    PEST_COLUMN,
    REGISTER_NUMBER_COLUMN,
    load_crop_master,
)

SOURCE = Path(__file__).parent.parent / "data" / "source" / "2026-12-26"


def coverage(basis: str, level: int) -> Coverage:
    return Coverage(basis, level, (), False)


@pytest.mark.parametrize(
    ("coverages", "expected"),
    [
        # 作物そのものの登録があれば、ほかに何があってもこの区分
        ([coverage(BASIS_DIRECT, 0), coverage(BASIS_GROUP, 2)], REACH_OWN),
        ([coverage(BASIS_OWN_CONDITION, 0)], REACH_OWN),
        # 基本の作物群の登録が1つでもあれば、近い段に除外付きがあってもこの区分
        ([coverage(BASIS_GROUP_EXCLUSION, 1), coverage(BASIS_GROUP, 2)], REACH_BASIC_GROUP),
        ([coverage(BASIS_GROUP, 1), coverage(BASIS_EXCLUDED, 1)], REACH_BASIC_GROUP),
        # 除外付きの作物群だけ
        (
            [coverage(BASIS_GROUP_EXCLUSION, 1), coverage(BASIS_GROUP_CONDITION, 2)],
            REACH_EXCLUSION_GROUP_ONLY,
        ),
        # 条件付きの作物群だけ
        ([coverage(BASIS_GROUP_CONDITION, 1)], REACH_CONDITION_GROUP_ONLY),
        # 旧作物群・旧分類だけ
        ([coverage(BASIS_OLD_GROUP, 1)], REACH_OLD_GROUP_ONLY),
        # 届く登録がない: 読み方を決めない行があれば、それを優先して示す
        (
            [coverage(BASIS_EXCLUDED, 1), coverage(BASIS_UNINTERPRETED, 1)],
            REACH_UNINTERPRETED_ONLY,
        ),
        ([coverage(BASIS_EXCLUDED, 1), coverage(BASIS_NOT_EXTENDED, 0)], REACH_EXCLUDED_ONLY),
        ([coverage(BASIS_NOT_EXTENDED, 0)], REACH_NOT_EXTENDED_ONLY),
    ],
)
def test_classify_pair(coverages, expected):
    assert classify_pair(coverages) == expected


def test_classify_pair_requires_at_least_one_related_row():
    with pytest.raises(ValueError):
        classify_pair([])


def app(number: str, crop: str, pest: str = "アブラムシ類") -> dict[str, str]:
    return {REGISTER_NUMBER_COLUMN: number, CROP_NAME_COLUMN: crop, PEST_COLUMN: pest}


def test_summarize_reach_counts_pairs_and_reading_differences():
    master = load_crop_master(SOURCE / "crops.json")
    rows = [
        # 製品1: 野菜類だけ → みずな・こまつなには基本の作物群で届く
        app("1", "野菜類"),
        # 製品2: 除外付きの作物群だけ → こまつなには届く。みずなは除外
        app("2", "非結球あぶらな科葉菜類(みずな、チンゲンサイを除く)"),
        # 製品3: みずなと野菜類。野菜類に別の病害虫がある → 2つの読みで結果が違う
        app("3", "みずな", "アブラムシ類"),
        app("3", "野菜類", "コナガ"),
        # 製品4: みずなと野菜類で同じ病害虫 → 重なるが、2つの読みで結果は同じ
        app("4", "みずな", "アブラムシ類"),
        app("4", "野菜類", "アブラムシ類"),
        # 製品5: 作物の一覧にない作物名
        app("5", "一覧にない作物"),
    ]
    targets = [master.by_name("みずな"), master.by_name("こまつな")]
    summary = summarize_reach(master, rows, targets)
    assert summary.targets == 2
    assert summary.by_reach[REACH_BASIC_GROUP] == 4  # 製品1×2作物、製品3・4×こまつな
    assert summary.by_reach[REACH_OWN] == 2  # 製品3・4×みずな
    assert summary.by_reach[REACH_EXCLUSION_GROUP_ONLY] == 1  # 製品2×こまつな
    assert summary.by_reach[REACH_EXCLUDED_ONLY] == 1  # 製品2×みずな
    assert summary.pairs == 8
    assert summary.own_and_group_overlap == 2  # 製品3・4×みずな
    assert summary.readings_differ == 1  # 製品3×みずな
    assert summary.rows_with_unknown_crop == 1
