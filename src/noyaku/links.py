"""適用表の作物名から、ほかの語彙へのリンク。

    uv run python -m noyaku.links data/source/2026-12-26 <CVO の Turtle> data/links

相手は農作物語彙体系(CVO、http://cavoc.org/cvo/)。名前が、相手の概念1つの日本語の優先ラベルと
同じときだけつなぐ。別名でしか一致しないもの、優先ラベルか別名で一致する概念が2つ以上あるものは、
つながない(同じ名前の別のものを避ける)。
登録に使う作物名と、相手の概念の範囲が同じとは限らないので、skos:closeMatch にする。

つないだ CVO の概念が skos:closeMatch で示す、CVO の外の資源(AGROVOC、DBpedia Japanese、
NCBI Taxonomy)は、作物名からも rdfs:seeAlso でたどれるようにする。こちらは CVO の対応を
そのまま引いたもので、範囲が同じかは確かめていないので、対応の述語は使わない。
"""

import csv
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from rdflib import Graph, URIRef
from rdflib.namespace import RDFS, SKOS

from noyaku.crops import KIND_BASE_CROP, KIND_BASE_GROUP, CropMaster, normalize_name
from noyaku.rdf import Uris
from noyaku.source_files import load_crop_master

LINKS_FILE = "cvo.csv"
ONWARD_FILE = "via_cvo.csv"
HEADER = ["作物コード", "適用表の作物名", "CVO の URI", "CVO の名前"]
ONWARD_HEADER = ["作物コード", "適用表の作物名", "CVO の URI", "リンク先", "リンク先の URI"]
CVO_NAMESPACE = "http://cavoc.org/cvo/"
# CVO の外の資源の名前(URI の先頭で見分ける)
OUTSIDE = (
    ("http://aims.fao.org/aos/agrovoc/", "AGROVOC"),
    ("http://ja.dbpedia.org/", "DBpedia Japanese"),
    ("https://www.ncbi.nlm.nih.gov/Taxonomy/", "NCBI Taxonomy"),
)
_KATAKANA_TO_HIRAGANA = {code: code - 0x60 for code in range(ord("ァ"), ord("ヶ") + 1)}


@dataclass(frozen=True)
class CropLink:
    code: str
    name: str
    target: str
    target_name: str


@dataclass(frozen=True)
class OnwardLink:
    code: str
    name: str
    via: str
    resource: str
    target: str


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


def onward_links(links: list[CropLink], vocabulary: Graph) -> list[OnwardLink]:
    """つないだ CVO の概念が skos:closeMatch で示す、CVO の外の資源。"""
    found = []
    for link in links:
        for target in vocabulary.objects(URIRef(link.target), SKOS.closeMatch):
            uri = str(target).replace(
                "http://ja.dbpedia.org/page/", "http://ja.dbpedia.org/resource/"
            )
            resource = next((name for prefix, name in OUTSIDE if uri.startswith(prefix)), None)
            if isinstance(target, URIRef) and resource is not None:
                found.append(OnwardLink(link.code, link.name, link.target, resource, uri))
    return sorted(set(found), key=lambda link: (link.code, link.resource, link.target))


def write_onward(links: list[OnwardLink], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(ONWARD_HEADER)
        writer.writerows(
            [link.code, link.name, link.via, link.resource, link.target] for link in links
        )


def read_onward(path: Path) -> list[OnwardLink]:
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.reader(handle))
    if not rows or rows[0] != ONWARD_HEADER:
        raise ValueError(f"{path}: 見出しが違う")
    return [OnwardLink(*row) for row in rows[1:]]


def links_beside(source: Path) -> list[CropLink]:
    """元データのフォルダ data/source/<時点>/ に対する data/links/cvo.csv を読む。なければ空。"""
    path = source.parent.parent / "links" / LINKS_FILE
    return read_links(path) if path.exists() else []


def onward_beside(source: Path) -> list[OnwardLink]:
    """同じく data/links/via_cvo.csv を読む。なければ空。"""
    path = source.parent.parent / "links" / ONWARD_FILE
    return read_onward(path) if path.exists() else []


def build_links(
    uris: Uris, links: list[CropLink], onward: list[OnwardLink] | tuple[()] = ()
) -> Graph:
    graph = Graph()
    graph.bind("skos", SKOS)
    for link in links:
        graph.add((uris.crop(link.code), SKOS.closeMatch, URIRef(link.target)))
    for step in onward:
        graph.add((uris.crop(step.code), RDFS.seeAlso, URIRef(step.target)))
    return graph


def main(arguments: list[str]) -> int:
    if len(arguments) != 3:
        print("使い方: python -m noyaku.links <元データのフォルダ> <CVO の Turtle> <書き出し先>")
        return 2
    master = load_crop_master(Path(arguments[0]) / "crops.json")
    vocabulary = Graph().parse(arguments[1], format="turtle")
    links = match_crop_vocabulary(master, vocabulary)
    onward = onward_links(links, vocabulary)
    write_links(links, Path(arguments[2]) / LINKS_FILE)
    write_onward(onward, Path(arguments[2]) / ONWARD_FILE)
    print(f"CVO へ {len(links):,} 件、CVO を通じて {len(onward):,} 件")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
