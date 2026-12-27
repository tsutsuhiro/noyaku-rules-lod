"""English overview page. Counts come from the data being written, as on the Japanese page."""

from html import escape
from typing import Any

from noyaku.front_page import CVO_PAGE, LICENSE_URL, REPOSITORY, TERMS_URL
from noyaku.rdf import QA_DOCUMENT, SOURCE_SYSTEM, Uris

FILE_NAME = "en.html"


def english_page(uris: Uris, snapshot: str, facts: dict[str, Any], dumps: dict[str, int]) -> str:
    n = {key: f"{value:,}" for key, value in facts.items() if isinstance(value, int)}
    rows = "".join(
        f"<tr><td>{label}</td><td>{count}</td><td>{pattern}</td></tr>"
        for label, count, pattern in (
            (
                "Crop items (crop names used in registrations)",
                n["crop_items"],
                "crop/&lt;crop code&gt;",
            ),
            ("Pests and weeds", n["pests"], "pest/&lt;code&gt;"),
            ("Products", n["products"], "product/&lt;registration number&gt;"),
            (
                "Registered applications (one row of a registration)",
                n["applications"],
                "product/&lt;registration number&gt;#a-…",
            ),
            (
                "Reach records (registered name × crop)",
                n["reaches"],
                "crop/&lt;target crop&gt;#reach-&lt;registered name&gt;",
            ),
        )
    )
    files = "".join(
        f'<tr><td><a href="data/rdf/{snapshot}/{escape(name)}">{escape(name)}</a></td><td>{count:,}</td></tr>'
        for name, count in dumps.items()
    )
    return (
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        "<title>Pesticide registrations in Japan, with the rules for reading them</title>"
        '<link rel="stylesheet" href="style.css"></head><body>'
        '<nav><a href="index.html">日本語</a></nav>'
        "<h1>Pesticide registrations in Japan, with the rules for reading them</h1>"
        f"<p>Snapshot of {snapshot}.</p>"
        '<p class="notice">This dataset was made by editing information from the Pesticide Registration '
        "Information System of the Ministry of Agriculture, Forestry and Fisheries of Japan (MAFF). "
        "It is not made or endorsed by MAFF. It shows the basis found in the registration, not whether a "
        "pesticide may be used. Always check the product label before use.</p>"
        "<h2>What this is</h2>"
        "<p>In Japan a pesticide may be used only on the crops it is registered for. A registration names "
        "either a single crop or a crop group, and there are rules for reading those names: a registration "
        "for a crop group reaches the crops in the group; it does not reach crops named in an "
        "“except …” clause; and where a product is registered both for a crop and for its "
        "group, the registration for the individual crop takes precedence. These rules are written as "
        f'prose in a Q&amp;A attached to a MAFF notice (<a href="{QA_DOCUMENT}">PDF, Japanese</a>).</p>'
        "<p>This dataset publishes the registered applications together with the result of applying those "
        "rules. For every pair of a registered crop name and an individual crop, it states whether the "
        "registration reaches the crop, on what basis, and which Q&amp;A item the reading rests on. "
        "Each statement has its own URI.</p>"
        "<h2>Contents</h2>"
        f'<div class="scroll"><table><tr><th>Resource</th><th>Count</th><th>URI pattern</th></tr>{rows}</table></div>'
        f'<p class="uri">URI prefix: {escape(uris.base)}</p>'
        "<p>Opening the URI of a crop item, pest or product returns an HTML page. Adding <code>.ttl</code> "
        "returns Turtle and <code>.jsonld</code> returns JSON-LD with the same triples. Applications are "
        "items inside the page of their product; reach records are items inside the page of their target crop. "
        "The server is static, so the format is chosen by the file extension, not by content negotiation.</p>"
        "<p>Labels and page text are in Japanese. The vocabulary has English labels for every class and property.</p>"
        "<h2>Files</h2>"
        f'<div class="scroll"><table><tr><th>File</th><th>Triples</th></tr>{files}</table></div>'
        f'<p><a href="vocab.html">Vocabulary</a>, <a href="dataset/{snapshot}.html">dataset description</a>, '
        f'<a href="data/rdf/{snapshot}/shapes.ttl">SHACL shapes</a>, '
        f'<a href="{REPOSITORY}/tree/main/queries">example SPARQL queries</a>, '
        '<a href="check.html">look-up screen (Japanese)</a>, '
        '<a href="verify.html">what was verified (Japanese)</a>.</p>'
        "<h2>Links to other vocabularies</h2>"
        f"<p>{n['links']} crop items are linked with <code>skos:closeMatch</code> to concepts of the "
        f'<a href="{CVO_PAGE}">Crop Vocabulary (CVO)</a>, which in turn links to AGROVOC. A link is made only '
        "when the name of the crop item equals the Japanese preferred label of exactly one concept and matches "
        "no label of any other concept.</p>"
        "<h2>Limits</h2><ul>"
        "<li>It shows the basis found in the registration, not whether a pesticide may be used.</li>"
        f"<li>Days before harvest are given as a number only for the {n['with_days']} applications whose "
        "time-of-use text is exactly “up to N days before harvest” or “up to the day before "
        f"harvest”. The original text is kept for all {n['with_usage_time']} applications that have one.</li>"
        f"<li>Crop names whose reading could not be decided are marked as undecided and are never treated as "
        f"reaching a crop ({facts['basis'].get('解釈未確定', 0):,} reach records).</li>"
        f"<li>{n['without_crop_item']} applications use a crop name that is not in the list of crop items. "
        "They keep the name as text and are not linked to a crop item.</li>"
        "<li>Where a crop registration and a group registration overlap, the Q&amp;A does not say whether "
        "precedence is decided across the whole product or among rows for the same pest. Both readings are given.</li>"
        "<li>Active ingredients, formulations and registrants are not included.</li></ul>"
        "<h2>Source and licence</h2>"
        f'<p>Source: Pesticide Registration Information System, MAFF (<a href="{SOURCE_SYSTEM}">{SOURCE_SYSTEM}</a>), '
        f'used on {snapshot} under the <a href="{TERMS_URL}">Public Data License (Version 1.0)</a>. '
        "Edited by tsutsuhiro.</p>"
        f'<p>This dataset is licensed under <a href="{LICENSE_URL}">CC BY 4.0</a>. The code that builds it, '
        f'with its tests, is at <a href="{REPOSITORY}">{REPOSITORY}</a> (MIT License). '
        f'The linked Crop Vocabulary (CVO) ver. 3.12 is published under <a href="{LICENSE_URL}">CC BY 4.0</a>.</p>'
        "</body></html>"
    )
