"""紹介動画に出す数字を、元データから数えて JSON にする。

使い方: python -m noyaku.video_facts <元データのフォルダ> <作物の名前> <書き出し先の JSON>
"""

import json
import sys
from pathlib import Path
from typing import Any

from noyaku import rules
from noyaku.crops import KIND_BASE_CROP
from noyaku.reach import REACH_OWN, summarize_reach
from noyaku.source_files import REGISTER_NUMBER_COLUMN, load_crop_master, read_applications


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
    for registered in master.crops:
        for crop in targets:
            coverage = rules.relate(master, registered, crop)
            if coverage is None:
                continue
            judgments += 1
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
    everything = summarize_reach(master, rows, targets)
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
        "pairs": sum(n for reach, n in everything.by_reach.items() if is_covering(reach)),
        "pairs_by_own_name": everything.by_reach[REACH_OWN],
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
