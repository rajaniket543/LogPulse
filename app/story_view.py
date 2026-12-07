"""Two renderers for the same section code: the Streamlit app and the static HTML backup."""
from __future__ import annotations

import contextlib
import html
import io
import os
import shutil
from pathlib import Path
from typing import Any, Iterator, Optional

import pandas as pd

from logpulse import mdhtml
from logpulse.insights import SYMBOL

RATING_COLOUR = {"Strong": "#0072B2", "Partial": "#E69F00", "Weak": "#D55E00",
                 "Not measured": "#8a8a8a"}
CHROMES = ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
           "/Applications/Chromium.app/Contents/MacOS/Chromium"]


def png_available() -> bool:
    """Server-side PNG needs kaleido and a Chrome; without them the chart toolbar still works."""
    try:
        import kaleido  # noqa: F401
    except ImportError:
        return False
    found = any(Path(p).exists() for p in CHROMES) or shutil.which("google-chrome") \
        or shutil.which("chromium")
    return bool(found or os.environ.get("BROWSER_PATH"))


def png_bytes(figure: Any) -> bytes:
    import plotly.graph_objects as go

    copy = go.Figure(figure)
    copy.update_layout(template="plotly_white", paper_bgcolor="white", plot_bgcolor="white")
    return copy.to_image(format="png", width=1400, height=int(copy.layout.height or 450) + 80,
                         scale=2)


def markdown_html(text: str) -> str:
    page = mdhtml.convert(text, "")
    return page.split("<body>", 1)[-1].rsplit("</body>", 1)[0]


def table_html(frame: pd.DataFrame) -> str:
    return frame.to_html(index=False, border=0, na_rep="n/a", escape=True,
                         float_format=lambda v: f"{v:,.3f}")


def tiles_html(tiles: list[tuple[str, str, str]]) -> str:
    cards = "".join(
        f'<div style="border:1px solid #8886;border-radius:6px;padding:8px 12px;flex:1 1 170px">'
        f'<div style="opacity:.75">{html.escape(a)}</div><div style="font-size:1.5em;font-weight:600">'
        f'{html.escape(b)}</div><div style="opacity:.7;font-size:.85em">{html.escape(c)}</div></div>'
        for a, b, c in tiles)
    return f'<div style="display:flex;flex-wrap:wrap;gap:8px;margin:6px 0">{cards}</div>'


def ratings_html(rows: list[dict[str, str]]) -> str:
    """Traffic light with a symbol and a word, never colour alone."""
    body = "".join(
        f'<tr><td style="padding:5px 10px;font-weight:600">{html.escape(r["capability"])}</td>'
        f'<td style="padding:5px 10px;white-space:nowrap;border-left:8px solid '
        f'{RATING_COLOUR[r["rating"]]}">{SYMBOL[r["rating"]]} {r["rating"]}</td>'
        f'<td style="padding:5px 10px">{html.escape(r["reason"])}</td></tr>' for r in rows)
    return ('<table style="border-collapse:collapse;width:100%"><tr><th align="left">Capability</th>'
            f'<th align="left">Confidence</th><th align="left">Why</th></tr>{body}</table>')


class HtmlView:
    """Collects HTML. Pickers show their default choice."""

    interactive = False
    big = False

    def __init__(self, prefix: str) -> None:
        self.prefix, self.out, self.count = prefix, [], 0

    def heading(self, text: str) -> None:
        self.out.append(f"<h3>{html.escape(text)}</h3>")

    def text(self, markdown: str) -> None:
        self.out.append(markdown_html(markdown))

    def note(self, text: str) -> None:
        self.out.append(f'<p style="opacity:.7;font-size:12px">{html.escape(text)}</p>')

    def caution(self, text: str) -> None:
        self.out.append(f'<p class="warn"><b>Caution.</b> {html.escape(text)}</p>')

    def tiles(self, tiles: list[tuple[str, str, str]]) -> None:
        self.out.append(tiles_html(tiles))

    def metrics(self, tiles: list[tuple[str, str, str]]) -> None:
        self.tiles(tiles)

    def ratings(self, rows: list[dict[str, str]]) -> None:
        self.out.append(ratings_html(rows))

    def chart(self, figure: Any, notice: str, how: str, source: str, key: str,
              selectable: bool = False) -> list:
        self.count += 1
        body = figure.to_html(full_html=False, include_plotlyjs=False,
                              default_height=f"{int(figure.layout.height or 420)}px",
                              div_id=f"{self.prefix}-{key}-{self.count}",
                              config={"displaylogo": False, "responsive": True,
                                      "toImageButtonOptions": {"scale": 2, "filename": key}})
        self.out.append(f"{body}<p><b>What to notice:</b> {html.escape(notice)} "
                        f"<b>How:</b> {html.escape(how)}<br><small>Source: {html.escape(source)}"
                        "</small></p>")
        return []

    def table(self, frame: pd.DataFrame, key: str = "") -> None:
        self.out.append(table_html(frame))

    def code(self, text: str) -> None:
        self.out.append(f"<pre>{html.escape(text)}</pre>")

    def select(self, label: str, options: list[str], key: str, default: int = 0) -> int:
        self.out.append(f"<p><i>{html.escape(label)}: {html.escape(options[default])}</i></p>")
        return default

    def slider(self, label: str, options: list, key: str, default: Any) -> Any:
        self.out.append(f"<p><i>{html.escape(label)}: {html.escape(str(default))}</i></p>")
        return default

    def graphviz(self, source: str) -> None:
        pass

    @contextlib.contextmanager
    def expander(self, title: str) -> Iterator[None]:
        self.out.append(f"<details><summary>{html.escape(title)}</summary>")
        yield
        self.out.append("</details>")

    def html(self) -> str:
        return "".join(self.out)


class StreamlitView:
    interactive = True

    def __init__(self, prefix: str, big: bool = False) -> None:
        import streamlit as st

        self.st, self.prefix, self.big = st, prefix, big

    def _key(self, key: str) -> str:
        return f"{self.prefix}-{key}"

    def heading(self, text: str) -> None:
        self.st.subheader(text)

    def text(self, markdown: str) -> None:
        self.st.markdown(markdown)

    def note(self, text: str) -> None:
        self.st.caption(text)

    def caution(self, text: str) -> None:
        self.st.warning(f"**Caution.** {text}")

    def tiles(self, tiles: list[tuple[str, str, str]]) -> None:
        for start in range(0, len(tiles), 4):
            for column, (label, value, sub) in zip(self.st.columns(4), tiles[start:start + 4]):
                column.metric(label, value, sub or None, delta_color="off", delta_arrow="off")

    metrics = tiles

    def ratings(self, rows: list[dict[str, str]]) -> None:
        self.st.html(ratings_html(rows))

    def chart(self, figure: Any, notice: str, how: str, source: str, key: str,
              selectable: bool = False) -> list:
        extra = {"on_select": "rerun", "selection_mode": "points"} if selectable else {}
        event = self.st.plotly_chart(
            figure, width="stretch", key=self._key(key),
            config={"displaylogo": False, "toImageButtonOptions": {"scale": 2, "filename": key}},
            **extra)
        self.st.markdown(f"**What to notice:** {notice} **How:** {how}")
        left, right = self.st.columns([4, 1])
        left.caption(f"Source: {source}")
        if png_available():
            right.download_button("Download PNG", data=lambda f=figure: png_bytes(f),
                                  file_name=f"{self._key(key)}.png", mime="image/png",
                                  key=self._key(f"{key}-png"), on_click="ignore")
        else:
            right.caption("PNG: camera icon on the chart")
        if not selectable or not event:
            return []
        return [p.get("customdata") for p in event.get("selection", {}).get("points", [])]

    def table(self, frame: pd.DataFrame, key: str = "") -> None:
        self.st.dataframe(frame, width="stretch", hide_index=True)

    def code(self, text: str) -> None:
        self.st.code(text, language=None, wrap_lines=True)

    def select(self, label: str, options: list[str], key: str, default: int = 0) -> int:
        return self.st.selectbox(label, range(len(options)), index=default,
                                 format_func=lambda i: options[i], key=self._key(key))

    def slider(self, label: str, options: list, key: str, default: Any) -> Any:
        return self.st.select_slider(label, options, value=default, key=self._key(key))

    def graphviz(self, source: str) -> None:
        self.st.graphviz_chart(source, width="stretch")

    def expander(self, title: str):
        return self.st.expander(title)


__all__ = ["HtmlView", "StreamlitView", "png_available", "png_bytes", "tiles_html",
           "ratings_html", "markdown_html", "table_html", "RATING_COLOUR", "io", "Optional"]
