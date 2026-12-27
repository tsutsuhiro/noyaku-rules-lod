"""URI を開いたときに返す文書(HTML、Turtle、JSON-LD)を書き出す。

    uv run python -m noyaku.site data/source/2026-12-26 site

文書になるのは、作物項目・病害虫雑草・製品・語彙・データの説明。
`<URI の先頭>crop/<作物コード>` を開くと `crop/<作物コード>.html` が返り、
同じ場所の `.ttl` と `.jsonld` が、同じ内容の RDF になる。
"""

import json
import shutil
import sys
from collections import defaultdict
from collections.abc import Iterable
from html import escape
from importlib import resources
from pathlib import Path
from typing import Any

from rdflib import RDF, RDFS, Graph, Literal, URIRef
from rdflib.namespace import DCTERMS, SKOS

from noyaku import crops as crop_kinds
from noyaku.build_rdf import describe, write_dataset
from noyaku.english_page import FILE_NAME as ENGLISH_FILE
from noyaku.english_page import english_page
from noyaku.front_page import count_facts, front_page
from noyaku.links import build_links, links_beside
from noyaku.rdf import (
    BASIS_SLUGS,
    DEFAULT_BASE,
    SOURCE_SYSTEM,
    Triple,
    Uris,
    build_applications,
    build_crops,
    build_pests,
    build_products,
    build_reach,
    build_vocabulary,
)
from noyaku.site_checks import SiteCheckError, check_links, compare_screen
from noyaku.source_files import load_crop_master, read_applications
from noyaku.verify_page import FILE_NAME as VERIFY_FILE
from noyaku.verify_page import verify_page

SITE_TITLE = "農薬登録の内容と読み方の規則"
WEB_FILES = ("check.html", "check.js", "judge.js")
NOTICE = (
    "「農薬登録情報提供システム」(農林水産省)の情報を編集・加工して作成したものです。"
    "農林水産省が作成・保証したものではありません。"
    "示しているのは登録上の根拠で、使用の可否ではありません。"
    "農薬を使うときは、必ず製品のラベルで確かめてください。"
)
STYLE = """
body{font-family:system-ui,sans-serif;line-height:1.6;margin:0 auto;max-width:72rem;
padding:1rem;color:#1a1a1a}
h1{font-size:1.5rem;margin:.5rem 0}
h2{font-size:1.15rem;margin-top:2rem;border-bottom:1px solid #ccc}
table{border-collapse:collapse;width:100%;font-size:.9rem}
th,td{border:1px solid #ccc;padding:.25rem .5rem;text-align:left;vertical-align:top}
th{background:#f3f3f3}.scroll{overflow-x:auto}
.uri{font-family:ui-monospace,monospace;font-size:.85rem;word-break:break-all}
.notice{background:#fff7e0;border:1px solid #e0c060;padding:.5rem .75rem;font-size:.9rem}
nav,footer{font-size:.9rem}footer{margin-top:3rem;border-top:1px solid #ccc;padding-top:.5rem}
tr:target{background:#e8f2ff}
"""
_BUILT_IN_LABELS = {
    str(RDF.type): "種類",
    str(SKOS.prefLabel): "名前",
    str(SKOS.altLabel): "別の書き方",
    str(SKOS.notation): "番号",
    str(SKOS.broader): "上位の作物群",
    str(SKOS.closeMatch): "近い意味の、外の語彙の概念",
    str(SKOS.Concept): "概念",
    str(SKOS.inScheme): "属する体系",
    str(SKOS.topConceptOf): "最上位",
    str(SKOS.definition): "説明",
    str(RDFS.label): "名前",
    str(RDFS.comment): "説明",
    str(RDFS.isDefinedBy): "定義している語彙",
    str(DCTERMS.title): "題",
    str(DCTERMS.description): "説明",
    str(DCTERMS.issued): "時点",
    str(DCTERMS.license): "利用条件",
    str(DCTERMS.source): "出典",
    str(DCTERMS.isPartOf): "含む文書",
    str(DCTERMS.conformsTo): "出典の利用規約",
}
_LABEL_PROPERTIES = (SKOS.prefLabel, RDFS.label, DCTERMS.title)


def document_of(uri: str) -> str:
    return uri.split("#", 1)[0]


def file_stem(path: str) -> str:
    """文書の場所から、拡張子を除いたファイルの場所を作る。/ で終わる場所は index。"""
    return path + "index" if path == "" or path.endswith("/") else path


class Site:
    def __init__(self, uris: Uris, snapshot: str, triples: Iterable[Triple]) -> None:
        self.uris = uris
        self.snapshot = snapshot
        self.by_document: dict[str, list[Triple]] = defaultdict(list)
        self.labels: dict[str, str] = dict(_BUILT_IN_LABELS)
        self.incoming: dict[tuple[str, str], list[str]] = defaultdict(list)
        vocab = uris.vocab
        for triple in triples:
            subject, predicate, value = triple
            self.by_document[document_of(str(subject))].append(triple)
            if predicate in _LABEL_PROPERTIES and getattr(value, "language", None) in ("ja", None):
                self.labels.setdefault(str(subject), str(value))
            if predicate in (vocab.registeredAs, vocab.crop, vocab.pest):
                self.incoming[(str(predicate), str(value))].append(str(subject))

    def path_of(self, uri: str) -> str | None:
        """この場所に置く文書なら、先頭からの相対の場所。外の URI なら None。"""
        if not uri.startswith(self.uris.base):
            return None
        return uri[len(self.uris.base) :]

    def link(self, uri: str, depth: int, text: str | None = None) -> str:
        shown = escape(text if text is not None else self.labels.get(uri, uri))
        path = self.path_of(uri)
        if path is None:
            return f'<a href="{escape(uri)}">{shown}</a>'
        document, _, fragment = path.partition("#")
        is_document = self.uris.base + document in self.by_document
        href = "../" * depth + (file_stem(document) + ".html" if is_document else document)
        return f'<a href="{escape(href + ("#" + fragment if fragment else ""))}">{shown}</a>'

    def value(self, value: Any, depth: int) -> str:
        if isinstance(value, URIRef):
            return self.link(str(value), depth)
        if isinstance(value, Literal) and value.datatype is not None and value.value is True:
            return "はい"
        if isinstance(value, Literal) and value.datatype is not None and value.value is False:
            return "いいえ"
        return escape(str(value))

    def property_table(self, subject: str, triples: list[Triple], depth: int) -> str:
        grouped: dict[str, list[str]] = defaultdict(list)
        for s, predicate, value in triples:
            if str(s) == subject:
                grouped[str(predicate)].append(self.value(value, depth))
        rows = "".join(
            f"<tr><th>{escape(self.labels.get(p, p))}</th><td>{'<br>'.join(sorted(v))}</td></tr>"
            for p, v in sorted(grouped.items(), key=lambda item: self.labels.get(item[0], item[0]))
        )
        return f"<table>{rows}</table>"

    def item_table(self, subject: str, triples: list[Triple], depth: int) -> str:
        """文書の中の項目(# 付きの URI)を、1行に1項目の表にする。"""
        items: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
        for s, predicate, value in triples:
            if str(s) != subject and predicate != RDF.type:
                items[str(s)][str(predicate)].append(self.value(value, depth))
        if not items:
            return ""
        columns = sorted(
            {p for cells in items.values() for p in cells}, key=lambda p: self.labels.get(p, p)
        )
        head = "".join(f"<th>{escape(self.labels.get(p, p))}</th>" for p in columns)
        body = "".join(
            f'<tr id="{escape(uri.split("#", 1)[1])}">'
            + "".join(f"<td>{'<br>'.join(sorted(cells.get(p, [])))}</td>" for p in columns)
            + "</tr>"
            for uri, cells in sorted(items.items())
        )
        return f'<div class="scroll"><table><tr>{head}</tr>{body}</table></div>'

    def incoming_list(self, predicate: URIRef, subject: str, depth: int, by_document: bool) -> str:
        sources = self.incoming.get((str(predicate), subject), [])
        targets = sorted({document_of(s) if by_document else s for s in sources})
        if not targets:
            return ""
        links = "".join(f"<li>{self.link(t, depth, self._incoming_text(t))}</li>" for t in targets)
        return f"<p>{len(targets):,} 件</p><ul>{links}</ul>"

    def _incoming_text(self, uri: str) -> str:
        document = document_of(uri)
        label = self.labels.get(document, document)
        number = document.rsplit("/", 1)[-1]
        return f"{label}({number})" if "/product/" in document else label

    def page(self, subject: str, triples: list[Triple]) -> str:
        path = self.path_of(subject) or ""
        depth = path.count("/")
        name = file_stem(path).rsplit("/", 1)[-1]
        vocab = self.uris.vocab
        title = self.labels.get(subject, subject)
        sections = [f"<h2>この URI が表すもの</h2>{self.property_table(subject, triples, depth)}"]
        items = self.item_table(subject, triples, depth)
        if items:
            heading = {
                "crop": "この作物に関係する登録名(登録が及ぶか、及ばないか)",
                "product": "適用情報",
            }.get(path.split("/", 1)[0], "この文書の中の項目")
            sections.append(f"<h2>{heading}</h2>{items}")
        for predicate, heading, by_document in (
            (vocab.registeredAs, "この名前での登録が関係する作物", False),
            (vocab.crop, "この名前で登録されている製品", True),
            (vocab.pest, "この病害虫・雑草が登録されている製品", True),
        ):
            listing = self.incoming_list(predicate, subject, depth, by_document)
            if listing:
                sections.append(f"<h2>{heading}</h2>{listing}")
        root = "../" * depth
        return (
            '<!DOCTYPE html><html lang="ja"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>{escape(title)} - {SITE_TITLE}</title>"
            f'<link rel="stylesheet" href="{root}style.css">'
            f'<link rel="alternate" type="text/turtle" href="{escape(name)}.ttl">'
            f'<link rel="alternate" type="application/ld+json" href="{escape(name)}.jsonld">'
            f'</head><body><nav><a href="{root}index.html">{SITE_TITLE}</a></nav>'
            f"<h1>{escape(title)}</h1>"
            f'<p class="uri">{escape(subject)}</p>'
            f'<p>同じ内容の RDF: <a href="{escape(name)}.ttl">Turtle</a>、'
            f'<a href="{escape(name)}.jsonld">JSON-LD</a></p>'
            f'<p class="notice">{NOTICE}</p>'
            + "".join(sections)
            + f'<footer>出典:「農薬登録情報提供システム」(農林水産省)(<a href="{SOURCE_SYSTEM}">'
            f"{SOURCE_SYSTEM}</a>)を加工して作成。{self.snapshot} 時点。</footer></body></html>"
        )


def _graph_of(uris: Uris, triples: list[Triple]) -> Graph:
    graph = Graph()
    graph.bind("nrl", uris.vocab)
    graph.bind("skos", SKOS)
    graph.bind("dcterms", DCTERMS)
    for triple in sorted(triples):
        graph.add(triple)
    return graph


def _listing_page(site: Site, kind: str, label: str) -> str:
    prefix = f"{site.uris.base}{kind}/"
    rows = "".join(
        f"<li>{site.link(uri, 1)} <span class='uri'>{escape(uri[len(prefix) :])}</span></li>"
        for uri in sorted(site.by_document)
        if uri.startswith(prefix)
    )
    return (
        '<!DOCTYPE html><html lang="ja"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<title>{label}の一覧 - {SITE_TITLE}</title><link rel="stylesheet" href="../style.css">'
        f'</head><body><nav><a href="../index.html">{SITE_TITLE}</a></nav>'
        f"<h1>{label}の一覧</h1><ul>{rows}</ul></body></html>"
    )


def json_ld_context(uris: Uris) -> dict[str, str]:
    return {
        "@language": "ja",
        "nrl": str(uris.vocab),
        "skos": str(SKOS),
        "dcterms": str(DCTERMS),
        "rdfs": str(RDFS),
        "owl": "http://www.w3.org/2002/07/owl#",
        "void": "http://rdfs.org/ns/void#",
        "prov": "http://www.w3.org/ns/prov#",
        "xsd": "http://www.w3.org/2001/XMLSchema#",
    }


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def _write_lookup_screen(uris: Uris, master: Any, rows: list[dict[str, str]], out: Path) -> None:
    """製品と作物を1組入れて登録の根拠を引く画面と、その入力の候補。"""
    products = sorted(
        {(row["登録番号"], row["農薬の名称"]) for row in rows}, key=lambda p: int(p[0])
    )
    targets = [
        (crop.code, crop.name)
        for crop in master.crops
        if master.kind(crop.code) == crop_kinds.KIND_BASE_CROP
    ]
    _write_json(out / "index" / "products.json", products)
    _write_json(out / "index" / "crops.json", targets)
    basis = {f"basis-{slug}": label for label, slug in BASIS_SLUGS.items()}
    _write_json(out / "index" / "site.json", {"base": uris.base, "basis": basis})
    for name in WEB_FILES:
        with resources.as_file(resources.files("noyaku").joinpath("web", name)) as path:
            shutil.copyfile(path, out / name)


def _write_verified(
    site: Site, master: Any, rows: list[dict[str, str]], counts: dict[str, int], out: Path
) -> None:
    """書き出したページ群を確かめ、その結果を「確かめたこと」のページにする。

    切れたリンクや、画面と規則の食い違いがあれば、失敗にする。
    """
    triples = sum(n for name, n in counts.items() if name not in ("dataset.ttl", "shapes.ttl"))
    page = out / VERIFY_FILE

    def write(links: Any, screen: Any) -> None:
        text = verify_page(SITE_TITLE, NOTICE, site.snapshot, triples, links, screen)
        page.write_text(text, encoding="utf-8")

    write(None, None)
    screen = compare_screen(site.uris, master, rows, out)
    others = check_links(out, skip=page)
    write(others, screen)
    own = check_links(out, only=page)
    broken = [*others.broken, *own.broken]
    if broken:
        raise SiteCheckError("切れたリンク: " + "、".join(broken[:10]))
    if screen is not None and screen.different:
        raise SiteCheckError(f"画面と規則で結果が違う組: {screen.different[:10]}")


def build_site(source: Path, out: Path, base: str = DEFAULT_BASE) -> dict[str, int]:
    """文書の種類ごとの数を返す。"""
    uris = Uris(base)
    snapshot = source.name
    master = load_crop_master(source / "crops.json")
    pests = json.loads((source / "pests.json").read_text(encoding="utf-8"))
    rows = read_applications(source / "applications.csv")
    counts = write_dataset(source, out / "data" / "rdf" / snapshot, base)
    links = links_beside(source)

    def all_triples() -> Iterable[Triple]:
        for graph in (
            build_vocabulary(uris),
            build_crops(uris, master),
            build_pests(uris, pests),
            build_products(uris, rows),
            build_reach(uris, master),
            build_links(uris, links),
            describe(uris, snapshot, counts),
        ):
            yield from graph
        yield from build_applications(uris, master, pests, rows)

    site = Site(uris, snapshot, set(all_triples()))
    for link in links:
        site.labels[link.target] = f"農作物語彙体系(CVO)の「{link.target_name}」"
    written: dict[str, int] = defaultdict(int)
    for subject, triples in site.by_document.items():
        path = site.path_of(subject)
        if not path:
            continue
        target = out / file_stem(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        graph = _graph_of(uris, triples)
        target.with_name(target.name + ".ttl").write_text(
            graph.serialize(format="turtle"), encoding="utf-8"
        )
        target.with_name(target.name + ".jsonld").write_text(
            graph.serialize(format="json-ld", context=json_ld_context(uris)), encoding="utf-8"
        )
        target.with_name(target.name + ".html").write_text(
            site.page(subject, triples), encoding="utf-8"
        )
        if not path.endswith("/"):
            written[path.split("/", 1)[0]] += 1
    for kind, label in (("crop", "作物項目"), ("pest", "病害虫・雑草"), ("product", "製品")):
        (out / kind / "index.html").write_text(_listing_page(site, kind, label), encoding="utf-8")
    facts = count_facts(uris, (t for triples in site.by_document.values() for t in triples))
    (out / "index.html").write_text(
        front_page(uris, SITE_TITLE, NOTICE, snapshot, facts, counts, site.labels),
        encoding="utf-8",
    )
    (out / ENGLISH_FILE).write_text(english_page(uris, snapshot, facts, counts), encoding="utf-8")
    (out / "style.css").write_text(STYLE, encoding="utf-8")
    _write_lookup_screen(uris, master, rows, out)
    (out / ".nojekyll").write_text("", encoding="utf-8")
    _write_verified(site, master, rows, counts, out)
    return dict(written)


def main(arguments: list[str]) -> int:
    if len(arguments) not in (2, 3):
        print("使い方: python -m noyaku.site <元データのフォルダ> <書き出し先> [URI の先頭]")
        return 2
    for kind, count in build_site(Path(arguments[0]), Path(arguments[1]), *arguments[2:]).items():
        print(f"{count:>7,} {kind}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
