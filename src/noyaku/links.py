"""作物項目から、外の語彙へのリンク。

    uv run python -m noyaku.links data/source/2026-12-26 <CVO の Turtle> data/links/cvo.csv

相手は農作物語彙体系(CVO、http://cavoc.org/cvo/)。名前が、相手の概念1つの日本語の優先ラベルと
同じときだけつなぐ。別名でしか一致しないもの、優先ラベルか別名で一致する概念が2つ以上あるものは、
つながない(同じ名前の別のものを避ける)。
登録に使う作物名と、相手の概念の範囲が同じとは限らないので、skos:closeMatch にする。
"""

import csv
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from rdflib import Graph, URIRef
from rdflib.namespace import SKOS

from noyaku.crops import KIND_BASE_CROP, KIND_BASE_GROUP, CropMaster, normalize_name
from noyaku.rdf import Uris
from noyaku.source_files import load_crop_master

LINKS_FILE = "cvo.csv"
HEADER = ["作物コード", "作物項目の名前", "CVO の URI", "CVO の名前"]
_KATAKANA_TO_HIRAGANA = {code: code - 0x60 for code in range(ord("ァ"), ord("ヶ") + 1)}


@dataclass(frozen=True)
class CropLink:
    code: str
    name: str
    target: str
    target_name: str


def comparable_name(name: str) -> str:
    """全角と半角、ひらがなとカタカナの違いをなくした名前。"""
    return normalize_name(name).translate(_KATAKANA_TO_HIRAGANA)


def match_crop_vocabulary(master: CropMaster, vocabulary: Graph) -> list[CropLink]:
    concepts: dict[str, dict[str, str]] = defaultdict(dict)
    named: dict[str, set[str]] = defaultdict(set)
    for predicate in (SKOS.prefLabel, SKOS.altLabel):
        for concept, label in vocabulary.subject_objects(predicate):
            if label.language != "ja":
                continue
            named[comparable_name(str(label))].add(str(concept))
            if predicate == SKOS.prefLabel:
                concepts[comparable_name(str(label))][str(concept)] = str(label)
    links = []
    for crop in master.crops:
        if master.kind(crop.code) not in (KIND_BASE_CROP, KIND_BASE_GROUP):
            continue
        found = concepts.get(comparable_name(crop.name), {})
        if len(found) == 1 and len(named[comparable_name(crop.name)]) == 1:
            ((target, target_name),) = found.items()
            links.append(CropLink(crop.code, crop.name, target, target_name))
    return links


def write_links(links: list[CropLink], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(HEADER)
        writer.writerows(
            [link.code, link.name, link.target, link.target_name]
            for link in sorted(links, key=lambda link: link.code)
        )


def read_links(path: Path) -> list[CropLink]:
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.reader(handle))
    if not rows or rows[0] != HEADER:
        raise ValueError(f"{path}: 見出しが違う")
    return [CropLink(*row) for row in rows[1:]]


def links_beside(source: Path) -> list[CropLink]:
    """元データのフォルダ data/source/<時点>/ に対する data/links/cvo.csv を読む。なければ空。"""
    path = source.parent.parent / "links" / LINKS_FILE
    return read_links(path) if path.exists() else []


def build_links(uris: Uris, links: list[CropLink]) -> Graph:
    graph = Graph()
    graph.bind("skos", SKOS)
    for link in links:
        graph.add((uris.crop(link.code), SKOS.closeMatch, URIRef(link.target)))
    return graph


def main(arguments: list[str]) -> int:
    if len(arguments) != 3:
        print("使い方: python -m noyaku.links <元データのフォルダ> <CVO の Turtle> <書き出し先>")
        return 2
    master = load_crop_master(Path(arguments[0]) / "crops.json")
    links = match_crop_vocabulary(master, Graph().parse(arguments[1], format="turtle"))
    write_links(links, Path(arguments[2]))
    print(f"{len(links):,} 件")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
