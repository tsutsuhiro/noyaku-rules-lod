"""書き出したページ群を確かめる。

- ページの中のリンクが、実在するファイルと項目を指すこと
- 使えるか調べる画面の判定(JavaScript)が、読み方の実装(Python)と同じ結果を返すこと
"""

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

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
