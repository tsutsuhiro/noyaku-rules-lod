"""元データのファイル(data/source/)を読む。"""

import csv
import json
from pathlib import Path

from noyaku.crops import CropMaster

REGISTER_NUMBER_COLUMN = "登録番号"
CROP_NAME_COLUMN = "作物名称"
PEST_COLUMN = "病害虫雑草"


class SourceFileError(ValueError):
    """元データのファイルの形が想定と違う。"""


def read_applications(path: Path) -> list[dict[str, str]]:
    """適用情報の CSV を、1行 = 1辞書で返す。"""
    with path.open(encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        if reader.fieldnames is None or REGISTER_NUMBER_COLUMN not in reader.fieldnames:
            raise SourceFileError(f"{path} に {REGISTER_NUMBER_COLUMN} の列がない")
        return list(reader)


def count_products(rows: list[dict[str, str]]) -> int:
    """製品の数(登録番号の異なり)。"""
    return len({row[REGISTER_NUMBER_COLUMN] for row in rows})


def load_crop_master(path: Path) -> CropMaster:
    return CropMaster.from_items(json.loads(path.read_text(encoding="utf-8")))
