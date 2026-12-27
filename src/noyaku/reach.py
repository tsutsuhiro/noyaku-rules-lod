"""作物と製品の組について、登録がどの経路で届くかを数える。"""

import sys
from collections import Counter, defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from noyaku.crops import KIND_BASE_CROP, Crop, CropMaster
from noyaku.rules import (
    BASIS_EXCLUDED,
    BASIS_GROUP,
    BASIS_GROUP_CONDITION,
    BASIS_GROUP_EXCLUSION,
    BASIS_UNINTERPRETED,
    MODE_PER_PEST,
    MODE_STRICT,
    STATUS_APPLIES,
    Coverage,
    judge_product,
    relate,
)
from noyaku.source_files import (
    CROP_NAME_COLUMN,
    REGISTER_NUMBER_COLUMN,
    load_crop_master,
    read_applications,
)

# 届く登録がある組の区分(上にあるものを優先する)
REACH_OWN = "作物そのものの登録がある"
REACH_BASIC_GROUP = "基本の作物群の登録で届く"
REACH_EXCLUSION_GROUP_ONLY = "除外付きの作物群の登録だけで届く"
REACH_CONDITION_GROUP_ONLY = "条件付きの作物群の登録だけで届く"
REACH_OLD_GROUP_ONLY = "旧作物群・旧分類の登録だけで届く"
# 届く登録がない組の区分
REACH_UNINTERPRETED_ONLY = "解釈未確定の行があり、届く登録がない"
REACH_EXCLUDED_ONLY = "除外に該当し、届く登録がない"
REACH_NOT_EXTENDED_ONLY = "別名・品種名での登録だけで、届く登録がない"


def classify_pair(coverages: list[Coverage]) -> str:
    """1つの作物と1つの製品について、関係のある行の読みから組の区分を決める。"""
    if not coverages:
        raise ValueError("関係のある行がない組は区分しない")
    covering = [coverage for coverage in coverages if coverage.covers]
    bases = {coverage.basis for coverage in covering}
    if any(coverage.level == 0 for coverage in covering):
        return REACH_OWN
    if BASIS_GROUP in bases:
        return REACH_BASIC_GROUP
    if BASIS_GROUP_EXCLUSION in bases:
        return REACH_EXCLUSION_GROUP_ONLY
    if BASIS_GROUP_CONDITION in bases:
        return REACH_CONDITION_GROUP_ONLY
    if covering:
        return REACH_OLD_GROUP_ONLY
    all_bases = {coverage.basis for coverage in coverages}
    if BASIS_UNINTERPRETED in all_bases:
        return REACH_UNINTERPRETED_ONLY
    if BASIS_EXCLUDED in all_bases:
        return REACH_EXCLUDED_ONLY
    return REACH_NOT_EXTENDED_ONLY


@dataclass(frozen=True)
class ReachSummary:
    targets: int
    pairs: int  # 関係のある行が1つ以上ある、作物と製品の組
    by_reach: Counter
    own_and_group_overlap: int  # 作物そのものの登録と、作物群経由の登録の両方がある組
    readings_differ: int  # そのうち、優先の2つの読みで行ごとの結果が違う組
    rows_with_unknown_crop: int  # 作物名が作物の一覧にない行


@dataclass(frozen=True)
class PairReading:
    target: Crop
    product: str
    reach: str  # REACH_* の区分
    overlap: bool  # 作物そのものの登録と、作物群経由の登録の両方がある
    readings_differ: bool  # そのとき、優先の2つの読みで行ごとの結果が違う
    rows: int = 0  # 関係のある行の数
    followed: int = 0  # 適用表全体で比べたとき、従う行の数
    followed_per_pest: int = 0  # 病害虫・雑草ごとに比べたとき、従う行の数


def read_pairs(
    master: CropMaster, rows: list[dict[str, str]], targets: list[Crop]
) -> Iterator[PairReading]:
    """関係のある行が1つ以上ある、作物と製品の組を、作物の順・製品の番号の順に返す。"""
    rows_by_product: dict[str, list[dict[str, str]]] = defaultdict(list)
    products_by_crop: dict[str, set[str]] = defaultdict(set)
    seen: set[frozenset[tuple[str, str]]] = set()
    for row in rows:
        content = frozenset(row.items())
        if content in seen:  # 全部の列が同じ行は、1行として読む
            continue
        seen.add(content)
        rows_by_product[row[REGISTER_NUMBER_COLUMN]].append(row)
        crop = master.by_name(row[CROP_NAME_COLUMN])
        if crop is not None:
            products_by_crop[crop.code].add(row[REGISTER_NUMBER_COLUMN])
    registered_crops = [master.by_code[code] for code in products_by_crop]
    for target in targets:
        products: set[str] = set()
        for registered in registered_crops:
            if relate(master, registered, target) is not None:
                products |= products_by_crop[registered.code]
        for product in sorted(products, key=int):
            product_rows = rows_by_product[product]
            strict = judge_product(master, product_rows, target, MODE_STRICT)
            coverages = [verdict.coverage for verdict in strict if verdict.coverage is not None]
            covering_levels = {coverage.level for coverage in coverages if coverage.covers}
            overlap = 0 in covering_levels and len(covering_levels) > 1
            per_pest = strict
            if len(covering_levels) > 1:
                per_pest = judge_product(master, product_rows, target, MODE_PER_PEST)
            differ = overlap and [v.status for v in strict] != [v.status for v in per_pest]
            yield PairReading(
                target,
                product,
                classify_pair(coverages),
                overlap,
                differ,
                len(coverages),
                sum(1 for verdict in strict if verdict.status == STATUS_APPLIES),
                sum(1 for verdict in per_pest if verdict.status == STATUS_APPLIES),
            )


def summarize_reach(
    master: CropMaster, rows: list[dict[str, str]], targets: list[Crop]
) -> ReachSummary:
    unknown = sum(1 for row in rows if master.by_name(row[CROP_NAME_COLUMN]) is None)
    by_reach: Counter = Counter()
    pairs = overlap = differ = 0
    for pair in read_pairs(master, rows, targets):
        pairs += 1
        by_reach[pair.reach] += 1
        overlap += pair.overlap
        differ += pair.readings_differ
    return ReachSummary(len(targets), pairs, by_reach, overlap, differ, unknown)


def main(source_dir: Path) -> None:
    master = load_crop_master(source_dir / "crops.json")
    rows = read_applications(source_dir / "applications.csv")
    targets = [crop for crop in master.crops if master.kind(crop.code) == KIND_BASE_CROP]
    summary = summarize_reach(master, rows, targets)
    print(f"基本の個別作物 {summary.targets} / 作物と製品の組 {summary.pairs}")
    for reach, count in summary.by_reach.most_common():
        print(f"{count:8d}  {reach}")
    print(f"作物そのものの登録と作物群経由の登録が重なる組 {summary.own_and_group_overlap}")
    print(f"  うち、優先の2つの読みで結果が違う組 {summary.readings_differ}")
    print(f"作物名が作物の一覧にない行 {summary.rows_with_unknown_crop}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
