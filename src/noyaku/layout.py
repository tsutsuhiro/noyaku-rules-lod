"""全ページに共通の枠(見出しの帯、道しるべ、出典の行)。"""

from html import escape

from noyaku.phrases import phrase_html
from noyaku.rdf import SOURCE_SYSTEM

SITE_TITLE = "農薬適用作物LOD"
NOTICE = (
    "このサイトは、農薬の登録の内容を調べやすくしたものです。"
    "農薬を使う前には、必ずその農薬のラベルで使い方を確認してください。"
)
# このデータを読んで動くアプリケーション。別のサイトにある
APP_URL = "https://tsutsuhiro.github.io/noyaku-check/"
APP_TITLE = "この作物に使える農薬"
NAVIGATION = (
    ("index.html", "トップ"),
    ("usage.html", "使い方"),
    ("crop/index.html", "作物名の一覧"),
    (APP_URL, APP_TITLE + "(アプリケーション)"),
    ("query.html", "SPARQL で調べる"),
    ("product/index.html", "農薬の一覧"),
    ("pest/index.html", "病害虫・雑草の一覧"),
    ("about.html", "データの説明"),
    ("en.html", "English"),
)


_HERE = ' aria-current="page"'


def header(root: str, current: str = "") -> str:
    links = "".join(
        f'<a href="{path if path.startswith("https://") else root + path}"'
        f"{_HERE if path == current else ''}>{label}</a>"
        for path, label in NAVIGATION
    )
    return (
        '<header class="site-header"><div class="inner">'
        f'<a class="site-name" href="{root}index.html">{SITE_TITLE}</a>'
        f'<nav class="site-nav" aria-label="このサイトの中">{links}</nav></div></header>'
    )


def footer(snapshot: str) -> str:
    return (
        '<footer class="site-footer">出典:「農薬登録情報提供システム」(農林水産省)('
        f'<a href="{SOURCE_SYSTEM}">{SOURCE_SYSTEM}</a>)を加工して作成({snapshot} 時点)。'
        "農林水産省が作成・保証したものではありません。</footer>"
    )


def _wrapped(html: str, lang: str) -> str:
    """日本語のページは、文節の切れ目でだけ折り返すようにする。"""
    return phrase_html(html) if lang == "ja" else html


def shell(
    title: str,
    body: str,
    snapshot: str,
    root: str = "",
    current: str = "",
    lang: str = "ja",
    head: str = "",
) -> str:
    """ページの中身を、共通の枠に入れる。"""
    full_title = title if title == SITE_TITLE else f"{title} - {SITE_TITLE}"
    return (
        f'<!DOCTYPE html><html lang="{lang}"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{escape(full_title)}</title>"
        f'<link rel="stylesheet" href="{root}style.css">{head}</head><body>'
        + _wrapped(header(root, current) + f"<main>{body}</main>" + footer(snapshot), lang)
        + "</body></html>"
    )
