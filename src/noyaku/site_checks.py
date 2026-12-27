"""書き出したページ群を確かめる。

- ページの中のリンクが、実在するファイルと項目を指すこと
- 使えるか調べる画面の判定(JavaScript)が、読み方の実装(Python)と同じ結果を返すこと
"""

import json
import os
import random
import re
import shutil
import subprocess
import tempfile
from collections import defaultdict
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path

from noyaku.crops import KIND_BASE_CROP, CropMaster
from noyaku.rdf import Uris, application_id
from noyaku.rules import MODE_PER_PEST, MODE_STRICT, judge_product
from noyaku.source_files import CROP_NAME_COLUMN, REGISTER_NUMBER_COLUMN

SEED = 20261226
_HREF = re.compile(r'href="([^"]+)"')
_ID = re.compile(r'\bid="([^"]+)"')


class SiteCheckError(Exception):
    pass


@dataclass
class LinkCheck:
    pages: int = 0
    links: int = 0
    with_anchor: int = 0
    broken: list[str] = field(default_factory=list)


def check_links(out: Path, only: Path | None = None, skip: Path | None = None) -> LinkCheck:
    """内部リンクを全部たどる。only はそのページだけ、skip はそのページ以外を見る。"""
    result = LinkCheck()
    ids: dict[str, set[str]] = {}
    for page in [only] if only else sorted(out.rglob("*.html")):
        if page == skip:
            continue
        result.pages += 1
        text = page.read_text(encoding="utf-8")
        for href in set(_HREF.findall(text)):
            if href.startswith(("http://", "https://")):
                continue
            target, _, fragment = href.partition("#")
            file = target.partition("?")[0]
            path = os.path.normpath(page.parent / file) if file else str(page)
            result.links += 1
            if not os.path.isfile(path):
                result.broken.append(f"{page.relative_to(out)}: {href}")
                continue
            if fragment:
                result.with_anchor += 1
                if path not in ids:
                    ids[path] = set(_ID.findall(Path(path).read_text(encoding="utf-8")))
                if fragment not in ids[path]:
                    result.broken.append(f"{page.relative_to(out)}: {href}")
    return result


@dataclass
class ScreenCheck:
    pairs: int
    rows: int
    different: list[tuple[str, str]]


def sample_pairs(
    master: CropMaster, rows: list[dict[str, str]], size: int, seed: int = SEED
) -> list[tuple[str, str]]:
    """製品と個別の作物の組を選ぶ。半分は無作為、半分はその製品が登録を持つ作物から。"""
    by_product: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        by_product[row[REGISTER_NUMBER_COLUMN]].append(row)
    numbers = sorted(by_product)
    targets = [c.code for c in master.crops if master.kind(c.code) == KIND_BASE_CROP]
    if len(numbers) * len(targets) <= size:
        return [(number, code) for number in numbers for code in targets]
    chooser = random.Random(seed)
    pairs = {(chooser.choice(numbers), chooser.choice(targets)) for _ in range(size // 2)}
    for _ in range(size // 2):
        number = chooser.choice(numbers)
        crop = master.by_name(chooser.choice(by_product[number])[CROP_NAME_COLUMN])
        if crop is not None and crop.code in targets:
            pairs.add((number, crop.code))
    return sorted(pairs)


def expected_rows(
    uris: Uris, master: CropMaster, rows: list[dict[str, str]], pair: tuple[str, str]
) -> list[list[str]]:
    """規則をそのまま当てた結果。画面の出す形に合わせる。"""
    number, code = pair
    own = [row for row in rows if row[REGISTER_NUMBER_COLUMN] == number]
    strict = judge_product(master, own, master.by_code[code], MODE_STRICT)
    per_pest = judge_product(master, own, master.by_code[code], MODE_PER_PEST)
    found = {
        (str(uris.application(application_id(row))), s.status, p.status)
        for row, s, p in zip(own, strict, per_pest, strict=True)
        if s.status is not None
    }
    return [list(item) for item in sorted(found)]


def run_screen(out: Path, pairs: list[tuple[str, str]]) -> list[dict] | None:
    """画面の読み方を、書き出した JSON-LD に当てる。node がなければ None。"""
    node = shutil.which("node")
    if node is None:
        return None
    package = resources.files("noyaku")
    with (
        resources.as_file(package.joinpath("tools", "judge_cases.mjs")) as runner,
        resources.as_file(package.joinpath("web", "judge.js")) as judge,
        tempfile.TemporaryDirectory() as folder,
    ):
        cases = Path(folder) / "cases.json"
        cases.write_text(json.dumps(pairs), encoding="utf-8")
        done = subprocess.run(
            [node, str(runner), str(judge), str(out), str(cases)],
            capture_output=True,
            text=True,
            check=True,
        )
    return json.loads(done.stdout)


def compare_screen(
    uris: Uris, master: CropMaster, rows: list[dict[str, str]], out: Path, size: int = 800
) -> ScreenCheck | None:
    pairs = sample_pairs(master, rows, size)
    results = run_screen(out, pairs)
    if results is None:
        return None
    by_product: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        by_product[row[REGISTER_NUMBER_COLUMN]].append(row)
    check = ScreenCheck(len(pairs), 0, [])
    for pair, result in zip(pairs, results, strict=True):
        expected = expected_rows(uris, master, by_product[pair[0]], pair)
        check.rows += len(expected)
        if result["rows"] != expected:
            check.different.append(pair)
    return check
