from __future__ import annotations

import logging
from pathlib import Path
from typing import List

import pandas as pd

from scanner.config import Config
from .base import AgentContext, BaseAgent

logger = logging.getLogger(__name__)


class ReportAgent(BaseAgent):
    name = "report"

    async def run(self, ctx: AgentContext) -> AgentContext:
        config = ctx.config
        output_dir = Path(config.get("app.output_dir"))
        output_dir.mkdir(parents=True, exist_ok=True)

        long_df: pd.DataFrame = ctx.get("long_candidates", pd.DataFrame())
        short_df: pd.DataFrame = ctx.get("short_candidates", pd.DataFrame())
        debug_df: pd.DataFrame = ctx.get("triple_screen", pd.DataFrame())

        long_path = output_dir / config.get("outputs.long_csv", "long_candidates.csv")
        short_path = output_dir / config.get("outputs.short_csv", "short_candidates.csv")
        debug_path = output_dir / config.get("outputs.debug_signals", "debug_signals.parquet")
        report_md_path = output_dir / config.get("outputs.report_md", "report.md")
        report_html_path = output_dir / config.get("outputs.report_html", "report.html")

        if not long_df.empty:
            long_df.to_csv(long_path, index=False)
        else:
            long_df.to_csv(long_path, index=False)

        if not short_df.empty:
            short_df.to_csv(short_path, index=False)
        else:
            short_df.to_csv(short_path, index=False)

        self._write_debug(debug_df, debug_path)
        report_md = self._build_report_markdown(long_df, short_df, debug_df)
        report_md_path.write_text(report_md)
        report_html_path.write_text(self._build_report_html(long_df, short_df, debug_df))

        ctx.put("outputs", {
            "long_csv": str(long_path),
            "short_csv": str(short_path),
            "debug_signals": str(debug_path),
            "report_md": str(report_md_path),
            "report_html": str(report_html_path),
        })
        return ctx

    def _write_debug(self, frame: pd.DataFrame, path: Path) -> None:
        if path.suffix == ".parquet":
            try:
                frame.to_parquet(path, index=False)
                return
            except Exception:
                path = path.with_suffix(".csv")
        frame.to_csv(path, index=False)

    def _build_report_markdown(self, long_df: pd.DataFrame, short_df: pd.DataFrame, debug_df: pd.DataFrame) -> str:
        sections: List[str] = []
        sections.append("# Triple Screen Scan Report")
        sections.append("")
        sections.append(f"Long candidates: {len(long_df)}")
        sections.append(f"Short candidates: {len(short_df)}")
        sections.append("")

        if not long_df.empty:
            sections.append("## Long Candidates")
            sections.append(long_df.head(50).to_markdown(index=False))
            sections.append("")
        if not short_df.empty:
            sections.append("## Short Candidates")
            sections.append(short_df.head(50).to_markdown(index=False))
            sections.append("")

        if not debug_df.empty:
            sections.append("## Screen Explanations")
            explain = debug_df[[
                "symbol",
                "data_source",
                "weekly_slope",
                "daily_force_sign",
                "long_screen1",
                "long_screen2",
                "short_screen1",
                "short_screen2",
            ]].copy()
            explain["explanation"] = explain.apply(
                lambda row: _explanation(row),
                axis=1,
            )
            sections.append(explain.to_markdown(index=False))

        return "\n".join(sections)

    def _build_report_html(self, long_df: pd.DataFrame, short_df: pd.DataFrame, debug_df: pd.DataFrame) -> str:
        html_parts: List[str] = []
        html_parts.append("<html><head><meta charset='utf-8'><title>Triple Screen Scan</title></head><body>")
        html_parts.append(f"<h1>Triple Screen Scan Report</h1>")
        html_parts.append(f"<p>Long candidates: {len(long_df)}<br>Short candidates: {len(short_df)}</p>")
        if not long_df.empty:
            html_parts.append("<h2>Long Candidates</h2>")
            html_parts.append(long_df.head(50).to_html(index=False))
        if not short_df.empty:
            html_parts.append("<h2>Short Candidates</h2>")
            html_parts.append(short_df.head(50).to_html(index=False))
        if not debug_df.empty:
            html_parts.append("<h2>Screen Explanations</h2>")
            explain = debug_df[[
                "symbol",
                "data_source",
                "weekly_slope",
                "daily_force_sign",
                "long_screen1",
                "long_screen2",
                "short_screen1",
                "short_screen2",
            ]].copy()
            explain["explanation"] = explain.apply(lambda row: _explanation(row), axis=1)
            html_parts.append(explain.to_html(index=False))
        html_parts.append("</body></html>")
        return "\n".join(html_parts)


def _explanation(row: pd.Series) -> str:
    if row["long_screen1"] and row["long_screen2"]:
        return "Weekly tide up + Force Index below 0 -> trailing buy-stop"
    if row["short_screen1"] and row["short_screen2"]:
        return "Weekly tide down + Force Index above 0 -> trailing sell-stop"
    if row["weekly_slope"] == "UP":
        return "Weekly tide up but daily oscillator not in pullback"
    if row["weekly_slope"] == "DOWN":
        return "Weekly tide down but daily oscillator not in rally"
    return "Weekly tide flat or unclear"
