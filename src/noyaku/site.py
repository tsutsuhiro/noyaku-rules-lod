"""URI を開いたときに返す文書(HTML、Turtle、JSON-LD)を書き出す。

    uv run python -m noyaku.site data/source/2026-12-26 site

文書になるのは、作物名・病害虫雑草・農薬・語彙・データの説明。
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

from rdflib import OWL, RDF, RDFS, Graph, Literal, URIRef
from rdflib.namespace import DCAT, DCTERMS, FOAF, PROV, SKOS, VOID, XSD

from noyaku import crops as crop_kinds
from noyaku import rules
from noyaku.about_page import about_page
from noyaku.build_rdf import SPDX, read_description, write_dataset
from noyaku.english_page import FILE_NAME as ENGLISH_FILE
from noyaku.english_page import english_page
from noyaku.findings import source_findings
from noyaku.front_page import ABOUT_FILE, count_facts, front_page
from noyaku.layout import NOTICE, SITE_TITLE, shell
from noyaku.links import build_links, links_beside, onward_beside
from noyaku.phrases import keep_whole, phrase_html
from noyaku.rdf import (
    BASIS_LABELS,
    BASIS_SLUGS,
    DEFAULT_BASE,
    Triple,
    Uris,
    build_applications,
    build_crops,
    build_pests,
    build_products,
    build_reach,
    build_vocabulary,
)
from noyaku.site_checks import SiteCheckError, check_links
from noyaku.source_files import load_crop_master, read_applications
from noyaku.tables import check_tables, summarize_tables
from noyaku.usage_page import FILE_NAME as USAGE_FILE
from noyaku.usage_page import usage_page

WEB_FILES = (
    "style.css",
    "intro.mp4",
    "intro.jpg",
    "data_problem.mp4",
    "data_problem.jpg",
    "query.html",
    "query.js",
    "sparql.js",
    "vendor/oxigraph/web.js",
    "vendor/oxigraph/web_bg.wasm",
    "vendor/oxigraph/NOTICE.txt",
)
BY_CROP = "by-crop"
QUERIES = Path(__file__).resolve().parents[2] / "queries"
PAIR_NUMBERS = Path(__file__).resolve().parents[2] / "video" / "facts.json"
_BUILT_IN_LABELS = {
    str(RDF.type): "種類",
    str(SKOS.prefLabel): "名前",
    str(SKOS.altLabel): "別の表記",
    str(SKOS.notation): "番号",
    str(SKOS.broader): "上位の作物群",
    str(SKOS.closeMatch): "近い意味の概念(他の語彙)",
    str(RDFS.seeAlso): "関連するデータ(CVO の対応による)",
    str(SKOS.Concept): "SKOS の概念",
    str(SKOS.inScheme): "属する体系",
    str(SKOS.topConceptOf): "最上位として属する体系",
    str(SKOS.definition): "定義",
    str(RDFS.label): "ラベル",
    str(RDFS.comment): "説明",
    str(RDFS.isDefinedBy): "定義している語彙",
    str(DCTERMS.title): "題",
    str(DCTERMS.description): "説明",
    str(DCTERMS.issued): "時点",
    str(DCTERMS.license): "利用条件",
    str(DCTERMS.source): "出典",
    str(DCTERMS.isPartOf): "収録されている文書",
    str(DCTERMS.conformsTo): "従っている定義",
    str(DCTERMS.creator): "作成者",
    str(DCTERMS.publisher): "公開者",
    str(DCTERMS.language): "言語",
    str(DCTERMS.spatial): "対象の地域",
    str(DCAT.Dataset): "データセット(DCAT)",
    str(DCAT.Distribution): "配布するファイル",
    str(DCAT.distribution): "配布するファイル",
    str(DCAT.downloadURL): "ダウンロードの場所",
    str(DCAT.mediaType): "ファイルの種類",
    str(DCAT.compressFormat): "圧縮の形式",
    str(DCAT.byteSize): "大きさ(バイト)",
    str(DCAT.keyword): "キーワード",
    str(DCAT.theme): "分野",
    str(DCAT.landingPage): "案内のページ",
    str(DCAT) + "version": "版",
    str(SPDX.checksum): "ハッシュ値",
    str(SPDX.Checksum): "ハッシュ値",
    str(SPDX.algorithm): "ハッシュ値の計算方法",
    str(SPDX.checksumValue): "ハッシュ値(SHA-256)",
    str(SPDX.checksumAlgorithm_sha256): "SHA-256",
    str(FOAF.Agent): "人や組織",
    str(FOAF.name): "名前",
    str(VOID.classPartition): "クラスごとの項目の数",
    str(VOID["class"]): "クラス",
    str(VOID.entities): "項目の数",
    str(VOID.exampleResource): "項目の例",
    str(VOID.subset): "このデータの一部",
    str(VOID.Linkset): "ほかのデータへのリンクの集まり",
    str(VOID.subjectsTarget): "リンクのもとのデータ",
    str(VOID.objectsTarget): "リンク先のデータ",
    str(VOID.linkPredicate): "リンクの種類",
    str(PROV.wasGeneratedBy): "このデータを作った処理",
    str(PROV.Activity): "処理",
    str(PROV.used): "使ったデータ",
    str(PROV.wasAssociatedWith): "処理に使ったプログラム",
    str(PROV.SoftwareAgent): "プログラム",
    str(VOID.dataDump): "ダウンロード用のファイル",
    str(VOID.triples): "トリプル数",
    str(VOID.uriSpace): "URI の先頭",
    str(VOID.vocabulary): "使っている語彙",
    str(VOID.Dataset): "データセット",
    str(PROV.wasDerivedFrom): "作成のもとにしたデータ",
    str(OWL.Ontology): "オントロジー",
    str(OWL.Class): "クラス",
    str(OWL.ObjectProperty): "プロパティ(値はほかの項目)",
    str(OWL.DatatypeProperty): "プロパティ(値は文字や数)",
    str(RDFS.domain): "この項目を持つもの",
    str(RDFS.range): "値の種類",
    str(RDFS.subClassOf): "上位のクラス",
    str(RDFS.subPropertyOf): "上位のプロパティ",
    str(SKOS.ConceptScheme): "SKOS の概念の体系",
    str(RDF.langString): "言語の付いた文",
    str(XSD.boolean): "真偽",
    str(XSD.integer): "整数",
    str(XSD.decimal): "小数",
    str(XSD.date): "日付",
    str(XSD.string): "文字列",
    str(DCTERMS.identifier): "識別子(Dublin Core)",
    "http://purl.org/vocab/vann/preferredNamespacePrefix": "接頭辞",
    "http://purl.org/vocab/vann/preferredNamespaceUri": "名前空間",
}
_BUILT_IN_LABELS |= {
    "https://creativecommons.org/licenses/by/4.0/": "CC BY 4.0",
    "https://www.digital.go.jp/resources/open_data/public_data_license_v1.0": (
        "公共データ利用規約(第1.0版)"
    ),
    "http://id.loc.gov/vocabulary/iso639-1/ja": "日本語",
    "http://sws.geonames.org/1861060/": "日本",
    "http://publications.europa.eu/resource/authority/data-theme/AGRI": "農業・漁業・林業・食料",
    "https://github.com/tsutsuhiro": "tsutsuhiro",
    "https://www.maff.go.jp/": "農林水産省",
    "https://www.iana.org/assignments/media-types/text/turtle": "Turtle",
    "https://www.iana.org/assignments/media-types/application/n-triples": "N-Triples",
    "https://www.iana.org/assignments/media-types/text/csv": "CSV",
    "https://www.iana.org/assignments/media-types/application/gzip": "gzip",
    str(SKOS): "SKOS",
    str(DCTERMS): "Dublin Core",
}
_LABEL_PROPERTIES = (SKOS.prefLabel, RDFS.label, DCTERMS.title)
# 「この URI が表すもの」の表で、名前と番号の次に並べる項目(語彙の名前)
PROPERTY_ORDER = (
    "registrationNumber",
    "productType",
    "use",
    "registeredOn",
    "kind",
    "baseItem",
    "condition",
    "excludes",
    "unresolvedExclusion",
)
# 製品のページの表に出す列(語彙の名前)。この順に並べる
APPLICATION_COLUMNS = (
    "registeredCropName",
    "registeredPestName",
    "method",
    "dilution",
    "usageTime",
    "preHarvestDays",
    "useCount",
    "totalUseCount1",
    "totalUseCount2",
    "totalUseCount3",
    "totalUseCount4",
    "totalUseCount5",
    "sprayVolume",
    "purpose",
    "zone",
    "place",
    "soil",
    "mixedWith",
    "fumigationTime",
    "fumigationTemperature",
)


def document_of(uri: str) -> str:
    return uri.split("#", 1)[0]


def fragment_of(uri: str) -> str:
    return uri.split("#", 1)[1]


def file_stem(path: str) -> str:
    """文書の場所から、拡張子を除いたファイルの場所を作る。/ で終わる場所は index。"""
    return path + "index" if path == "" or path.endswith("/") else path


LISTINGS = {"crop": "作物名", "pest": "病害虫・雑草", "product": "農薬"}


class Site:
    def __init__(self, uris: Uris, snapshot: str, triples: Iterable[Triple]) -> None:
        self.uris = uris
        self.snapshot = snapshot
        self.by_document: dict[str, list[Triple]] = defaultdict(list)
        self.labels: dict[str, str] = dict(_BUILT_IN_LABELS)
        self.incoming: dict[tuple[str, str], list[str]] = defaultdict(list)
        self.broader: dict[str, str] = {}
        vocab = uris.vocab
        for triple in triples:
            subject, predicate, value = triple
            self.by_document[document_of(str(subject))].append(triple)
            if predicate in _LABEL_PROPERTIES and getattr(value, "language", None) in ("ja", None):
                self.labels.setdefault(str(subject), str(value))
            if predicate == SKOS.broader:
                self.broader[str(subject)] = str(value)
            if predicate in (vocab.registeredAs, vocab.crop, vocab.pest):
                self.incoming[(str(predicate), str(value))].append(str(subject))
        keep_whole(self.labels.values())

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
        is_document = is_document or document == ""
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
        vocab = self.uris.vocab
        first = [SKOS.prefLabel, DCTERMS.title, RDFS.label, SKOS.altLabel, SKOS.notation]
        first += [vocab[name] for name in PROPERTY_ORDER]
        rank = {str(predicate): index for index, predicate in enumerate(first)}

        def order(item: tuple[str, list[str]]) -> tuple[int, str]:
            return rank.get(item[0], len(rank)), self.labels.get(item[0], item[0])

        rows = "".join(
            f"<tr><th>{escape(self.labels.get(p, p))}</th><td>{'<br>'.join(sorted(v))}</td></tr>"
            for p, v in sorted(grouped.items(), key=order)
        )
        return f'<div class="scroll"><table class="properties">{rows}</table></div>'

    def _items(self, subject: str, triples: list[Triple]) -> dict[str, dict[str, list[Any]]]:
        items: dict[str, dict[str, list[Any]]] = defaultdict(lambda: defaultdict(list))
        for s, predicate, value in triples:
            if str(s) != subject and predicate != RDF.type:
                items[str(s)][str(predicate)].append(value)
        return items

    def _cells(self, values: list[Any], depth: int) -> str:
        return "<br>".join(sorted(self.value(value, depth) for value in values))

    def reach_table(self, subject: str, triples: list[Triple], depth: int) -> str:
        """この作物に関係する作物名を、この作物が対象になるもの、段の小さいものから並べる。"""
        vocab = self.uris.vocab
        rows = []
        for uri, cells in self._items(subject, triples).items():
            if str(vocab.registeredAs) not in cells:
                continue
            covers = bool(cells[str(vocab.covers)][0].value)
            review = bool(cells[str(vocab.needsReview)][0].value)
            level = int(cells[str(vocab.level)][0].value)
            basis = cells[str(vocab.basis)][0]
            undecided = basis == self.uris.basis(rules.BASIS_UNINTERPRETED)
            name = self.labels.get(str(cells[str(vocab.registeredAs)][0]), "")
            row_class = "reaches" if covers else "undecided" if undecided else "no-reach"
            reach_badge = (
                '<span class="badge yes">対象</span>'
                if covers
                else '<span class="badge check">判断できない</span>'
                if undecided
                else '<span class="badge no">対象外</span>'
            )
            review_badge = '<span class="badge check">ラベルで確認</span>' if review else ""
            html = (
                f'<tr id="{escape(uri.split("#", 1)[1])}" class="{row_class}">'
                f"<td>{self._cells(cells[str(vocab.registeredAs)], depth)}</td>"
                f"<td>{reach_badge}</td>"
                f'<td class="basis">{self._cells(cells[str(vocab.basis)], depth)}</td>'
                f'<td class="number">{level}</td>'
                f"<td>{review_badge}</td>"
                f"<td>{self._cells(cells.get(str(vocab.basedOn), []), depth)}</td></tr>"
            )
            rows.append(((not covers, level, name), html))
        if not rows:
            return ""
        crop = escape(self.labels.get(subject, "この作物"))
        head = "".join(
            f"<th>{title}</th>"
            for title in (
                "適用表の作物名",
                f"{crop}は対象か",
                "根拠",
                "作物名の広さ",
                "ラベルで確認",
                "根拠の Q&amp;A",
            )
        )
        body = "".join(html for _, html in sorted(rows))
        return (
            f"<p>農薬の適用表に下の作物名が書かれているとき、{crop}がその対象に含まれるかを示します。</p>"
            "<ul>"
            f"<li>対象: 適用表にこの作物名が書かれた農薬は、{crop}にも使えます。</li>"
            f"<li>対象外: {crop}は、この作物名から除かれています。</li>"
            "<li>判断できない: 作物名の書き方から対象かどうかが決まらないものです。"
            "農薬のラベルで確認してください。</li>"
            "<li>ラベルで確認: 条件の付いた作物名や、一部の作物を除いた作物名です。"
            "農薬のラベルで確認してください。</li>"
            "</ul>"
            f"<p>作物名の広さは、0 が{crop}そのもの、数が大きいほど広い作物群です。"
            "同じ農薬の適用表に複数の作物名の行があるときは、広さの小さい行に従います。</p>"
            f'<div class="scroll"><table><tr>{head}</tr>{body}</table></div>'
        )

    def application_table(self, subject: str, triples: list[Triple], depth: int) -> str:
        """製品の適用表の行を、作物名、病害虫・雑草の順に並べる。"""
        vocab = self.uris.vocab
        columns = [name for name in APPLICATION_COLUMNS]
        items = self._items(subject, triples)
        used = [c for c in columns if any(str(vocab[c]) in cells for cells in items.values())]
        rows = []
        for uri, cells in items.items():
            if str(vocab.product) not in cells:
                continue
            tds = []
            for column in used:
                values = cells.get(str(vocab[column]), [])
                text = self._cells(values, depth)
                target = {"registeredCropName": vocab.crop, "registeredPestName": vocab.pest}.get(
                    column
                )
                linked = cells.get(str(target), []) if target is not None else []
                if linked and values:
                    text = self.link(str(linked[0]), depth, str(values[0]))
                number = ' class="number"' if column == "preHarvestDays" else ""
                tds.append(f"<td{number}>{text}</td>")
            key = tuple(str(v) for c in used[:4] for v in cells.get(str(vocab[c]), [""]))
            rows.append((key, f'<tr id="{escape(uri.split("#", 1)[1])}">{"".join(tds)}</tr>'))
        if not rows:
            return ""
        short = {"registeredCropName": "作物名", "registeredPestName": "病害虫・雑草"}
        head = "".join(
            f"<th>{escape(short.get(c) or self.labels.get(str(vocab[c]), c))}</th>" for c in used
        )
        body = "".join(html for _, html in sorted(rows))
        return (
            f'<p class="count">{len(rows):,} 行。希釈倍数と散布液量を数値と単位に分けた値は、'
            "RDF(Turtle、JSON-LD)にだけ収録しています。</p>"
            f'<div class="scroll"><table><tr>{head}</tr>{body}</table></div>'
        )

    def item_table(self, subject: str, triples: list[Triple], depth: int) -> str:
        """そのほかの文書の中の項目(# 付きの URI)を、1行に1項目の表にする。"""
        items = {uri: cells for uri, cells in self._items(subject, triples).items() if "#" in uri}
        if not items:
            return ""
        columns = sorted(
            {p for cells in items.values() for p in cells}, key=lambda p: self.labels.get(p, p)
        )
        head = "<th>識別子</th>" + "".join(
            f"<th>{escape(self.labels.get(p, p))}</th>" for p in columns
        )
        body = "".join(
            f'<tr id="{escape(fragment_of(uri))}"><td class="uri">{escape(fragment_of(uri))}</td>'
            + "".join(f"<td>{self._cells(cells.get(p, []), depth)}</td>" for p in columns)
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
        return f'<p class="count">{len(targets):,} 件</p><ul class="list">{links}</ul>'

    def _incoming_text(self, uri: str) -> str:
        document = document_of(uri)
        label = self.labels.get(document, document)
        number = document.rsplit("/", 1)[-1]
        return f"{label}({number})" if "/product/" in document else label

    def trail(self, subject: str, kind: str, depth: int) -> str:
        """トップから、一覧、上位の作物群をたどって、このページに至る道筋。"""
        root = "../" * depth
        steps = [f'<a href="{root}index.html">トップ</a>']
        if kind in LISTINGS:
            steps.append(f'<a href="{root}{kind}/index.html">{LISTINGS[kind]}の一覧</a>')
        parents = []
        parent = self.broader.get(subject)
        while parent and parent not in parents:
            parents.append(parent)
            parent = self.broader.get(parent)
        steps.extend(self.link(uri, depth) for uri in reversed(parents))
        steps.append(escape(self.labels.get(subject, subject)))
        return f'<nav class="trail" aria-label="このページの位置">{" &gt; ".join(steps)}</nav>'

    def page(self, subject: str, triples: list[Triple]) -> str:
        path = self.path_of(subject) or ""
        depth = path.count("/")
        name = file_stem(path).rsplit("/", 1)[-1]
        kind = path.split("/", 1)[0]
        vocab = self.uris.vocab
        title = self.labels.get(subject, subject)
        sections = [f"<h2>基本の情報</h2>{self.property_table(subject, triples, depth)}"]
        if kind == "crop":
            table = self.reach_table(subject, triples, depth)
            heading = f"{escape(title)}が対象になる作物名と、対象外の作物名"
        elif kind == "product":
            table = self.application_table(subject, triples, depth)
            heading = "適用表"
        else:
            table = self.item_table(subject, triples, depth)
            heading = "このページに含まれる項目"
        if table:
            sections.append(f"<h2>{heading}</h2>{table}")
        for predicate, heading, by_document in (
            (vocab.registeredAs, "この作物名について、対象かどうかを判定した作物", False),
            (vocab.crop, "適用表にこの作物名がある農薬", True),
            (vocab.pest, "適用表にこの病害虫・雑草がある農薬", True),
        ):
            listing = self.incoming_list(predicate, subject, depth, by_document)
            if listing:
                sections.append(f"<h2>{heading}</h2>{listing}")
        root = "../" * depth
        head = (
            f'<link rel="alternate" type="text/turtle" href="{escape(name)}.ttl">'
            f'<link rel="alternate" type="application/ld+json" href="{escape(name)}.jsonld">'
        )
        body = (
            self.trail(subject, kind, depth) + f"<h1>{escape(title)}</h1>"
            f'<p class="uri">{escape(subject)}</p>'
            f'<p class="formats">同じ内容の RDF: <a href="{escape(name)}.ttl">Turtle</a>、'
            f'<a href="{escape(name)}.jsonld">JSON-LD</a></p>' + "".join(sections)
        )
        return shell(title, body, self.snapshot, root=root, head=head)


def _graph_of(uris: Uris, triples: list[Triple]) -> Graph:
    graph = Graph()
    graph.bind("nrl", uris.vocab)
    graph.bind("skos", SKOS)
    graph.bind("dcterms", DCTERMS)
    for triple in sorted(triples):
        graph.add(triple)
    return graph


_FILTER_SCRIPT = (
    "<script>document.getElementById('filter').addEventListener('input',function(e){"
    "var q=e.target.value.normalize('NFKC').toLowerCase(),n=0;"
    "document.querySelectorAll('#list li').forEach(function(li){"
    "var hit=li.textContent.normalize('NFKC').toLowerCase().indexOf(q)>=0;"
    "li.hidden=!hit;if(hit)n++;});"
    "document.getElementById('shown').textContent=n.toLocaleString();});"
    "var q=new URLSearchParams(location.search).get('q');"
    "if(q){var f=document.getElementById('filter');f.value=q;"
    "f.dispatchEvent(new Event('input'));}</script>"
)


def _listing_page(site: Site, kind: str, label: str) -> str:
    prefix = f"{site.uris.base}{kind}/"
    found = [uri for uri in site.by_document if uri.startswith(prefix) and uri != prefix]
    # 番号の小さい順(桁数の少ないものが先)
    uris = sorted(found, key=lambda uri: (len(uri), uri))
    rows = "".join(
        f"<li>{site.link(uri, 1)}<span class='uri'>{escape(uri[len(prefix) :])}</span></li>"
        for uri in uris
    )
    body = (
        f"<h1>{label}の一覧</h1>"
        f'<p class="count"><span id="shown">{len(uris):,}</span> / {len(uris):,} 件</p>'
        f'<input id="filter" class="filter" type="search" placeholder="名前や番号で絞り込む" '
        f'aria-label="{label}を名前や番号で絞り込む">'
        f'<ul id="list" class="list">{rows}</ul>' + _FILTER_SCRIPT
    )
    return shell(f"{label}の一覧", body, site.snapshot, root="../", current=f"{kind}/index.html")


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


def pair_numbers(snapshot: str) -> dict[str, Any] | None:
    """作物と農薬の組を数えた結果(video/facts.json)。時点が同じものがあれば使う。"""
    if not PAIR_NUMBERS.exists():
        return None
    numbers = json.loads(PAIR_NUMBERS.read_text(encoding="utf-8"))
    return numbers if numbers.get("snapshot") == snapshot else None


def example_queries(base: str) -> list[dict[str, Any]]:
    """リポジトリの queries/ にある例を、画面が読む形にする。

    1行目が問い、「読むファイル」の行が読むファイル。URI の先頭は、このサイトのものに合わせる。
    """
    examples = []
    for path in sorted(QUERIES.glob("*.rq")):
        text = path.read_text(encoding="utf-8").replace(DEFAULT_BASE, base)
        lines = text.splitlines()
        files_line = next((line for line in lines if line.startswith("# 読むファイル:")), "")
        files = [
            name.strip() for name in files_line.partition(":")[2].replace(",", "、").split("、")
        ]
        examples.append(
            {
                "file": path.name,
                "question": lines[0].lstrip("# ").strip(),
                "files": [name for name in files if name],
                "text": text,
            }
        )
    return examples


def _write_indexes_and_screens(
    uris: Uris, master: Any, rows: list[dict[str, str]], out: Path, rdf: str
) -> None:
    """農薬と作物の一覧のファイルと、SPARQL の画面。"""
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
    basis = {f"basis-{slug}": BASIS_LABELS[label] for label, slug in BASIS_SLUGS.items()}
    info = {"base": uris.base, "basis": basis, "rdf": rdf, "byCrop": rdf + BY_CROP + "/"}
    _write_json(out / "index" / "site.json", info)
    for name in WEB_FILES:
        (out / name).parent.mkdir(parents=True, exist_ok=True)
        with resources.as_file(resources.files("noyaku").joinpath("web", *name.split("/"))) as path:
            if name.endswith(".html"):
                page = phrase_html(path.read_text(encoding="utf-8"))
                (out / name).write_text(page, encoding="utf-8")
            else:
                shutil.copyfile(path, out / name)
    _write_json(out / "queries.json", example_queries(uris.base))


def write_rows_by_crop(site: Site, folder: Path) -> int:
    """適用表の行を、作物名ごとのファイル(JSON-LD)に分けて書き出す。書いたファイルの数を返す。

    1つの作物に関係する行だけを読みたいプログラムが、全行のファイルを読まずに済むようにする。
    ファイルには、その作物名の行と、行が属する農薬を入れる。
    """
    vocab = site.uris.vocab
    by_subject: dict[str, list[Triple]] = defaultdict(list)
    crop_of: dict[str, str] = {}
    for document, triples in site.by_document.items():
        if not document.startswith(site.uris.base + "product/"):
            continue
        for triple in triples:
            by_subject[str(triple[0])].append(triple)
            if triple[1] == vocab.crop:
                crop_of[str(triple[0])] = str(triple[2])
    grouped: dict[str, list[Triple]] = defaultdict(list)
    products: dict[str, set[str]] = defaultdict(set)
    for row, crop in crop_of.items():
        grouped[crop].extend(by_subject[row])
        products[crop].add(document_of(row))
    folder.mkdir(parents=True, exist_ok=True)
    context = json_ld_context(site.uris)
    for crop, triples in grouped.items():
        for product in products[crop]:
            triples.extend(by_subject[product])
        graph = _graph_of(site.uris, triples)
        document = json.loads(graph.serialize(format="json-ld", context=context))
        (folder / f"{crop.rsplit('/', 1)[1]}.jsonld").write_text(
            json.dumps(document, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
        )
    _write_json(
        folder.parents[3] / "index" / "row_files.json",
        sorted(crop.rsplit("/", 1)[1] for crop in grouped),
    )
    return len(grouped)


def _verify(out: Path) -> None:
    """書き出したサイトを確かめる。切れたリンクや、メタデータに合わない表があれば失敗にする。"""
    links = check_links(out)
    for folder in sorted((out / "data" / "csv").iterdir()):
        problems = check_tables(folder)
        if problems:
            raise SiteCheckError("表がメタデータに合わない: " + "、".join(problems[:10]))
    if links.broken:
        raise SiteCheckError("切れたリンク: " + "、".join(links.broken[:10]))


def build_site(source: Path, out: Path, base: str = DEFAULT_BASE) -> dict[str, int]:
    """文書の種類ごとの数を返す。"""
    uris = Uris(base)
    snapshot = source.name
    master = load_crop_master(source / "crops.json")
    pests = json.loads((source / "pests.json").read_text(encoding="utf-8"))
    rows = read_applications(source / "applications.csv")
    tables = out / "data" / "csv" / snapshot
    counts = write_dataset(source, out / "data" / "rdf" / snapshot, base, tables)
    description = read_description(out / "data" / "rdf" / snapshot)
    links = links_beside(source)
    onward = onward_beside(source)

    def all_triples() -> Iterable[Triple]:
        for graph in (
            build_vocabulary(uris),
            build_crops(uris, master),
            build_pests(uris, pests),
            build_products(uris, rows),
            build_reach(uris, master),
            build_links(uris, links, onward),
            description,
        ):
            yield from graph
        yield from build_applications(uris, master, pests, rows)

    site = Site(uris, snapshot, set(all_triples()))
    for link in links:
        site.labels[link.target] = f"農作物語彙体系(CVO)の「{link.target_name}」"
    for step in onward:
        site.labels[step.target] = (
            f"{step.resource}({step.target.rsplit('/', 1)[-1].rsplit('=', 1)[-1]})"
        )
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
    for kind, label in LISTINGS.items():
        (out / kind / "index.html").write_text(_listing_page(site, kind, label), encoding="utf-8")
    facts = count_facts(uris, (t for triples in site.by_document.values() for t in triples))
    (out / "index.html").write_text(
        front_page(
            uris,
            SITE_TITLE,
            NOTICE,
            snapshot,
            facts,
            counts,
            site.labels,
            pair_numbers(snapshot),
            [table.name for table in summarize_tables(tables)],
        ),
        encoding="utf-8",
    )
    (out / ABOUT_FILE).write_text(
        about_page(
            uris,
            snapshot,
            facts,
            counts,
            site.labels,
            source_findings(master, pests, rows),
            summarize_tables(tables),
        ),
        encoding="utf-8",
    )
    (out / USAGE_FILE).write_text(usage_page(uris, snapshot, site.labels), encoding="utf-8")
    (out / ENGLISH_FILE).write_text(
        english_page(uris, snapshot, facts, counts, summarize_tables(tables)), encoding="utf-8"
    )
    write_rows_by_crop(site, out / "data" / "rdf" / snapshot / BY_CROP)
    _write_indexes_and_screens(uris, master, rows, out, f"data/rdf/{snapshot}/")
    (out / ".nojekyll").write_text("", encoding="utf-8")
    _verify(out)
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
