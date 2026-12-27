"""2つの時点の元データを比べる。

    uv run python -m noyaku.changes data/source/2026-12-26 data/source/<新しい時点>

適用情報の行には番号がないので、行の内容で同じかどうかを見る。
内容が1か所でも変わった行は、古い行がなくなり、新しい行が加わったものとして数える。
"""

import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from noyaku.rdf import application_id
from noyaku.source_files import load_crop_master, read_applications


@dataclass(frozen=True)
class Changes:
    old: str
    new: str
    products_added: list[str]
    products_removed: list[str]
    rows_added: dict[str, int]  # 登録番号ごとの、加わった行の数
    rows_removed: dict[str, int]
    crop_items_added: list[tuple[str, str]]  # (作物コード, 名前)
    crop_items_removed: list[tuple[str, str]]

    @property
    def is_empty(self) -> bool:
        return not (
            self.products_added
            or self.products_removed
            or self.rows_added
            or self.rows_removed
            or self.crop_items_added
            or self.crop_items_removed
        )


def _row_ids(folder: Path) -> set[str]:
    return {application_id(row) for row in read_applications(folder / "applications.csv")}


def _per_product(identifiers: set[str]) -> dict[str, int]:
    counts = Counter(identifier.split("-")[0] for identifier in identifiers)
    return dict(sorted(counts.items(), key=lambda item: int(item[0])))


def _crop_items(folder: Path) -> set[tuple[str, str]]:
    return {(crop.code, crop.name) for crop in load_crop_master(folder / "crops.json").crops}


def compare_snapshots(old: Path, new: Path) -> Changes:
    old_rows, new_rows = _row_ids(old), _row_ids(new)
    old_products = {identifier.split("-")[0] for identifier in old_rows}
    new_products = {identifier.split("-")[0] for identifier in new_rows}
    old_crops, new_crops = _crop_items(old), _crop_items(new)
    return Changes(
        old=old.name,
        new=new.name,
        products_added=sorted(new_products - old_products, key=int),
        products_removed=sorted(old_products - new_products, key=int),
        rows_added=_per_product(new_rows - old_rows),
        rows_removed=_per_product(old_rows - new_rows),
        crop_items_added=sorted(new_crops - old_crops),
        crop_items_removed=sorted(old_crops - new_crops),
    )


def main(arguments: list[str]) -> int:
    if len(arguments) != 2:
        print("使い方: python -m noyaku.changes <古い時点のフォルダ> <新しい時点のフォルダ>")
        return 2
    changes = compare_snapshots(Path(arguments[0]), Path(arguments[1]))
    print(f"{changes.old} → {changes.new}")
    if changes.is_empty:
        print("違いはありません")
        return 0
    print(f"加わった製品 {len(changes.products_added)}: {changes.products_added}")
    print(f"なくなった製品 {len(changes.products_removed)}: {changes.products_removed}")
    print(f"加わった行 {sum(changes.rows_added.values()):,}({len(changes.rows_added)} 製品)")
    print(f"なくなった行 {sum(changes.rows_removed.values()):,}({len(changes.rows_removed)} 製品)")
    print(f"加わった作物項目 {len(changes.crop_items_added)}: {changes.crop_items_added}")
    print(f"なくなった作物項目 {len(changes.crop_items_removed)}: {changes.crop_items_removed}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
