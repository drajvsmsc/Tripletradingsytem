from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

import pandas as pd
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from scanner.agents.coordinator import Coordinator
from scanner.config import load_config
from scanner.logging import setup_logging

BASE_DIR = Path(__file__).resolve().parent

app = FastAPI(title="Triple Screen Scanner")
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")

templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


class ScanRequest(BaseModel):
    universe: Optional[str] = None
    asof: Optional[str] = None
    mode: Optional[str] = None


@app.get("/", response_class=HTMLResponse)
def index(request: Request) -> HTMLResponse:
    return templates.TemplateResponse("index.html", {"request": request})


@app.post("/api/scan")
def run_scan(payload: ScanRequest) -> JSONResponse:
    if payload.mode:
        os.environ["SCANNER_MODE"] = payload.mode
    config = load_config()
    setup_logging(config.get("app.log_level", "INFO"))
    coordinator = Coordinator(config)
    ctx = coordinator.run(universe=payload.universe, asof=payload.asof)
    outputs = ctx.get("outputs", {})

    long_df = pd.read_csv(outputs.get("long_csv", "")) if outputs.get("long_csv") else pd.DataFrame()
    short_df = pd.read_csv(outputs.get("short_csv", "")) if outputs.get("short_csv") else pd.DataFrame()

    return JSONResponse(
        {
            "outputs": outputs,
            "long": long_df.to_dict(orient="records"),
            "short": short_df.to_dict(orient="records"),
        }
    )


@app.get("/report", response_class=HTMLResponse)
def latest_report() -> HTMLResponse:
    config = load_config()
    report_path = Path(config.get("app.output_dir")) / config.get("outputs.report_html", "report.html")
    if report_path.exists():
        return HTMLResponse(report_path.read_text())
    return HTMLResponse("<h2>No report generated yet.</h2>")
