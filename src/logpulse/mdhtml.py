"""Tiny Markdown-subset to HTML converter, so reports need no extra dependency."""
from __future__ import annotations

import html
import re

STYLE = """body{font:14px/1.5 system-ui,sans-serif;color:#191919;background:#fff;max-width:960px;
margin:24px auto;padding:0 16px}table{border-collapse:collapse;display:block;overflow-x:auto}
td,th{border:1px solid #e7e7e7;padding:4px 8px;text-align:left;vertical-align:top}
pre{background:#f9f9f9;padding:8px;overflow-x:auto}img{max-width:100%}
code{background:#f9f9f9}blockquote{border-left:4px solid #fbb315;margin:0;padding:4px 12px}"""


def _inline(text: str) -> str:
    out = html.escape(text, quote=True)
    out = re.sub(r"!\[([^\]]*)\]\(([^)]+)\)", r'<img alt="\1" src="\2">', out)
    out = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", out)
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", out)


def convert(markdown: str, title: str) -> str:
    body: list[str] = []
    block = ""  # "", "ul", "table" or "pre"

    def close() -> None:
        nonlocal block
        if block:
            body.append(f"</{block}>")
            block = ""

    def open_block(name: str) -> bool:
        nonlocal block
        if block == name:
            return False
        close()
        body.append(f"<{name}>")
        block = name
        return True

    for line in markdown.splitlines():
        if line.startswith("```"):
            if block == "pre":
                close()
            else:
                open_block("pre")
        elif block == "pre":
            body.append(html.escape(line))
        elif line.startswith("|"):
            cells = [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", line)[1:-1]]
            if all(re.fullmatch(r":?-+:?", c) for c in cells):
                continue
            tag = "th" if open_block("table") else "td"
            body.append("<tr>" + "".join(f"<{tag}>{_inline(c)}</{tag}>" for c in cells) + "</tr>")
        elif line.startswith("- "):
            open_block("ul")
            body.append(f"<li>{_inline(line[2:])}</li>")
        else:
            close()
            if heading := re.match(r"(#{1,4}) (.*)", line):
                level = len(heading.group(1))
                body.append(f"<h{level}>{_inline(heading.group(2))}</h{level}>")
            elif line.startswith("> "):
                body.append(f"<blockquote>{_inline(line[2:])}</blockquote>")
            elif line.strip():
                body.append(f"<p>{_inline(line)}</p>")
    close()
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f"<title>{html.escape(title)}</title><style>{STYLE}</style></head><body>\n"
            + "\n".join(body) + "\n</body></html>\n")
