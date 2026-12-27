"""元データを読んで分かったこと(重なった行、一覧にない名前など)を数える。"""

from collections import Counter
from dataclasses import dataclass
from typing import Any

from noyaku.crops import CropMaster, normalize_name
from noyaku.source_files import CROP_NAME_COLUMN, PEST_COLUMN


@dataclass(frozen=True)
class Findings:
    rows: int  # 元データの適用表の行
    duplicate_rows: int  # 全部の列が同じ行のうち、2行目以降
    unlisted_crop_names: list[str]  # 適用表にあって、作物名の一覧にない作物名
    rows_with_unlisted_crop_name: int
    pest_names_with_two_numbers: list[str]  # 病害虫・雑草の一覧で、番号が2つある名前
    rows_with_such_pest_name: int


def source_findings(
    master: CropMaster, pests: list[dict[str, Any]], rows: list[dict[str, str]]
) -> Findings:
    unique = {tuple(sorted(row.items())) for row in rows}
    unlisted = [
        row[CROP_NAME_COLUMN] for row in rows if master.by_name(row[CROP_NAME_COLUMN]) is None
    ]
    numbers = Counter(normalize_name(pest["pestsName"]) for pest in pests)
    doubled = {name for name, count in numbers.items() if count > 1}
    return Findings(
        rows=len(rows),
        duplicate_rows=len(rows) - len(unique),
        unlisted_crop_names=sorted(set(unlisted)),
        rows_with_unlisted_crop_name=len(unlisted),
        pest_names_with_two_numbers=sorted(doubled),
        rows_with_such_pest_name=sum(
            1 for row in rows if normalize_name(row.get(PEST_COLUMN, "")) in doubled
        ),
    )
