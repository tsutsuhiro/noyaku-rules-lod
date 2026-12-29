"""English overview page. Counts come from the data being written, as on the Japanese page."""

from html import escape
from typing import Any

from noyaku import rules
from noyaku.front_page import CVO_PAGE, LICENSE_URL, TERMS_URL
from noyaku.layout import APP_URL, shell
from noyaku.rdf import QA_DOCUMENT, REPOSITORY, SOURCE_SYSTEM, Uris
from noyaku.tables import METADATA_FILE, TableSummary

FILE_NAME = "en.html"

TABLE_NOTES = {
    "crop_names.csv": "Crop names and crop groups, with their codes and parent groups",
    "pests.csv": "Pests and weeds",
    "pesticides.csv": "Products, by registration number",
    "judgments.csv": "For each registered crop name and each crop: whether the registration applies, and on what basis",
    "applications.csv": "Rows of the application tables",
    "links.csv": "Links from crop names to other vocabularies",
    "crop_pesticides.csv": "For each crop and each product: whether any row applies to the crop, "
    "and whether it can be found under the crop’s own name or only under a crop group",
}


def _tables(snapshot: str, tables: list[TableSummary]) -> str:
    if not tables:
        return ""
    folder = f"data/csv/{snapshot}/"
    rows = "".join(
        f'<tr><td><a href="{folder}{escape(t.name)}">{escape(t.name)}</a></td>'
        f"<td>{t.rows:,}</td><td>{escape(TABLE_NOTES.get(t.name, ''))}</td></tr>"
        for t in tables
    )
    return (
        "<h2>Tables (CSV)</h2>"
        "<p>The same content is published as tables, written from the RDF. They are UTF-8 with a header row; "
        "column names are in English and values are in Japanese.</p>"
        f'<div class="scroll"><table><tr><th>File</th><th>Rows</th><th>Content</th></tr>{rows}</table></div>'
        f"<p>Column types, keys, references between tables and the matching RDF properties are described in "
        f'<a href="{folder}{METADATA_FILE}">{METADATA_FILE}</a> (CSV on the Web).</p>'
    )


def english_page(
    uris: Uris,
    snapshot: str,
    facts: dict[str, Any],
    dumps: dict[str, int],
    tables: list[TableSummary] | None = None,
) -> str:
    n = {key: f"{value:,}" for key, value in facts.items() if isinstance(value, int)}
    rows = "".join(
        f"<tr><td>{label}</td><td>{count}</td><td>{pattern}</td></tr>"
        for label, count, pattern in (
            (
                "Crop names (including crop groups)",
                n["crop_items"],
                "crop/&lt;crop code&gt;",
            ),
            ("Pests and weeds", n["pests"], "pest/&lt;code&gt;"),
            ("Products", n["products"], "product/&lt;registration number&gt;"),
            (
                "Rows of the application tables",
                n["applications"],
                "product/&lt;registration number&gt;#a-…",
            ),
            (
                "Judgments: does a registration for a crop name apply to a crop?",
                n["reaches"],
                "crop/&lt;target crop&gt;#reach-&lt;registered name&gt;",
            ),
        )
    )
    files = "".join(
        f'<tr><td><a href="data/rdf/{snapshot}/{escape(name)}">{escape(name)}</a></td><td>{count:,}</td></tr>'
        for name, count in dumps.items()
    )
    body = (
        "<h1>Pesticide registrations in Japan, with the rules for reading them</h1>"
        f"<p>Snapshot of {snapshot}.</p>"
        '<p class="notice">This dataset was made by editing information from the Pesticide Registration '
        "Information System of the Ministry of Agriculture, Forestry and Fisheries of Japan (MAFF). "
        "It is not made or endorsed by MAFF. It shows what can be read from the registrations. "
        "Always check the product label before use.</p>"
        "<h2>What this is</h2>"
        "<p>In Japan a pesticide may be used only on the crops it is registered for. A registration names "
        "either a single crop or a crop group, and there are rules for reading those names: a registration "
        "for a crop group applies to the crops in the group; it does not apply to crops named in an "
        "“except …” clause; and where a product is registered both for a crop and for its "
        "group, the registration for the individual crop takes precedence. These rules are written as "
        f'prose in a Q&amp;A attached to a MAFF notice (<a href="{QA_DOCUMENT}">PDF, Japanese</a>).</p>'
        "<p>Finding the registrations that apply to a crop therefore means collecting the registrations for "
        "every group that contains it and applying the exclusions and the precedence rule. This dataset "
        "publishes the result. For every pair of a registered crop name and an individual crop, it states "
        "whether the registration applies to the crop, on what basis, and which Q&amp;A item the judgment rests on. "
        "Each judgment has its own URI.</p>"
        "<h2>Contents</h2>"
        f'<div class="scroll"><table><tr><th>Resource</th><th>Count</th><th>URI pattern</th></tr>{rows}</table></div>'
        f'<p class="uri">URI prefix: {escape(uris.base)}</p>'
        "<p>Opening the URI of a crop name, pest or product returns an HTML page. Adding <code>.ttl</code> "
        "returns Turtle and <code>.jsonld</code> returns JSON-LD with the same triples. Rows of the application "
        "table are items in the page of their product; judgments are items in the page of their target crop. "
        "The server is static, so the format is chosen by the file extension, not by content negotiation.</p>"
        "<p>Labels and page text are in Japanese. The vocabulary has English labels for every class and property.</p>"
        "<h2>Files</h2>"
        f'<div class="scroll"><table><tr><th>File</th><th>Triples</th></tr>{files}</table></div>'
        f"<p>Rows of the application tables are also published as one JSON-LD file per crop name, under "
        f"<code>data/rdf/{snapshot}/by-crop/</code>, so that the rows for one crop can be read without the full file.</p>"
        + _tables(snapshot, tables or [])
        + "<h2>Vocabulary, queries and a screen that reads the data</h2>"
        '<p>Four of the example SPARQL queries can be run in the browser on the <a href="query.html">query page</a> '
        "(Japanese). There is no SPARQL endpoint; the two queries that read every row are meant to be run on a "
        "local RDF store after downloading the files.</p>"
        f'<p><a href="vocab.html">Vocabulary</a>, <a href="dataset/{snapshot}.html">dataset description</a>, '
        f'<a href="data/rdf/{snapshot}/shapes.ttl">SHACL shapes</a>, '
        f'<a href="{REPOSITORY}/tree/main/queries">example SPARQL queries</a>, '
        f'<a href="{APP_URL}">a look-up screen that reads this data (separate site, Japanese)</a>.</p>'
        "<h2>Links to other vocabularies</h2>"
        f"<p>{n['links']} crop names are linked with <code>skos:closeMatch</code> to concepts of the "
        f'<a href="{CVO_PAGE}">Crop Vocabulary (CVO)</a>, which in turn links to AGROVOC. A link is made only '
        "when the crop name equals the Japanese preferred label of exactly one concept and matches "
        "no label of any other concept.</p>"
        "<h2>Limits</h2><ul>"
        f"<li>Days before harvest are given as a number only for the {n['with_days']} rows whose "
        "time-of-use text is exactly “up to N days before harvest” or “up to the day before "
        f"harvest”. The original text is kept for all {n['with_usage_time']} rows that have one.</li>"
        "<li>Crop names whose reading could not be decided are marked as undecided and are never treated as "
        f"applying to a crop ({facts['basis'].get(rules.BASIS_UNINTERPRETED, 0):,} judgments).</li>"
        f"<li>{n['without_crop_item']} rows use a crop name that is not in the list of crop names. "
        "They keep the name as text, and no judgment is made for them.</li>"
        "<li>Where a crop registration and a group registration overlap, the Q&amp;A does not say whether "
        "precedence is decided across the whole product or among rows for the same pest. The look-up screen shows both.</li>"
        "<li>Active ingredients, formulations and registrants are not included.</li></ul>"
        "<h2>Source and licence</h2>"
        f'<p>Source: Pesticide Registration Information System, MAFF (<a href="{SOURCE_SYSTEM}">{SOURCE_SYSTEM}</a>), '
        f'used on {snapshot} under the <a href="{TERMS_URL}">Public Data License (Version 1.0)</a>. '
        "Edited by tsutsuhiro.</p>"
        f'<p>This dataset is licensed under <a href="{LICENSE_URL}">CC BY 4.0</a>. The code that builds it, '
        f'with its tests, is at <a href="{REPOSITORY}">{REPOSITORY}</a> (MIT License). '
        f'The linked Crop Vocabulary (CVO) ver. 3.12 is published under <a href="{LICENSE_URL}">CC BY 4.0</a>.</p>'
    )
    return shell(
        "Pesticide registrations in Japan, with the rules for reading them",
        body,
        snapshot,
        current=FILE_NAME,
        lang="en",
    )
