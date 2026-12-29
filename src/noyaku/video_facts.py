"""紹介動画に出す数字を、元データから数えて JSON にする。

使い方: python -m noyaku.video_facts <元データのフォルダ> <作物の名前> <書き出し先の JSON>
"""

import json
import sys
from collections import Counter
from pathlib import Path
from statistics import median
from typing import Any

from noyaku import rules
from noyaku.crops import KIND_BASE_CROP
from noyaku.reach import REACH_OWN, read_pairs, summarize_reach
from noyaku.source_files import REGISTER_NUMBER_COLUMN, load_crop_master, read_applications

PRODUCT_NAME_COLUMN = "農薬の名称"
USE_COLUMN = "用途"


def video_facts(source: Path, crop_name: str) -> dict[str, Any]:
    master = load_crop_master(source / "crops.json")
    rows = read_applications(source / "applications.csv")
    targets = [crop for crop in master.crops if master.kind(crop.code) == KIND_BASE_CROP]
    target = master.by_name(crop_name)
    if target is None:
        raise ValueError(f"作物名の一覧にない: {crop_name}")

    names = []
    counts = {"covering": 0, "excluded": 0, "undecided": 0, "other": 0}
    judgments = 0
    covering_names: Counter[str] = Counter()
    results: Counter[str] = Counter()
    with_exclusion = 0
    for registered in master.crops:
        for crop in targets:
            coverage = rules.relate(master, registered, crop)
            if coverage is None:
                continue
            judgments += 1
            covering_names[crop.code] += coverage.covers
            if coverage.covers:
                results["covering"] += 1
            elif coverage.basis == rules.BASIS_UNINTERPRETED:
                results["undecided"] += 1
            else:
                results["excluded"] += 1
            if crop.code != target.code:
                continue
            if coverage.covers:
                result = "covering"
            elif coverage.basis == rules.BASIS_EXCLUDED:
                result = "excluded"
            elif coverage.basis == rules.BASIS_UNINTERPRETED:
                result = "undecided"
            else:
                result = "other"
            counts[result] += 1
            with_exclusion += coverage.basis == rules.BASIS_GROUP_EXCLUSION
            names.append(
                {
                    "name": registered.name,
                    "result": result,
                    "level": coverage.level,
                    "plain_group": coverage.basis == rules.BASIS_GROUP,
                    "has_crop_name": crop_name in registered.name,
                }
            )
    names.sort(key=lambda n: (n["result"] != "covering", n["level"], len(n["name"]), n["name"]))

    def is_covering(reach: str) -> bool:
        return not reach.endswith("届く登録がない")

    one = summarize_reach(master, rows, [target])
    by_reach: Counter[str] = Counter()
    covered: Counter[str] = Counter()
    own: Counter[str] = Counter()
    both = differ = crop_rows = crop_both = 0
    crop_products: dict[str, bool] = {}
    for pair in read_pairs(master, rows, targets):
        by_reach[pair.reach] += 1
        both += pair.overlap
        differ += pair.readings_differ
        if pair.target.code == target.code:
            crop_rows += pair.rows
            crop_both += pair.overlap
            if is_covering(pair.reach):
                crop_products[pair.product] = pair.reach == REACH_OWN
        covered[pair.target.name] += is_covering(pair.reach)
        own[pair.target.name] += pair.reach == REACH_OWN
    with_pesticides = [name for name, count in covered.items() if count]
    described = {
        row[REGISTER_NUMBER_COLUMN]: (row[PRODUCT_NAME_COLUMN], row[USE_COLUMN]) for row in rows
    }
    return {
        "snapshot": source.name,
        "crop": crop_name,
        "names": names,
        "names_covering": counts["covering"],
        "names_with_crop_name": sum(
            1 for n in names if n["result"] == "covering" and n["has_crop_name"]
        ),
        "names_excluded": counts["excluded"] + counts["other"],
        "names_undecided": counts["undecided"],
        "crop_pesticides": sum(n for reach, n in one.by_reach.items() if is_covering(reach)),
        "crop_pesticides_by_own_name": one.by_reach[REACH_OWN],
        "pairs": sum(n for reach, n in by_reach.items() if is_covering(reach)),
        "pairs_by_own_name": by_reach[REACH_OWN],
        "pairs_related": sum(by_reach.values()),
        # 同じ農薬の適用表に、作物そのものの名前の行と作物群の名前の行の両方がある組
        "pairs_with_both_rows": both,
        "pairs_readings_differ": differ,
        "crop_rows": crop_rows,
        "crop_pesticides_with_both_rows": crop_both,
        # アプリケーションの表の最初の数行(登録番号の小さい順)
        "crop_examples": [
            {
                "number": number,
                "name": described[number][0],
                "use": described[number][1],
                "own_name_row": crop_products[number],
            }
            for number in sorted(crop_products, key=int)[:5]
        ],
        "names_by_kind": dict(Counter(master.kind(crop.code) for crop in master.crops)),
        "judgments_by_result": {key: results[key] for key in ("covering", "excluded", "undecided")},
        "names_covering_max": max(covering_names[crop.code] for crop in targets),
        "names_covering_with_exclusion": with_exclusion,
        "crops": len(targets),
        "names_covering_median": round(median(covering_names[crop.code] for crop in targets)),
        "crops_with_pesticides": len(with_pesticides),
        # 対象になる農薬はあるが、作物の名前の行は1つもない作物
        "crops_without_own_name_row": sorted(name for name in with_pesticides if not own[name]),
        # 対象になる農薬の9割以上が、作物群の名前だけで書かれている作物の数
        "crops_mostly_under_group_names": sum(
            1 for name in with_pesticides if own[name] * 10 <= covered[name]
        ),
        "pesticides": len({row[REGISTER_NUMBER_COLUMN] for row in rows}),
        # 全部の列が同じ行は1行と数える(RDF の適用表の行の数と同じ)
        "rows": len({tuple(sorted(row.items())) for row in rows}),
        "crop_names": len(master.crops),
        "judgments": judgments,
    }


def main(arguments: list[str]) -> int:
    if len(arguments) != 3:
        print(__doc__)
        return 2
    facts = video_facts(Path(arguments[0]), arguments[1])
    Path(arguments[2]).write_text(
        json.dumps(facts, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
