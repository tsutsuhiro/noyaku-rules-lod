import pytest

from noyaku.usage_time import parse_pre_harvest_days


@pytest.mark.parametrize(
    ("text", "days"),
    [
        ("収穫7日前まで", 7),
        ("収穫14日前まで", 14),
        ("収穫１２０日前まで", 120),
        ("収穫前日まで", 1),
    ],
)
def test_two_plain_patterns_become_days(text: str, days: int) -> None:
    assert parse_pre_harvest_days(text) == days


@pytest.mark.parametrize(
    "text",
    [
        "",
        "-",
        "発生初期",
        "発生初期 但し､収穫前日まで",
        "稲1葉期～ﾉﾋﾞｴ2.5葉期 ただし､収穫90日前まで",
        "摘採7日前まで",
        "収穫7日前まで(露地栽培)",
        "収穫30～7日前まで",
        "収穫0日前まで",
    ],
)
def test_anything_else_is_left_unparsed(text: str) -> None:
    assert parse_pre_harvest_days(text) is None
