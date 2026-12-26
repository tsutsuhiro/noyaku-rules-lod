"""使用時期の文を読む。

数値にするのは、文の全体が次の2つの型のときだけ。
ほかの語が付く文(「発生初期 但し、収穫前日まで」など)は、読み違えを避けて数値にしない。
"""

import re

from noyaku.crops import normalize_name

_DAYS_BEFORE_HARVEST = re.compile(r"収穫([1-9][0-9]*)日前まで")
_DAY_BEFORE_HARVEST = "収穫前日まで"


def parse_pre_harvest_days(text: str) -> int | None:
    """「収穫N日前まで」は N、「収穫前日まで」は 1 を返す。それ以外は None。"""
    normalized = normalize_name(text)
    if normalized == _DAY_BEFORE_HARVEST:
        return 1
    matched = _DAYS_BEFORE_HARVEST.fullmatch(normalized)
    return int(matched.group(1)) if matched else None
