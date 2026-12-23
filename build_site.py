"""Build the dashboard as a static website.

    FRED_API_KEY=your_key python build_site.py [--out _site]

Exits non-zero, writing nothing, if there is no key or too many charts fail
to load, so a scheduled publish keeps the previous site in that case.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from streamlit import logger as streamlit_logger

# The data layer uses Streamlit's caching, which logs "no runtime" warnings
# for every call made outside `streamlit run` — including at import time.
streamlit_logger.set_log_level("error")

from dashboard.static_site.builder import BuildError, build_site  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=Path("_site"), help="output folder (default: _site)")
    args = parser.parse_args()
    try:
        report = build_site(args.out)
    except BuildError as exc:
        print(f"Build failed: {exc}", file=sys.stderr)
        return 1
    print(f"Built {len(report.pages)} pages ({report.charts} charts) into {args.out}/")
    for failed in report.failed_charts:
        print(f"  data issue: {failed}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
