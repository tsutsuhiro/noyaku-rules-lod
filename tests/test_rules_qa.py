"""農林水産省の通知 Q&A(令和元年7月末時点、Q1〜Q13)を、規則のテストにしたもの。

通知: 「農薬の適用病害虫の範囲及び使用方法に係る適用農作物等の名称について」
(平成31年3月29日付け 30消安第6281号)に係る Q&A
https://www.maff.go.jp/j/nouyaku/attach/pdf/index-2.pdf

検証する範囲: 登録された作物名(行)が、ある作物に及ぶかどうかの読み方と、
個別の登録と作物群の登録が重なったときの優先。作物の体系は 2026-12-26 時点の元データを使う。
検証しない範囲: Q&A に書かれていない組み合わせの読み方。ここで固定するのは Q&A の事例だけ。
"""

from pathlib import Path

import pytest

from noyaku.rules import (
    BASIS_BASE_OF_ALIAS,
    BASIS_DIRECT,
    BASIS_EXCLUDED,
    BASIS_FORMER_CLASS,
    BASIS_GROUP,
    BASIS_GROUP_EXCLUSION,
    BASIS_MUTUAL_ALIAS,
    BASIS_OLD_GROUP,
    FORMER_CLASS_GROUPS,
    MODE_PER_PEST,
    MODE_STRICT,
    MUTUAL_ALIASES,
    OLD_GROUP_MEMBERS,
    STATUS_APPLIES,
    STATUS_EXCLUDED,
    STATUS_OVERRIDDEN,
    judge_product,
    relate,
)
from noyaku.source_files import CROP_NAME_COLUMN, PEST_COLUMN, load_crop_master

SOURCE = Path(__file__).parent.parent / "data" / "source" / "2026-12-26"


@pytest.fixture(scope="module")
def master():
    return load_crop_master(SOURCE / "crops.json")


def basis_of(master, registered: str, target: str) -> str | None:
    coverage = relate(master, master.by_name(registered), master.by_name(target))
    return None if coverage is None else coverage.basis


def row(crop: str, pest: str = "アブラムシ類") -> dict[str, str]:
    return {CROP_NAME_COLUMN: crop, PEST_COLUMN: pest}


def statuses(master, rows, target, mode=MODE_STRICT) -> list[str]:
    return [v.status for v in judge_product(master, rows, master.by_name(target), mode)]


MIZUNA_EXCLUDED = "非結球あぶらな科葉菜類(みずな、チンゲンサイを除く)"

# --- 読み方: 登録された作物名が、ある作物に及ぶか -------------------------------------------

REACH_CASES = [
    # (Q&A の番号, 登録された作物名, 使う作物, 期待する根拠の型。None は「及ばない」)
    # Q2: 野菜類の登録は、いも類・豆類(種実)に含まれる作物に及ぶ
    ("Q2", "野菜類", "ばれいしょ", BASIS_GROUP),
    ("Q2", "野菜類", "だいず", BASIS_GROUP),
    # Q4: せり科葉菜類の登録は、根菜類に移った にんじん(葉) にも及ぶ
    ("Q4", "せり科葉菜類", "にんじん(葉)", BASIS_FORMER_CLASS),
    # Q5: 廃止された「うり類(漬物用)」の登録は、旧い構成の作物に及ぶ
    ("Q5", "うり類(漬物用)", "しろうり", BASIS_OLD_GROUP),
    ("Q5", "うり類(漬物用)", "ゆうがお", BASIS_OLD_GROUP),
    ("Q5", "うり類(漬物用)", "きゅうり", None),
    # Q6: みずなの登録はみぶなに、みぶなの登録はみずなに及ぶ
    ("Q6", "みずな", "みぶな", BASIS_BASE_OF_ALIAS),
    ("Q6", "みぶな", "みずな", BASIS_MUTUAL_ALIAS),
    # Q6: みずなを除く作物群の登録は、みずなにもみぶなにも及ばない。
    # Q&A の例の「非結球あぶらな科葉菜類(みずなを除く)」は 2026-12-26 時点の作物の一覧にないので、
    # 一覧にある「…(みずな、チンゲンサイを除く)」で確かめる。
    ("Q6", MIZUNA_EXCLUDED, "みずな", BASIS_EXCLUDED),
    ("Q6", MIZUNA_EXCLUDED, "みぶな", BASIS_EXCLUDED),
    ("Q6", MIZUNA_EXCLUDED, "チンゲンサイ", BASIS_EXCLUDED),
    ("Q6", MIZUNA_EXCLUDED, "こまつな", BASIS_GROUP_EXCLUSION),
    # Q7: 非結球あぶらな科葉菜類の登録は、なばな類と、その下のなばなに及ぶ
    ("Q7", "非結球あぶらな科葉菜類", "なばな類", BASIS_GROUP),
    ("Q7", "非結球あぶらな科葉菜類", "なばな", BASIS_GROUP),
    ("Q7", "なばな類", "なばな", BASIS_GROUP),
    # Q8: なばな・オータムポエムの登録は、なばな類のほかの作物には及ばない
    ("Q8", "なばな", "オータムポエム", None),
    ("Q8", "オータムポエム", "なばな", None),
    ("Q8", "なばな", "なばな類", None),
    ("Q8", "なばな類", "オータムポエム", BASIS_GROUP),
    # Q9: サラダ菜・リーフレタスの登録は、非結球レタスのほかの作物には及ばない
    ("Q9", "サラダ菜", "リーフレタス", None),
    ("Q9", "サラダ菜", "非結球レタス", None),
    ("Q9", "非結球レタス", "サラダ菜", BASIS_GROUP),
    # Q10: ひろしまなの登録は、非結球はくさいのほかの作物には及ばない
    ("Q10", "ひろしまな", "長崎はくさい", None),
    ("Q10", "非結球はくさい", "ひろしまな", BASIS_GROUP),
    # Q11: 「とうがらし類」の登録は、とうがらし類に含まれる作物に及ぶ
    ("Q11", "とうがらし類", "ししとう", BASIS_GROUP),
    ("Q11", "とうがらし類", "とうがらし", BASIS_GROUP),
    # Q12: 「いね科細粒雑穀類」の登録は、あわ・きび・ひえに及ぶ
    ("Q12", "いね科細粒雑穀類", "あわ", BASIS_GROUP),
    ("Q12", "いね科細粒雑穀類", "きび", BASIS_GROUP),
    ("Q12", "いね科細粒雑穀類", "ひえ", BASIS_GROUP),
    # Q13: 「雑穀類」の登録は、稲・麦類には及ばない。そば・未成熟とうもろこしには及ぶ
    ("Q13", "雑穀類", "稲", None),
    ("Q13", "雑穀類", "麦類", None),
    ("Q13", "雑穀類", "そば", BASIS_GROUP),
    ("Q13", "雑穀類", "未成熟とうもろこし", BASIS_GROUP),
    # 同じ作物名
    ("-", "みずな", "みずな", BASIS_DIRECT),
]


@pytest.mark.parametrize(("question", "registered", "target", "basis"), REACH_CASES)
def test_reach(master, question, registered, target, basis):
    assert basis_of(master, registered, target) == basis, question


# Q5 の表にあるが、2026-12-26 時点の作物の一覧(1,560件)にない作物名
Q5_MEMBERS_ABSENT_FROM_CROP_LIST = ["赤毛うり", "食用ひょうたん", "漬物用まくわうり"]


def test_q5_old_group_members_are_in_the_crop_list_except_three(master):
    """Q5 の表の作物名を、作物の一覧と照らす。一覧にない名前が増減したら気づけるようにする。"""
    members = OLD_GROUP_MEMBERS["うり類(漬物用)"]
    assert len(members) == 10
    assert master.by_name("うり類(漬物用)") is not None
    missing = [name for name in members if master.by_name(name) is None]
    assert missing == Q5_MEMBERS_ABSENT_FROM_CROP_LIST


def test_q4_and_q6_tables_refer_to_existing_crops(master):
    for target, groups in FORMER_CLASS_GROUPS.items():
        assert master.by_name(target) is not None
        assert all(master.by_name(group) is not None for group in groups)
    for pair in MUTUAL_ALIASES:
        assert all(master.by_name(name) is not None for name in pair)


# --- 優先: 個別の登録と作物群の登録が重なったとき --------------------------------------------

PRECEDENCE_CASES = [
    # (Q&A の番号, 1つの製品の登録行の作物名, 使う作物, 行ごとの期待)
    # Q3: 野菜類と、いも類に含まれる個別作物の両方に登録 → 個別作物には個別の登録
    ("Q3", ["野菜類", "ばれいしょ"], "ばれいしょ", [STATUS_OVERRIDDEN, STATUS_APPLIES]),
    # Q3: 個別の登録がないいも類の作物には、野菜類の登録
    ("Q3", ["野菜類", "ばれいしょ"], "かんしょ", [STATUS_APPLIES, None]),
    ("Q3", ["野菜類", "だいず"], "だいず", [STATUS_OVERRIDDEN, STATUS_APPLIES]),
    # 基本的な考え方: 作物群 A と個別作物 B → B を除いた A の作物には A の登録
    ("基本", ["非結球あぶらな科葉菜類", "こまつな"], "みずな", [STATUS_APPLIES, None]),
    # Q6: 除外付きの作物群とみずなに登録 → みぶなは、みずなの登録内容
    (
        "Q6",
        [MIZUNA_EXCLUDED, "みずな"],
        "みぶな",
        [STATUS_EXCLUDED, STATUS_APPLIES],
    ),
    # Q7: 作物群と、その群のなばな類に登録 → なばな類には、なばな類の登録
    ("Q7", ["非結球あぶらな科葉菜類", "なばな類"], "なばな類", [STATUS_OVERRIDDEN, STATUS_APPLIES]),
    # Q7: 作物群・なばな類・なばなに登録 → なばなには、なばなの登録(3段)
    (
        "Q7",
        ["非結球あぶらな科葉菜類", "なばな類", "なばな"],
        "なばな",
        [STATUS_OVERRIDDEN, STATUS_OVERRIDDEN, STATUS_APPLIES],
    ),
    # Q7: なばな類となばなに登録 → オータムポエムには、なばな類の登録
    ("Q7", ["なばな類", "なばな"], "オータムポエム", [STATUS_APPLIES, None]),
]


@pytest.mark.parametrize(("question", "crops", "target", "expected"), PRECEDENCE_CASES)
def test_precedence(master, question, crops, target, expected):
    assert statuses(master, [row(crop) for crop in crops], target) == expected, question


def test_two_readings_differ_only_when_the_group_row_has_another_pest(master):
    """優先の単位は通知の文面から決まらないので、2つの読みを別々に持つ。

    製品単位: 個別の登録があれば、その製品の作物群の行は、その作物には及ばない。
    病害虫単位: 同じ病害虫雑草の行どうしでだけ、個別の登録が優先する。
    """
    rows = [row("野菜類", "アブラムシ類"), row("野菜類", "コナガ"), row("みずな", "アブラムシ類")]
    assert statuses(master, rows, "みずな", MODE_STRICT) == [
        STATUS_OVERRIDDEN,
        STATUS_OVERRIDDEN,
        STATUS_APPLIES,
    ]
    assert statuses(master, rows, "みずな", MODE_PER_PEST) == [
        STATUS_OVERRIDDEN,
        STATUS_APPLIES,
        STATUS_APPLIES,
    ]
