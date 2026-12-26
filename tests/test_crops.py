"""作物項目の名前の分解と、作物体系(階層・除外)の仕様。

検証する範囲: 名前の文字列を、頭・条件・除外される語に分けること。コードから上位の作物群を
たどること。派生の項目の分類。除外される語を作物項目に解決すること。
検証しない範囲: 分解した結果が農薬取締法上の正しい読みかどうか(通知 Q&A のテストで確かめる)。
"""

import pytest

from noyaku.crops import (
    KIND_ALIAS,
    KIND_BASE_CROP,
    KIND_BASE_GROUP,
    KIND_CONDITION,
    KIND_EXCLUSION,
    KIND_EXCLUSION_WITH_CONDITION,
    KIND_UNINTERPRETED,
    CropMaster,
    normalize_name,
    parse_crop_name,
    split_top_level,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (
            "非結球あぶらな科葉菜類(みずな､ﾁﾝｹﾞﾝｻｲを除く)",
            "非結球あぶらな科葉菜類(みずな、チンゲンサイを除く)",
        ),
        ("ﾚﾀｽ(秋播栽培)", "レタス(秋播栽培)"),
        ("野菜類（施設栽培）", "野菜類(施設栽培)"),
    ],
)
def test_normalize_name(raw, expected):
    assert normalize_name(raw) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("りんご、なし", ["りんご", "なし"]),
        # 括弧の中の読点では分けない
        ("びわ、いちょう(種子)、くり", ["びわ", "いちょう(種子)", "くり"]),
        (
            "レタス、豆類(種実、ただし、らっかせいを除く)、かんしょ",
            ["レタス", "豆類(種実、ただし、らっかせいを除く)", "かんしょ"],
        ),
        ("みずな", ["みずな"]),
    ],
)
def test_split_top_level(text, expected):
    assert split_top_level(text) == expected


@pytest.mark.parametrize(
    ("name", "head", "conditions", "exclusions", "uninterpreted"),
    [
        # 括弧なし
        ("みずな", "みずな", (), (), False),
        # 単純な除外
        ("果樹類(りんご、なしを除く)", "果樹類", (), ("りんご", "なし"), False),
        # 除外される語が括弧を含む
        (
            "果樹類(かんきつ、いちょう(種子)、さんしょう(果実)を除く)",
            "果樹類",
            (),
            ("かんきつ", "いちょう(種子)", "さんしょう(果実)"),
            False,
        ),
        # 除外される語が、それ自体「条件、ただし、…を除く」を含む
        (
            "野菜類(レタス、豆類(種実、ただし、らっかせいを除く)、かんしょを除く)",
            "野菜類",
            (),
            ("レタス", "豆類(種実、ただし、らっかせいを除く)", "かんしょ"),
            False,
        ),
        # 条件だけ
        ("果樹類(施設栽培)", "果樹類", ("施設栽培",), (), False),
        # 条件、ただし、除外
        (
            "野菜類(施設栽培、ただし、トマト、ミニトマトを除く)",
            "野菜類",
            ("施設栽培",),
            ("トマト", "ミニトマト"),
            False,
        ),
        (
            "豆類(種実、ただし、だいず、らっかせいを除く)",
            "豆類",
            ("種実",),
            ("だいず", "らっかせい"),
            False,
        ),
        # 除外の括弧のあとに条件の括弧
        (
            "きのこ類(えのきたけ、しいたけを除く)(菌床栽培)",
            "きのこ類",
            ("菌床栽培",),
            ("えのきたけ", "しいたけ"),
            False,
        ),
        # 条件を並べた括弧(除外ではない)
        (
            "落葉果樹(なし、りんご、かき、もも)",
            "落葉果樹",
            ("なし、りんご、かき、もも",),
            (),
            False,
        ),
        # 「を除く」が括弧の末尾にない型は、読み方を決めない
        ("ぶどう(ヒムロッドシードレスを除く2倍体米国系品種)[無核栽培]", "ぶどう", (), (), True),
        # 角括弧の除外も、品種の除外なので読み方を決めない
        ("ぶどう(巨峰系4倍体品種)[巨峰、ピオーネを除く]", "ぶどう", (), (), True),
    ],
)
def test_parse_crop_name(name, head, conditions, exclusions, uninterpreted):
    parsed = parse_crop_name(name)
    assert parsed.head == head
    assert parsed.conditions == conditions
    assert parsed.exclusions == exclusions
    assert parsed.uninterpreted is uninterpreted


def item(code: str, name: str) -> dict:
    return {"cropsNameCode": code, "cropsName": name, "branch": code[14:], "synonymNames": []}


MASTER_ITEMS = [
    item("150000000000000000", "野菜類"),
    item("150800000000000000", "葉菜類"),
    item("150801000000000000", "非結球あぶらな科葉菜類"),
    item("150801000000160000", "みずな"),
    item("150801000000160001", "みずな(直播栽培)"),
    item("150801000000160002", "みぶな"),
    item("150801000000170000", "ﾁﾝｹﾞﾝｻｲ"),
    item("150801000000000017", "非結球あぶらな科葉菜類(みずな､ﾁﾝｹﾞﾝｻｲを除く)"),
    item("150801000000000099", "非結球あぶらな科葉菜類(ふしぎな、みずなを除く)"),
    item("150000000000000005", "野菜類(施設栽培)"),
    item("150000000000000006", "野菜類(施設栽培、ただし、みずなを除く)"),
    item("150000000000000007", "あぶらな科野菜"),
    item("150000000000000008", "あぶらな科野菜(みずなを除く)"),
    item("150400000000000000", "豆類(種実)"),
    item("150400000000010000", "だいず"),
    item("150400000000000003", "豆類(種実、ただし、だいずを除く)"),
    item("990000000000000001", "葉たばこ"),
]


@pytest.fixture
def master() -> CropMaster:
    return CropMaster.from_items(MASTER_ITEMS)


@pytest.mark.parametrize(
    ("code", "expected_names"),
    [
        # 個別作物: 近い順に上位の基本の作物群
        ("150801000000160000", ["非結球あぶらな科葉菜類", "葉菜類", "野菜類"]),
        # 作物群の上位
        ("150801000000000000", ["葉菜類", "野菜類"]),
        # 最上位
        ("150000000000000000", []),
        # 派生の項目は、基本の項目の上位と同じ
        ("150801000000160001", ["非結球あぶらな科葉菜類", "葉菜類", "野菜類"]),
    ],
)
def test_ancestor_groups(master, code, expected_names):
    assert [crop.name for crop in master.ancestor_groups(code)] == expected_names


@pytest.mark.parametrize(
    ("code", "kind"),
    [
        ("150000000000000000", KIND_BASE_GROUP),
        ("150801000000160000", KIND_BASE_CROP),
        ("150801000000000017", KIND_EXCLUSION),
        ("150000000000000005", KIND_CONDITION),
        ("150000000000000006", KIND_EXCLUSION_WITH_CONDITION),
        ("150801000000160001", KIND_CONDITION),
        # 基本の項目が括弧つきの名前で、その括弧の語を条件に数えない
        ("150400000000000003", KIND_EXCLUSION),
        # 基本の名前で始まらない: 別名・旧作物群・品種
        ("150801000000160002", KIND_ALIAS),
        ("150000000000000007", KIND_ALIAS),
        # 別名・旧作物群に除外が付いたものは、構成が分からないので読み方を決めない
        ("150000000000000008", KIND_UNINTERPRETED),
        # 基本の項目がない
        ("990000000000000001", KIND_UNINTERPRETED),
    ],
)
def test_kind(master, code, kind):
    assert master.kind(code) == kind


def test_exclusions_resolve_to_base_items(master):
    resolved, unresolved = master.resolve_exclusions("150801000000000017")
    assert [crop.name for crop in resolved] == ["みずな", "チンゲンサイ"]
    assert unresolved == []


def test_unresolved_exclusion_terms_are_reported_not_dropped(master):
    resolved, unresolved = master.resolve_exclusions("150801000000000099")
    assert [crop.name for crop in resolved] == ["みずな"]
    assert unresolved == ["ふしぎな"]


def test_base_item_of_derived(master):
    assert master.base_of("150801000000000017").name == "非結球あぶらな科葉菜類"
    assert master.base_of("990000000000000001") is None
