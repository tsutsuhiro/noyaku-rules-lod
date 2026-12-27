"""全ページに共通の枠(見出しの帯、道しるべ、出典の行)。"""

from html import escape

from noyaku.rdf import SOURCE_SYSTEM

SITE_TITLE = "農薬登録の内容と読み方の規則"
NOTICE = (
    "「農薬登録情報提供システム」(農林水産省)の情報を編集・加工して作成したものです。"
    "農林水産省が作成・保証したものではありません。"
    "示しているのは登録上の根拠で、使用の可否ではありません。"
    "農薬を使うときは、必ず製品のラベルで確かめてください。"
)
NAVIGATION = (
    ("index.html", "トップ"),
    ("check.html", "根拠を引く"),
    ("crop/index.html", "作物"),
    ("product/index.html", "製品"),
    ("pest/index.html", "病害虫・雑草"),
    ("verify.html", "確かめたこと"),
    ("en.html", "English"),
)


_HERE = ' aria-current="page"'


def header(root: str, current: str = "") -> str:
    links = "".join(
        f'<a href="{root}{path}"{_HERE if path == current else ""}>{label}</a>'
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
        f'<a href="{SOURCE_SYSTEM}">{SOURCE_SYSTEM}</a>)を加工して作成。{snapshot} 時点。'
        "農林水産省が作成・保証したものではありません。</footer>"
    )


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
        + header(root, current)
        + f"<main>{body}</main>"
        + footer(snapshot)
        + "</body></html>"
    )
