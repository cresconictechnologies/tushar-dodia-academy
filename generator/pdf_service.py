"""
PDF Generation Service using Jinja2 and Playwright Headless Chromium.
Renders pixel-perfect 8-page branded Psychometric Test Reports for any candidate.
"""
import os
import sys
import asyncio
import base64
from functools import lru_cache
from pathlib import Path
from typing import Dict, Any, Optional

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from jinja2 import Environment, FileSystemLoader
from engine.psychometric_evaluator import evaluate_full_psychometric
from engine.common import (
    EvaluationReport, StudentProfile, PerformanceSnapshot, BehaviourSnapshot,
    ExecutionFunnel, StrengthItem, RiskItem
)

TEMPLATES_DIR = BASE_DIR / "generator" / "templates"
OUTPUT_DIR = BASE_DIR / "dossier" / "downloads"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

LOGO_PATH = BASE_DIR / "web" / "static" / "img" / "logo.png"
ASSESSOR_PHOTO_PATH = BASE_DIR / "web" / "static" / "img" / "tushar_dodia" / "hero_avatar.jpg"
ASSESSOR_FALLBACK_PHOTO_PATH = BASE_DIR / "web" / "static" / "img" / "tushar_dodia" / "hero_portrait.jpg"

env = Environment(loader=FileSystemLoader(str(TEMPLATES_DIR)))


@lru_cache(maxsize=1)
def get_logo_base64() -> str:
    """Returns cached base64 encoded string of the official Dodia Academy emblem."""
    if LOGO_PATH.exists():
        try:
            with open(LOGO_PATH, "rb") as f:
                return base64.b64encode(f.read()).decode("utf-8")
        except Exception:
            return ""
    return ""


@lru_cache(maxsize=1)
def get_assessor_photo_base64() -> str:
    """Returns cached base64 encoded portrait of Mr. Tushar Dodia for report covers."""
    for p in (ASSESSOR_PHOTO_PATH, ASSESSOR_FALLBACK_PHOTO_PATH):
        if p.exists():
            try:
                with open(p, "rb") as f:
                    return base64.b64encode(f.read()).decode("utf-8")
            except Exception:
                continue
    return ""


@lru_cache(maxsize=2)
def _get_report_template(template_name: str = "report_senior.html"):
    return env.get_template(template_name)


_PDF_RENDER_LOCK = asyncio.Lock()
_PLAYWRIGHT_INSTANCE = None
_CHROMIUM_BROWSER = None
_BROWSER_LOOP = None


async def _get_shared_browser():
    """Returns a warm persistent Chromium browser instance to eliminate cold startup lag."""
    global _PLAYWRIGHT_INSTANCE, _CHROMIUM_BROWSER, _BROWSER_LOOP
    from playwright.async_api import async_playwright

    curr_loop = asyncio.get_running_loop()
    if _BROWSER_LOOP is not curr_loop or (_CHROMIUM_BROWSER is not None and not _CHROMIUM_BROWSER.is_connected()):
        _CHROMIUM_BROWSER = None
        _PLAYWRIGHT_INSTANCE = None
        _BROWSER_LOOP = curr_loop

    if _CHROMIUM_BROWSER is not None and _CHROMIUM_BROWSER.is_connected():
        return _CHROMIUM_BROWSER

    if _PLAYWRIGHT_INSTANCE is None:
        _PLAYWRIGHT_INSTANCE = await async_playwright().start()

    try:
        _CHROMIUM_BROWSER = await _PLAYWRIGHT_INSTANCE.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"],
        )
    except Exception:
        for ch in ("chrome", "msedge"):
            try:
                _CHROMIUM_BROWSER = await _PLAYWRIGHT_INSTANCE.chromium.launch(
                    channel=ch,
                    headless=True,
                    args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"],
                )
                break
            except Exception:
                continue
        if _CHROMIUM_BROWSER is None:
            raise
    return _CHROMIUM_BROWSER


async def close_pdf_browser():
    """Closes the warm Chromium browser gracefully on server shutdown."""
    global _PLAYWRIGHT_INSTANCE, _CHROMIUM_BROWSER
    try:
        if _CHROMIUM_BROWSER is not None:
            await _CHROMIUM_BROWSER.close()
    except Exception:
        pass
    _CHROMIUM_BROWSER = None
    try:
        if _PLAYWRIGHT_INSTANCE is not None:
            await _PLAYWRIGHT_INSTANCE.stop()
    except Exception:
        pass
    _PLAYWRIGHT_INSTANCE = None

def get_benchmark_shardul_report() -> EvaluationReport:
    """Returns the calibrated benchmark report for Shardul Jadhao."""
    student_info = {
        "name": "Shardul Jadhao",
        "student_class": "Class IX",
        "academic_score": "85%",
        "father_occupation": "Senior Government Official / Agri-Business Leader",
        "mother_occupation": "Homemaker & Family Foundation Director",
        "assessment_date": "March 2026",
        "report_id": "DA-2026-SR-0418"
    }
    responses = {
        "start something new": "Start strong but lose interest",
        "smartphones": "Get distracted after 15-20 mins",
        "pressure": "Perform under pressure",
        "feedback": "Feel defensive initially"
    }
    report, _ = evaluate_full_psychometric("senior", student_info, responses)
    return report

def build_evaluation_report_from_record(record: Dict[str, Any]) -> EvaluationReport:
    """
    Constructs a customized, authentic 8-page EvaluationReport object from any
    assessment submission record stored in the Admin Repository.
    """
    tier = record.get("tier", "senior").lower()
    student_name = record.get("student_name", "Student")
    student_class = record.get("student_class", "Class IX")
    academic_pct = record.get("academic_score", 85)
    report_id = record.get("id", "DA-2026-SR-0001")
    parent_name = record.get("parent_name", "Guardian")
    created_at = record.get("created_at", "May 2026")[:10]
    
    student_info = {
        "name": student_name,
        "student_class": student_class,
        "academic_score": f"{academic_pct}%",
        "school_name": record.get("school_name", ""),
        "company_name": record.get("school_name", ""),
        "father_name": parent_name,
        "father_occupation": f"Guardian / Family ({record.get('school_name', '')})",
        "mother_name": "Family Support",
        "mother_occupation": "Homemaker",
        "assessment_date": created_at,
        "report_id": report_id
    }
    
    responses = record.get("user_answers", {}) or {}
    meta = responses.get("__meta", {}) if isinstance(responses, dict) else {}
    if isinstance(meta, dict):
        if meta.get("city"):
            student_info["city"] = meta["city"]
        if meta.get("last_year_score"):
            student_info["academic_score"] = meta["last_year_score"]
        if meta.get("father_name"):
            student_info["father_name"] = meta["father_name"]
        if meta.get("father_occupation"):
            student_info["father_occupation"] = meta["father_occupation"]
        if meta.get("father_qualification"):
            student_info["father_qualification"] = meta["father_qualification"]
        if meta.get("mother_name"):
            student_info["mother_name"] = meta["mother_name"]
        if meta.get("mother_occupation"):
            student_info["mother_occupation"] = meta["mother_occupation"]
        if meta.get("mother_qualification"):
            student_info["mother_qualification"] = meta["mother_qualification"]

    full_answered = sum(1 for k in responses if str(k).startswith(("j", "s", "c", "b")) and str(k)[1:].isdigit()) >= 6

    report, _ = evaluate_full_psychometric(tier, student_info, responses)
    
    # Calibrate exact metrics from submission
    report.student.name = student_name
    report.student.student_class = student_class
    report.student.report_id = report_id
    if tier != "business" and not (isinstance(meta, dict) and meta.get("last_year_score")):
        report.student.academic_score = f"{academic_pct}%"
    report.student.assessment_date = created_at
    
    if full_answered:
        # Full 75/79-question evaluation already computed calibrated metrics, strengths, risks, careers & Hindi quotes
        return report

    if "consistency_risk" in record:
        report.consistency_risk = record["consistency_risk"]
    
    # Performance Snapshot overrides
    perf = record.get("performance", {})
    if perf:
        report.performance.analytical_thinking = perf.get("analytical_thinking", academic_pct)
        report.performance.creativity = perf.get("creativity", record.get("idea_score", 85))
        report.performance.consistency = perf.get("consistency", record.get("consistency_score", 40))
        report.performance.discipline = perf.get("discipline", int(record.get("consistency_score", 40) * 0.9))
        report.performance.leadership_potential = perf.get("leadership_potential", 55)
        report.performance.emotional_control = perf.get("emotional_control", 50)
    
    # Behaviour Snapshot overrides
    beh = record.get("behaviour", {})
    if beh:
        report.behaviour.start_enthusiasm = beh.get("start_enthusiasm", record.get("idea_score", 85))
        report.behaviour.task_completion = beh.get("task_completion", record.get("completion_score", 30))
        report.behaviour.planning_strength = beh.get("planning_strength", int(academic_pct * 0.85))
        report.behaviour.mid_task_follow_through = beh.get("mid_task_follow_through", record.get("completion_score", 30))
        report.behaviour.self_correction = beh.get("self_correction", 65)
        report.behaviour.conflict_handling = beh.get("conflict_handling", 45)

    # Execution Funnel
    idea_val = record.get("idea_score", 90)
    comp_val = record.get("completion_score", 30)
    report.execution_funnel.idea_generation = idea_val
    report.execution_funnel.task_completion_rate = comp_val
    report.execution_funnel.initial_execution = int((idea_val + comp_val) / 2)
    report.execution_funnel.mid_task_follow_through = comp_val

    # Custom strengths and risks if present
    custom_strengths = record.get("strengths")
    if custom_strengths and isinstance(custom_strengths, list) and len(custom_strengths) > 0:
        report.strengths = [
            StrengthItem(
                code=f"S-0{i+1}",
                title=s.split(":", 1)[-1].strip() if ":" in s else s,
                description=s,
                tag="KEY STRENGTH" if i < 3 else "RARE TRAIT"
            ) for i, s in enumerate(custom_strengths[:7])
        ]

    custom_risks = record.get("risks")
    if custom_risks and isinstance(custom_risks, list) and len(custom_risks) > 0:
        report.risks = [
            RiskItem(
                code=f"R-0{i+1}",
                title=r.split(":", 1)[-1].strip() if ":" in r else r,
                description=r,
                severity="HIGH RISK" if i < 2 else "MEDIUM"
            ) for i, r in enumerate(custom_risks[:6])
        ]

    if record.get("notes"):
        report.personality_quote = record.get("notes")
        
    return report

async def render_report_to_pdf(report: EvaluationReport, output_filename: str = "Shardul_Jadhao_Psychometric_Report.pdf") -> str:
    """Renders report Jinja2 template and generates A4 PDF via warm Playwright Chromium."""
    output_path = OUTPUT_DIR / output_filename

    # 1. Render HTML with live CMS branding & logo (note: do not hardcode stale template cache on dynamic CMS)
    brand_cfg = {}
    try:
        from engine.database import get_cms_section
        brand_cfg = get_cms_section("brand") or {}
    except Exception:
        brand_cfg = {}

    template = _get_report_template("report_senior.html")
    rendered_html = template.render(
        report=report,
        logo_base64=get_logo_base64(),
        assessor_photo_base64=get_assessor_photo_base64(),
        brand=brand_cfg,
    )

    # 2. Render to A4 PDF using shared warm Chromium browser (prevents OOM & cold boot delay)
    async with _PDF_RENDER_LOCK:
        browser = await _get_shared_browser()
        page = await browser.new_page()
        try:
            await page.set_content(rendered_html, wait_until="load")
            try:
                await asyncio.wait_for(page.evaluate("() => document.fonts ? document.fonts.ready : Promise.resolve()"), timeout=2.5)
            except Exception:
                pass
            await page.pdf(
                path=str(output_path),
                format="A4",
                print_background=True,
                margin={"top": "0", "bottom": "0", "left": "0", "right": "0"},
            )
        finally:
            await page.close()

    return str(output_path)

if __name__ == "__main__":
    report = get_benchmark_shardul_report()
    pdf_file = asyncio.run(render_report_to_pdf(report))
    print(f"Generated benchmark PDF successfully: {pdf_file}")
