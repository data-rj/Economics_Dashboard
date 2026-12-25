"""Builds the dashboard as a static website: one HTML page per section plus
a Home page, with every chart pre-rendered for each date range so the
range buttons work without a server.
"""
from __future__ import annotations

import json
import shutil
from dataclasses import dataclass, field
from datetime import datetime
from html import escape
from pathlib import Path
from zoneinfo import ZoneInfo

import plotly.offline

from dashboard.components.figures import build_chart_figure, has_data
from dashboard.components.kpi import KPI_CSS, kpi_row_html
from dashboard.config.settings import APP_TITLE
from dashboard.config.sources import fred_source_caption
from dashboard.data.fred_client import has_api_key
from dashboard.sections import SECTIONS
from dashboard.utils.daterange import DEFAULT_RANGE, STANDARD_RANGES

ASSETS = Path(__file__).parent / "assets"
RANGES = list(STANDARD_RANGES)  # the "all charts" buttons
SNAPSHOT = "all"  # the single variant of a chart with no range buttons
# Above this share of charts with a data error, the build stops rather than
# replace a good published site with mostly empty pages.
MAX_FAILED_CHART_SHARE = 0.5


class BuildError(RuntimeError):
    pass


@dataclass
class BuildReport:
    charts: int = 0
    failed_charts: list[str] = field(default_factory=list)
    pages: list[str] = field(default_factory=list)


def _chart_variants(chart, loaded) -> dict:
    """{"ranges": [...], "default": range, "variants": {range or "range|full":
    {"fig": figure JSON, "notes": caption notes}}}."""
    variants = {}
    for range_label in chart.ranges or (SNAPSHOT,):
        for full_y in ([False, True] if chart.clip_outliers else [False]):
            fig, notes = build_chart_figure(chart, loaded, range_label, full_y)
            key = f"{range_label}|full" if full_y else range_label
            variants[key] = {"fig": json.loads(fig.to_json()), "notes": " ".join(notes)}
    default = chart.default_range if chart.ranges else SNAPSHOT
    return {"ranges": list(chart.ranges), "default": default, "variants": variants}


def _range_buttons(attr: str, selected: str, ranges=RANGES) -> str:
    buttons = "".join(
        f'<button type="button" data-{attr}="{r}" aria-pressed="{str(r == selected).lower()}">{r}</button>'
        for r in ranges
    )
    return f'<div class="seg" role="group" aria-label="Date range">{buttons}</div>'


def _chart_card(chart, loaded, chart_data: dict) -> str:
    desc = f'<p class="desc">{escape(chart.description)}</p>' if chart.description else ""
    source = escape(fred_source_caption(list(chart.sources))) if chart.sources else ""
    errors = {label: err for label, err in loaded.errors.items() if err}
    issues = ""
    if errors:
        items = "".join(f"<li><strong>{escape(label)}</strong>: {escape(str(err))}</li>" for label, err in errors.items())
        issues = f'<details class="issues"><summary>⚠️ {len(errors)} data source issue(s)</summary><ul>{items}</ul></details>'
    if has_data(chart.kind, loaded):
        chart_data[chart.key] = _chart_variants(chart, loaded)
        toggle = (
            f'<label class="toggle"><input type="checkbox" data-full="{chart.key}"> Full y-range</label>'
            if chart.clip_outliers
            else ""
        )
        controls = _range_buttons("range", chart.default_range, chart.ranges) if chart.ranges else ""
        body = (
            f'<div class="controls">{controls}{toggle}</div>' if controls or toggle else ""
        ) + f'<div class="plot" id="plot-{chart.key}"></div>'
        notes = '<span class="notes"></span>'
    else:
        body, notes = '<div class="nodata">No data available.</div>', ""
    full = " full" if chart.full_width else ""
    return (
        f'<section class="card{full}" data-chart="{chart.key}"><h4>{escape(chart.title)}</h4>{desc}{body}'
        f'<p class="caption">{source} {notes}</p>{issues}</section>'
    )


def _nav(active_slug: str | None, root: str) -> str:
    links = [f'<a href="{root}index.html"{" aria-current=page" if active_slug is None else ""}>Home</a>']
    for section in SECTIONS:
        current = " aria-current=page" if section.slug == active_slug else ""
        links.append(f'<a href="{root}{section.slug}/"{current}>{escape(section.title)}</a>')
    return "".join(links)


def _page(title: str, active_slug: str | None, root: str, body: str, as_of: str, chart_data: dict | None) -> str:
    data_script = ""
    if chart_data is not None:
        payload = json.dumps({"default": DEFAULT_RANGE, "ranges": RANGES, "charts": chart_data}, separators=(",", ":"))
        # "</" would end the <script> element early; "<\/" is the same JSON.
        payload = payload.replace("</", "<\\/")
        data_script = f'<script type="application/json" id="chart-data">{payload}</script>'
    page_title = APP_TITLE if active_slug is None else f"{title} · {APP_TITLE}"
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(page_title)}</title>
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'%3E%3Ctext y='.9em' font-size='90'%3E%F0%9F%93%8A%3C/text%3E%3C/svg%3E">
<link rel="stylesheet" href="{root}assets/site.css">
<style>{KPI_CSS}</style>
<script src="{root}assets/plotly.min.js" defer></script>
<script src="{root}assets/site.js" defer></script>
</head>
<body>
<header class="topbar"><a class="brand" href="{root}index.html">{escape(APP_TITLE)}</a><nav>{_nav(active_slug, root)}</nav></header>
<main>
{body}
</main>
<footer>Data as of {escape(as_of)}. Sources: FRED (Federal Reserve Bank of St. Louis), the Atlanta Fed, the New York Fed, the U.S. Treasury and OMB.
Quarterly data is dated at quarter-end; gray bands mark NBER recessions.</footer>
{data_script}
</body>
</html>
"""


def _as_of() -> str:
    now = datetime.now(ZoneInfo("America/New_York"))
    return f"{now:%b} {now.day}, {now.year}, {now:%I:%M %p}".replace(" 0", " ") + " ET"


def build_site(out_dir: Path) -> BuildReport:
    """Fetch everything, build the site into out_dir (replacing it), and
    return a report. Raises BuildError, without touching out_dir, when there
    is no API key or too many charts failed to load.
    """
    if not has_api_key():
        raise BuildError("No FRED API key: set the FRED_API_KEY environment variable.")
    report = BuildReport()
    as_of = _as_of()
    pages: dict[str, str] = {}

    home_blocks = []
    for section in SECTIONS:
        kpis = kpi_row_html(section.load_kpis())
        chart_data: dict = {}
        cards = []
        for chart in section.charts:
            loaded = chart.load()
            report.charts += 1
            if any(loaded.errors.values()):
                report.failed_charts.append(f"{section.title}: {chart.title}")
            cards.append(_chart_card(chart, loaded, chart_data))
        head = (
            f'<div class="page-head"><h1>{section.icon} {escape(section.title)}</h1>'
            f'<div class="global-range"><span>Range for all charts</span>{_range_buttons("global-range", DEFAULT_RANGE)}</div></div>'
        )
        body = f'{head}<p class="asof">Data as of {escape(as_of)}</p>{kpis}<hr><div class="chart-grid">{"".join(cards)}</div>'
        pages[f"{section.slug}/index.html"] = _page(section.title, section.slug, "../", body, as_of, chart_data)
        home_blocks.append(
            f'<h2>{section.icon} {escape(section.title)}</h2>{kpis}'
            f'<p><a class="more" href="{section.slug}/">Open {escape(section.title)} charts →</a></p>'
        )

    if len(report.failed_charts) > MAX_FAILED_CHART_SHARE * report.charts:
        raise BuildError(
            f"{len(report.failed_charts)} of {report.charts} charts failed to load; not publishing. "
            + "; ".join(report.failed_charts)
        )

    home_body = (
        f'<h1>{escape(APP_TITLE)}</h1><p class="asof">The headline numbers from each section, as of {escape(as_of)}. '
        f"Open a section for its charts.</p>{''.join(home_blocks)}"
    )
    pages["index.html"] = _page(APP_TITLE, None, "", home_body, as_of, None)

    if out_dir.exists():
        shutil.rmtree(out_dir)
    (out_dir / "assets").mkdir(parents=True)
    for name in ("site.css", "site.js"):
        shutil.copy(ASSETS / name, out_dir / "assets" / name)
    (out_dir / "assets" / "plotly.min.js").write_text(plotly.offline.get_plotlyjs(), encoding="utf-8")
    (out_dir / ".nojekyll").write_text("")
    for rel_path, html in pages.items():
        path = out_dir / rel_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(html, encoding="utf-8")
        report.pages.append(rel_path)
    return report
