"""作物項目の名前の分解と、作物体系(階層・除外)。通信はしない。

作物コードは、農薬登録情報提供システムが検索に用いている18桁のコード。
先頭14桁が分類(2桁ずつ7段)、末尾4桁が枝番。枝番 0000 が基本の項目。
"""

import unicodedata
from dataclasses import dataclass
from typing import Any

KIND_BASE_GROUP = "基本の作物群"
KIND_BASE_CROP = "基本の個別作物"
KIND_EXCLUSION = "除外付き"
KIND_CONDITION = "条件付き"
KIND_EXCLUSION_WITH_CONDITION = "条件と除外付き"
KIND_ALIAS = "別名・旧作物群・品種"
KIND_UNINTERPRETED = "解釈未確定"

CLASS_DIGITS = 14
BASE_BRANCH = "0000"
EXCLUSION_SUFFIX = "を除く"
PROVISO = "ただし"
LIST_SEPARATOR = "、"
_OPEN_TO_CLOSE = {"(": ")", "[": "]"}


def normalize_name(name: str) -> str:
    """半角カナ・全角括弧などの表記のゆれをそろえる(NFKC)。"""
    return unicodedata.normalize("NFKC", name).strip()


def split_top_level(text: str, separator: str = LIST_SEPARATOR) -> list[str]:
    """括弧の外にある区切りだけで分ける。"""
    parts: list[str] = []
    depth = 0
    current: list[str] = []
    for char in text:
        if char in _OPEN_TO_CLOSE:
            depth += 1
        elif char in _OPEN_TO_CLOSE.values():
            depth -= 1
        if char == separator and depth == 0:
            parts.append("".join(current).strip())
            current = []
        else:
            current.append(char)
    parts.append("".join(current).strip())
    return parts


def _split_groups(name: str) -> tuple[str, list[tuple[str, str]]]:
    """名前を、頭と、いちばん外側の括弧の中身(括弧の種類つき)に分ける。"""
    head: list[str] = []
    groups: list[tuple[str, str]] = []
    depth = 0
    opener = ""
    current: list[str] = []
    for char in name:
        if char in _OPEN_TO_CLOSE:
            if depth == 0:
                opener = char
                current = []
            else:
                current.append(char)
            depth += 1
        elif char in _OPEN_TO_CLOSE.values() and depth > 0:
            depth -= 1
            if depth == 0:
                groups.append((opener, "".join(current)))
            else:
                current.append(char)
        elif depth == 0:
            head.append(char)
        else:
            current.append(char)
    return "".join(head).strip(), groups


def _outside_nested(text: str) -> str:
    """入れ子の括弧の中を除いた文字列。"""
    kept: list[str] = []
    depth = 0
    for char in text:
        if char in _OPEN_TO_CLOSE:
            depth += 1
        elif char in _OPEN_TO_CLOSE.values():
            depth -= 1
        elif depth == 0:
            kept.append(char)
    return "".join(kept)


@dataclass(frozen=True)
class ParsedCropName:
    head: str
    conditions: tuple[str, ...]
    exclusions: tuple[str, ...]
    uninterpreted: bool


def parse_crop_name(name: str) -> ParsedCropName:
    """作物項目の名前を、頭・条件・除外される語に分ける。

    読み方を決められない型(品種の除外など)は uninterpreted とし、条件も除外も返さない。
    """
    head, groups = _split_groups(normalize_name(name))
    conditions: list[str] = []
    exclusions: list[str] = []
    for opener, content in groups:
        if content.endswith(EXCLUSION_SUFFIX):
            if opener != "(":
                return ParsedCropName(head, (), (), True)
            tokens = split_top_level(content[: -len(EXCLUSION_SUFFIX)])
            if PROVISO in tokens:
                index = tokens.index(PROVISO)
                conditions.extend(tokens[:index])
                exclusions.extend(tokens[index + 1 :])
            else:
                exclusions.extend(tokens)
        elif EXCLUSION_SUFFIX in _outside_nested(content):
            return ParsedCropName(head, (), (), True)
        else:
            conditions.append(content)
    if any(not term for term in (*conditions, *exclusions)):
        return ParsedCropName(head, (), (), True)
    return ParsedCropName(head, tuple(conditions), tuple(exclusions), False)


@dataclass(frozen=True)
class Crop:
    code: str
    name: str
    raw_name: str
    synonyms: tuple[str, ...]

    @property
    def branch(self) -> str:
        return self.code[CLASS_DIGITS:]

    @property
    def is_base(self) -> bool:
        return self.branch == BASE_BRANCH


class CropMaster:
    def __init__(self, crops: list[Crop]) -> None:
        self.crops = crops
        self.by_code = {crop.code: crop for crop in crops}
        self._by_name: dict[str, Crop] = {}
        for crop in sorted(crops, key=lambda crop: (not crop.is_base, crop.code)):
            self._by_name.setdefault(crop.name, crop)

    @classmethod
    def from_items(cls, items: list[dict[str, Any]]) -> "CropMaster":
        return cls(
            [
                Crop(
                    code=item["cropsNameCode"],
                    name=normalize_name(item["cropsName"]),
                    raw_name=item["cropsName"],
                    synonyms=tuple(normalize_name(name) for name in item.get("synonymNames", [])),
                )
                for item in items
            ]
        )

    def by_name(self, name: str) -> Crop | None:
        """名前から項目を引く。同じ名前が複数あれば、基本の項目を優先する。"""
        return self._by_name.get(normalize_name(name))

    def base_of(self, code: str) -> Crop | None:
        """同じ分類の、枝番 0000 の項目。"""
        return self.by_code.get(code[:CLASS_DIGITS] + BASE_BRANCH)

    def ancestor_groups(self, code: str) -> list[Crop]:
        """上位の基本の作物群を、近い順に返す。"""
        class_part = code[:CLASS_DIGITS]
        own_base = class_part + BASE_BRANCH
        found: list[Crop] = []
        for digits in range(CLASS_DIGITS - 2, 0, -2):
            candidate = class_part[:digits] + "0" * (CLASS_DIGITS - digits) + BASE_BRANCH
            crop = self.by_code.get(candidate)
            if crop is not None and candidate != own_base and crop not in found:
                found.append(crop)
        return found

    def kind(self, code: str) -> str:
        crop = self.by_code[code]
        if crop.is_base:
            is_group = code[CLASS_DIGITS - 2 : CLASS_DIGITS] == "00"
            return KIND_BASE_GROUP if is_group else KIND_BASE_CROP
        base = self.base_of(code)
        if base is None:
            return KIND_UNINTERPRETED
        parsed = parse_crop_name(crop.name)
        base_parsed = parse_crop_name(base.name)
        if parsed.uninterpreted or base_parsed.uninterpreted:
            return KIND_UNINTERPRETED
        if parsed.head != base_parsed.head:
            return KIND_UNINTERPRETED if parsed.exclusions else KIND_ALIAS
        if any(condition not in parsed.conditions for condition in base_parsed.conditions):
            return KIND_UNINTERPRETED
        extra = [c for c in parsed.conditions if c not in base_parsed.conditions]
        if parsed.exclusions:
            return KIND_EXCLUSION_WITH_CONDITION if extra else KIND_EXCLUSION
        return KIND_CONDITION if extra else KIND_ALIAS

    def resolve_exclusions(self, code: str) -> tuple[list[Crop], list[str]]:
        """除外される語を作物項目に解決する。解決できない語は捨てずに返す。"""
        resolved: list[Crop] = []
        unresolved: list[str] = []
        for term in parse_crop_name(self.by_code[code].name).exclusions:
            crop = self.by_name(term)
            if crop is None:
                unresolved.append(term)
            else:
                resolved.append(crop)
        return resolved, unresolved
