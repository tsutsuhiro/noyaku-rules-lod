"""日本語の文に、文節の切れ目でだけ折り返せる印(<wbr>)を入れる。

スタイルシートの word-break: keep-all と組み合わせて使う。
文節は BudouX(Apache License 2.0)で分ける。
"""

import re
from collections.abc import Iterable
from functools import cache

import budoux

BREAK = "<wbr>"
NO_BREAK_SPACE = "\u00a0"
JOINER = "\u2060"
_SKIPPED = frozenset({"script", "style", "pre", "code", "textarea", "title", "select", "svg"})
_PIECE = re.compile(r"(<[^>]*>|&[#\w]+;)")
_TAG = re.compile(r"<(/?)([a-zA-Z][a-zA-Z0-9]*)")
_JAPANESE = re.compile(r"[ぁ-ゖァ-ヺ一-鿿]")
_NUMBER_AND_COUNTER = re.compile(r"(?<=[0-9]) (?=[ぁ-ゖァ-ヺ一-鿿])")
_PLAIN_NAME = re.compile(r"[ぁ-ゖァ-ヺー一-鿿々]{2,12}")
_NO_BREAK_BEFORE = frozenset(")」』】〕)］]、。・,.")
_NO_BREAK_AFTER = frozenset("(「『【〔(［[")
_CLOSING = frozenset(")」』】〕)］]〜～")
_HIRAGANA = re.compile(r"[ぁ-ゖ]")

_parser = budoux.load_default_japanese_parser()
_whole_names: re.Pattern[str] | None = None


def keep_whole(names: Iterable[str]) -> None:
    """作物名などの名前を渡す。その名前の途中では折り返さない。"""
    global _whole_names
    split = sorted(
        {name for name in names if _PLAIN_NAME.fullmatch(name) and len(_parser.parse(name)) > 1},
        key=len,
        reverse=True,
    )
    _whole_names = re.compile("|".join(map(re.escape, split))) if split else None
    _phrase_text.cache_clear()


def _break_positions(text: str) -> list[int]:
    positions: list[int] = []
    start = 0
    chunks = _parser.parse(text)
    for index, chunk in enumerate(chunks[:-1]):
        end = start + len(chunk)
        short = len(chunk) == 1 or len(chunks[index + 1]) == 1
        if not short and text[end] not in _NO_BREAK_BEFORE and text[end - 1] not in _NO_BREAK_AFTER:
            positions.append(end)
        start = end
    if _whole_names is None:
        return positions
    inside = [range(m.start() + 1, m.end()) for m in _whole_names.finditer(text)]
    return [p for p in positions if not any(p in span for span in inside)]


def _beside_japanese(text: str, index: int) -> bool:
    before = index > 0 and _JAPANESE.match(text[index - 1])
    return bool(before or _JAPANESE.match(text[index + 1]))


def _glue(text: str, breaks: frozenset[int]) -> str:
    """文節の途中にある空白と閉じ括弧のあとでは、折り返さないようにする。"""
    out: list[str] = []
    for index, char in enumerate(text):
        after = index + 1
        inside = 0 < after < len(text) and after not in breaks
        if char == " " and inside and index not in breaks and _beside_japanese(text, index):
            out.append(NO_BREAK_SPACE)
        elif char in _CLOSING and inside and _HIRAGANA.match(text[after]):
            out.append(char + JOINER)
        else:
            out.append(char)
        if after in breaks:
            out.append(BREAK)
    return "".join(out)


@cache
def _phrase_text(text: str) -> str:
    text = _NUMBER_AND_COUNTER.sub(NO_BREAK_SPACE, text)
    if not _JAPANESE.search(text):
        return text
    return _glue(text, frozenset(_break_positions(text)))


def phrase_html(html: str) -> str:
    """HTML の本文に折り返しの印を入れる。タグ、スクリプト、コードは変えない。"""
    out: list[str] = []
    skipping: str | None = None
    for piece in _PIECE.split(html):
        tag = _TAG.match(piece)
        if tag:
            name = tag.group(2).lower()
            if skipping is None and not tag.group(1) and name in _SKIPPED:
                skipping = name
            elif tag.group(1) and name == skipping:
                skipping = None
            out.append(piece)
        elif skipping or piece.startswith(("<", "&")):
            out.append(piece)
        else:
            out.append(_phrase_text(piece))
    return "".join(out)


def plain(html: str) -> str:
    """折り返しの印を取り除く。"""
    return html.replace(BREAK, "").replace(JOINER, "").replace(NO_BREAK_SPACE, " ")
