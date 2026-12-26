"""Q&A の事例にない組み合わせの読み方の仕様。

検証する範囲: 栽培条件つき・除外つき・旧作物群・別名の項目について、及ぶ/及ばない/読み方を
決めない、のどれを返すか。及ぶと返すときに、確かめが要る印(needs_review)を付けるか。
検証しない範囲: ここで「及ぶ」と返す読み方が法令上正しいかどうか。確信が持てない型は
「解釈未確定」にして、及ぶとは扱わない(安全側)。
"""

from pathlib import Path

import pytest

from noyaku.rules import (
    BASIS_EXCLUDED,
    BASIS_GROUP,
    BASIS_GROUP_CONDITION,
    BASIS_GROUP_EXCLUSION,
    BASIS_NOT_EXTENDED,
    BASIS_OLD_GROUP,
    BASIS_OWN_CONDITION,
    BASIS_UNINTERPRETED,
    relate,
)
from noyaku.source_files import load_crop_master

SOURCE = Path(__file__).parent.parent / "data" / "source" / "2026-12-26"

NESTED = (
    "野菜類(えだまめ、キャベツ、はつかだいこん、だいこん、とうがらし類、にんじん、ピーマン、ねぎ、"
    "たまねぎ、アスパラガス、オリーブ(葉)、きゅうり、たらのき、トマト、なす、びわ(葉)、ほうれんそう、"
    "レタス、薬用にんじん、豆類(種実、ただし、らっかせいを除く)、かんしょを除く)"
)


@pytest.fixture(scope="module")
def master():
    return load_crop_master(SOURCE / "crops.json")


CASES = [
    # (登録された作物名, 使う作物, 根拠の型, 確かめが要るか)
    # 基本の作物群: 確かめの印なし
    ("野菜類", "みずな", BASIS_GROUP, False),
    # 栽培条件つきの作物群: 及ぶが、条件を満たすかは人が確かめる
    ("野菜類(施設栽培)", "みずな", BASIS_GROUP_CONDITION, True),
    # 作物そのものの栽培条件つき
    ("みずな(直播栽培)", "みずな", BASIS_OWN_CONDITION, True),
    # 除外つきの作物群: 除外に当たらなければ及ぶが、確かめの印を付ける
    ("野菜類(トマト、ミニトマトを除く)", "みずな", BASIS_GROUP_EXCLUSION, True),
    ("野菜類(トマト、ミニトマトを除く)", "トマト", BASIS_EXCLUDED, False),
    # 条件と除外の両方
    ("野菜類(施設栽培、ただし、トマト、ミニトマトを除く)", "ミニトマト", BASIS_EXCLUDED, False),
    ("野菜類(施設栽培、ただし、トマト、ミニトマトを除く)", "みずな", BASIS_GROUP_CONDITION, True),
    # 除外される語が作物群: その群の作物は除外
    ("非結球あぶらな科葉菜類(こまつな、みずな、なばな類を除く)", "なばな", BASIS_EXCLUDED, False),
    (
        "非結球あぶらな科葉菜類(こまつな、みずな、なばな類を除く)",
        "チンゲンサイ",
        BASIS_GROUP_EXCLUSION,
        True,
    ),
    # 除外される語が、それ自体「除外つきの作物群」: だいずは除外、らっかせいは除外されない
    (NESTED, "だいず", BASIS_EXCLUDED, False),
    (NESTED, "らっかせい", BASIS_GROUP_EXCLUSION, True),
    (NESTED, "トマト", BASIS_EXCLUDED, False),
    # 旧作物群に除外が付いたもの(Q5 の表がある)
    ("うり類(漬物用、ただし、しろうりを除く)", "しろうり", BASIS_EXCLUDED, False),
    ("うり類(漬物用、ただし、しろうりを除く)", "ゆうがお", BASIS_OLD_GROUP, True),
    # 構成の表がない旧作物群: 読み方を決めない
    ("あぶらな科野菜", "キャベツ", BASIS_UNINTERPRETED, True),
    ("あぶらな科野菜(キャベツを除く)", "はくさい", BASIS_UNINTERPRETED, True),
    # 別名・品種名での登録は、作物名には及ばない(Q8〜Q10 と同じ扱い)
    ("甘夏", "なつみかん", BASIS_NOT_EXTENDED, False),
    # 除外される語が品種名で、作物項目に解決できない: 読み方を決めない
    ("りんご(ふじを除く)", "りんご", BASIS_UNINTERPRETED, True),
]


@pytest.mark.parametrize(("registered", "target", "basis", "needs_review"), CASES)
def test_relate(master, registered, target, basis, needs_review):
    registered_crop = master.by_name(registered)
    assert registered_crop is not None, registered
    coverage = relate(master, registered_crop, master.by_name(target))
    assert coverage is not None
    assert (coverage.basis, coverage.needs_review) == (basis, needs_review)


@pytest.mark.parametrize(
    ("registered", "target"),
    [
        ("果樹類", "みずな"),
        ("トマト", "ミニトマト"),
        ("きゅうり", "野菜類"),
        ("葉たばこ", "みずな"),
    ],
)
def test_unrelated_items_return_none(master, registered, target):
    assert relate(master, master.by_name(registered), master.by_name(target)) is None
