"""
Tushar Dodia & Dodia Academy - Production Web Portal & Diagnostic Platform
FastAPI server serving dynamic pages, API endpoints, photo archive, video vault,
and on-demand personalized PDF psychometric report generation with Executive Admin Panel.
"""
import os
import re
import sys
import csv
import html as html_lib
import io
import json
import random
import asyncio
import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional, List, Tuple

import secrets
from urllib.parse import urlencode
import httpx
from fastapi import FastAPI, Request, HTTPException, Form, UploadFile, File
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.responses import JSONResponse, FileResponse, RedirectResponse, Response
from pydantic import BaseModel

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from engine.scorer_senior import SeniorScoringEngine
from engine.scorer_junior import JuniorScoringEngine
from engine.psychometric_evaluator import load_question_bank, evaluate_full_psychometric, reload_question_bank
from engine.database import (
    get_all_submissions,
    get_submission_by_id,
    save_new_submission,
    update_submission,
    update_submission_pdf,
    delete_submission,
    delete_all_submissions,
    get_all_inquiries,
    get_inquiry_by_id,
    save_new_inquiry,
    update_inquiry,
    delete_inquiry,
    sync_json_backups,
    db_insert_or_replace_submission_raw,
    db_insert_or_replace_inquiry_raw,
    get_db_connection,
    close_pg_pool,
    get_database_status,
    get_cms_section,
    save_cms_section,
    get_all_cms_content,
    reorder_homepage_sections,
    reset_cms_section,
    DEFAULT_CMS_DATA,
    get_all_videos,
    get_video_by_id,
    save_new_video,
    update_video,
    delete_video,
    extract_youtube_id,
    get_all_photos,
    get_photo_by_id,
    save_new_photo,
    update_photo,
    delete_photo,
    save_uploaded_asset,
    get_uploaded_asset,
    PHOTO_CATEGORY_MAP,
    get_student_by_email,
    get_student_by_id,
    upsert_google_student,
    create_email_student,
    touch_student_login,
    update_student_plan,
    update_student_profile,
    set_submission_unlocked,
    get_student_submissions,
    get_all_students,
    create_cohort_code,
    list_cohort_codes,
    delete_cohort_code,
    redeem_cohort_code,
    log_student_habit,
    get_student_habits,
    get_admin_setting,
    set_admin_setting,
    delete_admin_setting,
    create_portal_item,
    list_portal_items,
    delete_portal_item,
    save_business_finder_submission,
    get_business_finder_by_id,
    get_business_finder_for_student,
    get_all_business_finder_submissions,
    delete_business_finder_submission,
    export_full_backup,
    import_full_backup,
)
from engine.careers_data import CAREER_LIBRARY, filter_careers, recommend_careers_for_submission
from engine.security import (
    SecurityHeadersMiddleware,
    ADMIN_COOKIE_NAME,
    STUDENT_COOKIE_NAME,
    is_request_authenticated,
    create_authenticated_session,
    verify_admin_credentials,
    revoke_session,
    is_ip_locked,
    record_login_attempt,
    hash_password,
    verify_password,
    verify_master_key,
    is_master_key_configured,
    create_student_auth_session,
    get_authenticated_student,
    revoke_student_session,
)
from generator.pdf_service import (
    render_report_to_pdf, get_benchmark_shardul_report,
    build_evaluation_report_from_record, close_pdf_browser
)

app = FastAPI(
    title="Tushar Dodia | Dodia Academy",
    description="Modern Strategy. Ancient Wisdom. Corporate Leadership & Student Psychometric Evaluation.",
    version="2.3.0"
)

logger = logging.getLogger("dodia.app")

async def keep_alive_background_daemon():
    """
    Self-sustaining keep-alive daemon:
    Sends an external HTTPS request to the public portal URL every 8 minutes
    through Render's public edge router, resetting the 15-minute inactivity idle
    timer and preventing container sleep while active.
    """
    await asyncio.sleep(45)  # Allow container to complete startup
    app_url = os.getenv("RENDER_EXTERNAL_URL", "https://tushar-dodia-academy.onrender.com").rstrip("/")
    health_url = f"{app_url}/api/health"
    logger.info("Keep-alive self-ping daemon initiated for %s", health_url)
    
    async with httpx.AsyncClient(timeout=45.0) as client:
        while True:
            await asyncio.sleep(8 * 60)  # Ping every 8 minutes
            try:
                r = await client.get(health_url, headers={"User-Agent": "RenderKeepAliveDaemon/2.0"})
                logger.info("Keep-alive ping sent to %s -> HTTP %s", health_url, r.status_code)
            except Exception as e:
                logger.warning("Keep-alive ping warning: %s", e)

@app.on_event("startup")
async def startup_event():
    asyncio.create_task(keep_alive_background_daemon())


@app.on_event("shutdown")
async def shutdown_event():
    await close_pdf_browser()
    close_pg_pool()


_PENDING_PDF_TASKS: Dict[str, asyncio.Task] = {}


async def _background_render_submission_pdf(report_id: str, eval_report: Any, custom_pdf_filename: str):
    try:
        await render_report_to_pdf(eval_report, output_filename=custom_pdf_filename)
        update_submission_pdf(report_id, custom_pdf_filename)
    except Exception as e:
        logger.warning("Background PDF pre-render skipped for %s: %s", report_id, e)
    finally:
        _PENDING_PDF_TASKS.pop(report_id, None)


async def _ensure_report_pdf_file(record: Dict[str, Any]) -> Tuple[Path, str]:
    """Ensures the 8-page dossier PDF exists on disk, awaiting any in-flight background render."""
    report_id = record.get("id", "DA-2026-SR-0001")
    clean_name = record.get("student_name", "Student").replace(" ", "_")
    custom_pdf_filename = record.get("pdf_filename") or f"{clean_name}_{report_id}.pdf"
    output_pdf = DOSSIER_DIR / "downloads" / custom_pdf_filename

    pending_task = _PENDING_PDF_TASKS.get(report_id)
    if pending_task and not pending_task.done():
        try:
            await pending_task
        except Exception:
            pass

    if not output_pdf.exists():
        if report_id == "DA-2026-SR-0418":
            eval_report = get_benchmark_shardul_report()
        else:
            eval_report = build_evaluation_report_from_record(record)
        await render_report_to_pdf(eval_report, output_filename=custom_pdf_filename)
        record["pdf_filename"] = custom_pdf_filename
        update_submission_pdf(report_id, custom_pdf_filename)

    return output_pdf, clean_name

# Apply OWASP Top 10 Defensive Security Headers
app.add_middleware(SecurityHeadersMiddleware)

# Mount Static Directories
STATIC_DIR = BASE_DIR / "web" / "static"
DOSSIER_DIR = BASE_DIR / "dossier"

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
app.mount("/dossier", StaticFiles(directory=str(DOSSIER_DIR)), name="dossier")

# Templates
TEMPLATES_DIR = BASE_DIR / "web" / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

# Cached Data Stores
PHOTOS_CSV = DOSSIER_DIR / "PHOTO_INDEX.csv"
VIDEOS_JSON = DOSSIER_DIR / "youtube_videos.json"

def is_admin_authenticated(request: Request) -> bool:
    """Verifies cryptographic session signature and database active session."""
    return is_request_authenticated(request)


def _google_oauth_config() -> tuple[str, str]:
    cid = os.getenv("GOOGLE_CLIENT_ID", "").strip() or get_admin_setting("google_client_id").strip()
    csec = os.getenv("GOOGLE_CLIENT_SECRET", "").strip() or get_admin_setting("google_client_secret").strip()
    return cid, csec


def _safe_next_url(next_url: Optional[str], fallback: str = "/assessment") -> str:
    if next_url and isinstance(next_url, str) and next_url.startswith("/") and not next_url.startswith("//"):
        return next_url
    return fallback


def _extract_wa_digits(cms_data: Dict[str, Any]) -> str:
    raw = str((cms_data.get("contact") or {}).get("whatsapp") or "917741823212")
    digits = "".join(ch for ch in raw if ch.isdigit())
    return digits or "917741823212"


def _student_class_tier(student_class: Optional[str]) -> Optional[str]:
    """Maps a student's Class / Grade string strictly to 'junior' (1-6), 'senior' (7-10), or 'college' (11-12/College)."""
    raw = (student_class or "").strip().lower()
    if not raw:
        return None
    if re.search(
        r"\b(?:1[12])(?:th)?\b|11\s*[-–to]+\s*12|\b(?:xi|xii)\b|college|fyjc|syjc|b\.?com|b\.?sc|b\.?tech|b\.?e\.?|bba|bca|diploma|degree|\bug\b|\bpg\b",
        raw,
    ):
        return "college"
    if re.search(
        r"\b(?:[789]|10)(?:th)?\b|7\s*[-–to]+\s*10|\b(?:vii|viii|ix|x)\b|senior|high\s*school",
        raw,
    ):
        return "senior"
    if re.search(
        r"\b[1-6](?:st|nd|rd|th)?\b|1\s*[-–to]+\s*6|\b(?:class|std|grade)\s+(?:i|ii|iii|iv|v|vi)\b|junior|primary|kg|nursery|lkg|ukg|sr\.?\s*kg|jr\.?\s*kg",
        raw,
    ):
        return "junior"
    return None


def _render_template(request: Request, name: str, active_page: str, extra: Optional[Dict[str, Any]] = None):
    cms_data = get_all_cms_content()
    cid, csec = _google_oauth_config()
    student = get_authenticated_student(request)
    is_admin = is_admin_authenticated(request)
    student_tier = None
    if student and (student.get("account_type") or "student") != "business":
        student_tier = _student_class_tier(student.get("student_class"))
    ctx = {
        "active_page": active_page,
        "is_admin": is_admin,
        "student": student,
        "student_tier": student_tier,
        "google_oauth_enabled": bool(cid and csec),
        "cms": cms_data,
        "wa_num": _extract_wa_digits(cms_data),
    }
    if extra:
        ctx.update(extra)
    return templates.TemplateResponse(request=request, name=name, context=ctx)

def load_photos():
    photos = get_all_photos()
    if photos:
        return photos
    photos = []
    if PHOTOS_CSV.exists():
        with open(PHOTOS_CSV, mode="r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                rel = row.get("relative_path", "")
                row["image_url"] = f"/dossier/{rel}" if rel else ""
                photos.append(row)
    return photos

def load_videos():
    vids = get_all_videos()
    if vids:
        return vids
    if VIDEOS_JSON.exists():
        with open(VIDEOS_JSON, mode="r", encoding="utf-8") as f:
            return json.load(f)
    return []

def load_submissions() -> List[Dict[str, Any]]:
    """Loads all student diagnostic assessments directly from SQLite database."""
    return get_all_submissions()

def save_submissions(submissions: List[Dict[str, Any]]):
    """Synchronizes submissions into database and updates JSON mirror."""
    for s in submissions:
        save_new_submission(s)

def load_inquiries() -> List[Dict[str, Any]]:
    """Loads all client inquiries directly from database."""
    return get_all_inquiries()

def save_inquiries(inquiries: List[Dict[str, Any]]):
    """Synchronizes inquiries into database and updates JSON mirror."""
    for inq in inquiries:
        save_new_inquiry(inq)

CACHED_PHOTOS = load_photos()
CACHED_VIDEOS = load_videos()

# ==============================================================================
# Health Check Endpoint
# ==============================================================================

@app.get("/api/health")
@app.get("/healthz")
async def health_check():
    """
    Dedicated health check endpoint reporting repository, database engine, cache, and system status.
    """
    db_status = get_database_status()
    return {
        "status": "healthy",
        "service": "Tushar Dodia Academy Production Portal",
        "timestamp": datetime.now().isoformat(),
        "database": db_status,
        "repository": {
            "submissions_count": len(load_submissions()),
            "inquiries_count": len(load_inquiries())
        },
        "media_cache": {
            "photos_count": len(CACHED_PHOTOS),
            "videos_count": len(CACHED_VIDEOS)
        }
    }

# ==============================================================================
# HTML Page Routes (Public)
# ==============================================================================

@app.get("/")
async def home_page(request: Request):
    return _render_template(
        request,
        "index.html",
        "home",
        {"photos_count": len(CACHED_PHOTOS), "videos_count": len(CACHED_VIDEOS)},
    )


@app.get("/careers")
async def careers_page(request: Request):
    """Career pathways are shown exclusively inside the student portal based on test reports."""
    student = get_authenticated_student(request)
    if student:
        if (student.get("account_type") or "student") == "business":
            return RedirectResponse(url="/business/dashboard", status_code=302)
        return RedirectResponse(url="/student/dashboard#career-recommendations", status_code=302)
    return RedirectResponse(url="/student/login?next=/student/dashboard", status_code=302)


@app.get("/about")
async def about_page(request: Request):
    return _render_template(request, "about.html", "about")


@app.get("/assessment")
async def assessment_page(request: Request):
    student = get_authenticated_student(request)
    is_admin = is_admin_authenticated(request)
    allowed = _allowed_tiers_for_session(student, is_admin)
    initial_bank = None
    if allowed:
        full_bank = load_question_bank()
        initial_bank = {
            t_key: full_bank.get(t_key)
            for t_key in ("swot5", "junior", "senior", "college", "business")
            if t_key in allowed and full_bank.get(t_key)
        }
    return _render_template(
        request,
        "assessment.html",
        "assessment",
        {"initial_question_bank": initial_bank},
    )


@app.get("/services")
async def services_page(request: Request):
    return _render_template(request, "services.html", "services")


@app.get("/gallery")
async def gallery_page(request: Request):
    return _render_template(request, "gallery.html", "gallery", {"photos": CACHED_PHOTOS})


@app.get("/videos")
async def videos_page(request: Request):
    return _render_template(request, "videos.html", "videos", {"videos": CACHED_VIDEOS})


@app.get("/contact")
async def contact_page(request: Request):
    return _render_template(request, "contact.html", "contact")


# ==============================================================================
# Multi-Student Authentication (Google OAuth 2.0 + Email Signup) & Portal
# ==============================================================================

def _set_student_cookie(request: Request, response: Response, token: str):
    proto = request.headers.get("x-forwarded-proto", request.url.scheme)
    response.set_cookie(
        key=STUDENT_COOKIE_NAME,
        value=token,
        httponly=True,
        max_age=7 * 24 * 3600,
        samesite="lax",
        secure=(proto == "https"),
        path="/",
    )


def _google_redirect_uri(request: Request) -> str:
    override = os.getenv("GOOGLE_REDIRECT_URI", "").strip()
    if override:
        return override
    proto = request.headers.get("x-forwarded-proto", request.url.scheme)
    host = request.headers.get("x-forwarded-host", request.headers.get("host", request.url.netloc))
    return f"{proto}://{host}/auth/google/callback"


@app.get("/student/login")
@app.get("/student/signup")
async def student_login_page(request: Request, next: Optional[str] = "/student/dashboard", mode: Optional[str] = None, google_pending: Optional[str] = None, error: Optional[str] = None):
    student = get_authenticated_student(request)
    safe_next = _safe_next_url(next, "/student/dashboard")
    if student:
        if (student.get("account_type") or "student") == "business":
            return RedirectResponse(url="/business/dashboard", status_code=302)
        return RedirectResponse(url="/student/dashboard", status_code=302)
    default_mode = "signup" if ("signup" in request.url.path or mode == "signup") else "login"
    return _render_template(
        request,
        "student_login.html",
        "student_login",
        {
            "next_url": safe_next,
            "default_mode": default_mode,
            "google_pending": bool(google_pending),
            "oauth_error": error or "",
        },
    )


@app.get("/business/login")
@app.get("/business/signup")
async def business_login_page(request: Request, next: Optional[str] = "/business/dashboard", mode: Optional[str] = None, google_pending: Optional[str] = None, error: Optional[str] = None):
    user = get_authenticated_student(request)
    safe_next = _safe_next_url(next, "/business/dashboard")
    if user:
        return RedirectResponse(url=safe_next if (user.get("account_type") or "student") == "business" else "/student/dashboard", status_code=302)
    default_mode = "signup" if ("signup" in request.url.path or mode == "signup") else "login"
    return _render_template(
        request,
        "business_login.html",
        "business_login",
        {
            "next_url": safe_next,
            "default_mode": default_mode,
            "google_pending": bool(google_pending),
            "oauth_error": error or "",
        },
    )


@app.get("/auth/google")
async def auth_google_start(request: Request, next: Optional[str] = "/student/dashboard", account_type: Optional[str] = "student"):
    cid, csec = _google_oauth_config()
    acct_type = "business" if str(account_type or "").lower() == "business" else "student"
    fallback_next = "/business/dashboard" if acct_type == "business" else "/student/dashboard"
    safe_next = fallback_next if acct_type == "student" else _safe_next_url(next, fallback_next)
    if not cid or not csec:
        login_path = "/business/login" if acct_type == "business" else "/student/login"
        return RedirectResponse(
            url=f"{login_path}?google_pending=1&next={safe_next}",
            status_code=302,
        )

    state = secrets.token_urlsafe(24)
    redirect_uri = _google_redirect_uri(request)
    params = urlencode({
        "client_id": cid,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "access_type": "online",
        "prompt": "select_account",
    })
    resp = RedirectResponse(url=f"https://accounts.google.com/o/oauth2/v2/auth?{params}", status_code=302)
    proto = request.headers.get("x-forwarded-proto", request.url.scheme)
    cookie_payload = json.dumps({"state": state, "next": safe_next, "account_type": acct_type})
    resp.set_cookie(
        key="dodia_oauth_state",
        value=cookie_payload,
        httponly=True,
        max_age=600,
        samesite="lax",
        secure=(proto == "https"),
        path="/",
    )
    return resp


@app.get("/auth/google/callback")
async def auth_google_callback(request: Request, code: Optional[str] = None, state: Optional[str] = None, error: Optional[str] = None):
    cid, csec = _google_oauth_config()
    raw_cookie = request.cookies.get("dodia_oauth_state", "")
    acct_type = "student"
    try:
        saved = json.loads(raw_cookie)
        expected_state = saved.get("state", "")
        acct_type = "business" if str(saved.get("account_type") or "").lower() == "business" else "student"
        safe_next = "/business/dashboard" if acct_type == "business" else "/student/dashboard"
    except Exception:
        expected_state = ""
        safe_next = "/student/dashboard"

    login_path = "/business/login" if acct_type == "business" else "/student/login"
    if error:
        return RedirectResponse(url=f"{login_path}?error=Google+sign-in+was+cancelled", status_code=302)
    if not cid or not csec or not code or not state:
        return RedirectResponse(url=f"{login_path}?error=Invalid+Google+OAuth+response", status_code=302)
    if not expected_state or not secrets.compare_digest(state, expected_state):
        return RedirectResponse(url=f"{login_path}?error=Security+check+failed+please+retry", status_code=302)

    redirect_uri = _google_redirect_uri(request)
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            token_resp = await client.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "code": code,
                    "client_id": cid,
                    "client_secret": csec,
                    "redirect_uri": redirect_uri,
                    "grant_type": "authorization_code",
                },
            )
            token_data = token_resp.json()
            access_token = token_data.get("access_token")
            if not access_token:
                return RedirectResponse(url=f"{login_path}?error=Google+token+exchange+failed", status_code=302)

            user_resp = await client.get(
                "https://www.googleapis.com/oauth2/v3/userinfo",
                headers={"Authorization": f"Bearer {access_token}"},
            )
            profile = user_resp.json()
    except Exception as e:
        logger.error("Google OAuth callback error: %s", e)
        return RedirectResponse(url=f"{login_path}?error=Could+not+reach+Google+servers", status_code=302)

    email = (profile.get("email") or "").strip().lower()
    if not email or profile.get("email_verified") is False:
        return RedirectResponse(url=f"{login_path}?error=Verified+Google+email+required", status_code=302)

    student = upsert_google_student(
        email=email,
        name=profile.get("name") or email.split("@")[0],
        google_sub=profile.get("sub") or "",
        avatar_url=profile.get("picture") or "",
        account_type=acct_type,
    )
    if not student:
        return RedirectResponse(url=f"{login_path}?error=Account+creation+failed", status_code=302)

    final_next = "/business/dashboard" if (student.get("account_type") or "student") == "business" else "/student/dashboard"
    client_ip = request.headers.get("x-forwarded-for", request.client.host if request.client else "127.0.0.1").split(",")[0].strip()
    session_token = create_student_auth_session(student["id"], ip=client_ip)
    resp = RedirectResponse(url=final_next, status_code=302)
    resp.delete_cookie("dodia_oauth_state", path="/")
    _set_student_cookie(request, resp, session_token)
    return resp


class StudentSignupRequest(BaseModel):
    name: str
    email: str
    password: str
    student_class: Optional[str] = ""
    school_name: Optional[str] = ""
    phone: Optional[str] = ""
    address: Optional[str] = ""
    next_url: Optional[str] = "/assessment"


class StudentLoginRequest(BaseModel):
    email: str
    password: str
    next_url: Optional[str] = "/assessment"


@app.post("/api/student/signup")
async def api_student_signup(data: StudentSignupRequest, request: Request):
    name = (data.name or "").strip()
    email = (data.email or "").strip().lower()
    password = data.password or ""
    if len(name) < 2:
        raise HTTPException(status_code=400, detail="Please enter student full name.")
    if "@" not in email or "." not in email.split("@")[-1]:
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")
    if len(password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters.")
    if get_student_by_email(email):
        raise HTTPException(status_code=409, detail="An account with this email already exists. Please sign in instead.")

    student = create_email_student(
        email=email,
        name=name,
        password_hash=hash_password(password),
        student_class=data.student_class or "",
        school_name=data.school_name or "",
        phone=data.phone or "",
        address=data.address or "",
    )
    if not student:
        raise HTTPException(status_code=500, detail="Could not create student account.")

    client_ip = request.headers.get("x-forwarded-for", request.client.host if request.client else "127.0.0.1").split(",")[0].strip()
    token = create_student_auth_session(student["id"], ip=client_ip)
    stu_tier = _student_class_tier(student.get("student_class"))
    resp = JSONResponse({"success": True, "student": {"id": student["id"], "name": student["name"], "email": student["email"], "plan_tier": student["plan_tier"], "student_class": student.get("student_class", ""), "student_tier": stu_tier}, "redirect": "/student/dashboard"})
    _set_student_cookie(request, resp, token)
    return resp


@app.post("/api/student/login")
async def api_student_login(data: StudentLoginRequest, request: Request):
    client_ip = request.headers.get("x-forwarded-for", request.client.host if request.client else "127.0.0.1").split(",")[0].strip()
    if is_ip_locked(client_ip):
        raise HTTPException(status_code=429, detail="Too many failed login attempts. Please retry after 15 minutes.")

    email = (data.email or "").strip().lower()
    password = data.password or ""
    student = get_student_by_email(email)
    if not student:
        record_login_attempt(client_ip, False)
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    if (student.get("account_type") or "student").lower() == "business":
        raise HTTPException(status_code=403, detail="This account belongs to the Business Executive Portal. Please use Business Login.")

    master_ok = verify_master_key(password)
    if not master_ok:
        if not student.get("password_hash"):
            record_login_attempt(client_ip, False)
            raise HTTPException(status_code=401, detail="This account uses Google Sign-In. Please click Continue with Google.")
        if not verify_password(password, student["password_hash"]):
            record_login_attempt(client_ip, False)
            raise HTTPException(status_code=401, detail="Invalid email or password.")

    record_login_attempt(client_ip, True)
    if master_ok:
        logger.warning("Master key student login granted for email=%s from ip=%s", email, client_ip)
    touch_student_login(student["id"])
    token = create_student_auth_session(student["id"], ip=client_ip)
    stu_tier = _student_class_tier(student.get("student_class"))
    resp = JSONResponse({"success": True, "student": {"id": student["id"], "name": student["name"], "email": student["email"], "plan_tier": student["plan_tier"], "student_class": student.get("student_class", ""), "student_tier": stu_tier}, "redirect": "/student/dashboard"})
    _set_student_cookie(request, resp, token)
    return resp


@app.get("/api/student/me")
async def api_student_me(request: Request):
    student = get_authenticated_student(request)
    if not student:
        return {"authenticated": False, "student": None}
    acct = (student.get("account_type") or "student").lower()
    stu_tier = _student_class_tier(student.get("student_class")) if acct != "business" else "business"
    return {
        "authenticated": True,
        "student": {
            "id": student["id"],
            "name": student["name"],
            "email": student["email"],
            "avatar_url": student.get("avatar_url", ""),
            "plan_tier": student.get("plan_tier", "free"),
            "account_type": acct,
            "student_class": student.get("student_class", ""),
            "student_tier": stu_tier,
            "school_name": student.get("school_name", ""),
            "phone": student.get("phone", ""),
            "address": student.get("address", ""),
        },
    }


@app.get("/student/logout")
async def student_logout(request: Request):
    resp = RedirectResponse(url="/", status_code=302)
    revoke_student_session(request, resp)
    return resp


class BusinessSignupRequest(BaseModel):
    name: str
    email: str
    password: str
    company_name: Optional[str] = ""
    designation: Optional[str] = ""
    city: Optional[str] = ""
    phone: Optional[str] = ""
    address: Optional[str] = ""
    next_url: Optional[str] = "/business/dashboard"


class BusinessLoginRequest(BaseModel):
    email: str
    password: str
    next_url: Optional[str] = "/business/dashboard"


@app.post("/api/business/signup")
async def api_business_signup(data: BusinessSignupRequest, request: Request):
    name = (data.name or "").strip()
    email = (data.email or "").strip().lower()
    password = data.password or ""
    if len(name) < 2:
        raise HTTPException(status_code=400, detail="Please enter your full name.")
    if "@" not in email or "." not in email.split("@")[-1]:
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")
    if len(password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters.")
    if get_student_by_email(email):
        raise HTTPException(status_code=409, detail="An account with this email already exists. Please sign in instead.")

    user = create_email_student(
        email=email,
        name=name,
        password_hash=hash_password(password),
        phone=data.phone or "",
        account_type="business",
        company_name=data.company_name or "",
        designation=data.designation or "",
        city=data.city or "",
        address=data.address or "",
    )
    if not user:
        raise HTTPException(status_code=500, detail="Could not create business account.")

    client_ip = request.headers.get("x-forwarded-for", request.client.host if request.client else "127.0.0.1").split(",")[0].strip()
    token = create_student_auth_session(user["id"], ip=client_ip)
    safe_next = _safe_next_url(data.next_url, "/business/dashboard")
    resp = JSONResponse({"success": True, "user": {"id": user["id"], "name": user["name"], "email": user["email"], "account_type": "business"}, "redirect": safe_next})
    _set_student_cookie(request, resp, token)
    return resp


@app.post("/api/business/login")
async def api_business_login(data: BusinessLoginRequest, request: Request):
    client_ip = request.headers.get("x-forwarded-for", request.client.host if request.client else "127.0.0.1").split(",")[0].strip()
    if is_ip_locked(client_ip):
        raise HTTPException(status_code=429, detail="Too many failed login attempts. Please retry after 15 minutes.")

    email = (data.email or "").strip().lower()
    password = data.password or ""
    user = get_student_by_email(email)
    if not user:
        record_login_attempt(client_ip, False)
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    if (user.get("account_type") or "student").lower() != "business":
        raise HTTPException(status_code=403, detail="This account belongs to the Student Portal. Please use Student Login.")

    master_ok = verify_master_key(password)
    if not master_ok:
        if not user.get("password_hash"):
            record_login_attempt(client_ip, False)
            raise HTTPException(status_code=401, detail="This account uses Google Sign-In. Please click Continue with Google.")
        if not verify_password(password, user["password_hash"]):
            record_login_attempt(client_ip, False)
            raise HTTPException(status_code=401, detail="Invalid email or password.")

    record_login_attempt(client_ip, True)
    touch_student_login(user["id"])
    token = create_student_auth_session(user["id"], ip=client_ip)
    safe_next = _safe_next_url(data.next_url, "/business/dashboard")
    resp = JSONResponse({"success": True, "user": {"id": user["id"], "name": user["name"], "email": user["email"], "account_type": user.get("account_type", "business")}, "redirect": safe_next})
    _set_student_cookie(request, resp, token)
    return resp


@app.post("/api/student/profile")
async def api_update_my_profile(request: Request):
    user = get_authenticated_student(request)
    if not user:
        raise HTTPException(status_code=401, detail="Please sign in first.")
    try:
        payload = await request.json()
    except Exception:
        payload = {}
    updated = update_student_profile(
        user["id"],
        name=payload.get("name"),
        student_class=payload.get("student_class"),
        school_name=payload.get("school_name"),
        phone=payload.get("phone"),
        company_name=payload.get("company_name"),
        designation=payload.get("designation"),
        city=payload.get("city"),
        address=payload.get("address"),
    )
    if updated and (updated.get("account_type") or "student") != "business":
        updated["student_tier"] = _student_class_tier(updated.get("student_class"))
    return {"success": True, "student": updated}


@app.get("/business/dashboard")
async def business_dashboard_page(request: Request):
    user = get_authenticated_student(request)
    if not user:
        return RedirectResponse(url="/business/login?next=/business/dashboard", status_code=302)
    if (user.get("account_type") or "student").lower() != "business":
        return RedirectResponse(url="/student/dashboard", status_code=302)
    raw_subs = get_student_submissions(user["id"], user["email"])
    # Business evaluation reports are visible only to Admin; expose non-score submission receipts only
    my_subs = [
        {
            "id": s.get("id"),
            "tier": "business",
            "student_name": s.get("student_name") or user.get("name"),
            "school_name": s.get("school_name") or user.get("company_name") or "",
            "created_at": s.get("created_at") or "",
            "status": "Submitted for Admin Review",
        }
        for s in raw_subs
        if (s.get("tier") or "").lower() == "business"
    ]
    my_finder_reports = get_business_finder_for_student(user["id"], user["email"])
    latest_finder = my_finder_reports[0] if my_finder_reports else None
    biz_items = list_portal_items(target_type="business", target_user_id=user["id"], active_only=True)
    return _render_template(
        request,
        "business_dashboard.html",
        "business_dashboard",
        {
            "my_submissions": my_subs,
            "my_finder_reports": my_finder_reports,
            "latest_finder": latest_finder,
            "portal_items": biz_items,
        },
    )


@app.post("/api/business/finder")
async def api_business_finder_submit(request: Request):
    """Saves a Business User's 'Apna Business Khojein / Find Your Business' evaluation & instant recommendation."""
    user = get_authenticated_student(request)
    if not user:
        raise HTTPException(status_code=401, detail="Please sign in to your Business account first.")
    if (user.get("account_type") or "student").lower() != "business":
        raise HTTPException(status_code=403, detail="This evaluation is strictly for Business Portal accounts.")
    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON payload.")
    if not isinstance(payload, dict) or not payload.get("answers"):
        raise HTTPException(status_code=400, detail="Assessment answers are required.")
    saved = save_business_finder_submission(user, payload)
    if not saved:
        raise HTTPException(status_code=500, detail="Failed to save Business Finder evaluation.")
    return {"success": True, "entry": saved}


@app.get("/business/logout")
async def business_logout(request: Request):
    resp = RedirectResponse(url="/", status_code=302)
    revoke_student_session(request, resp)
    return resp


@app.get("/student/dashboard")
async def student_dashboard_page(request: Request):
    student = get_authenticated_student(request)
    if not student:
        return RedirectResponse(url="/student/login?next=/student/dashboard", status_code=302)
    if (student.get("account_type") or "student") == "business":
        return RedirectResponse(url="/business/dashboard", status_code=302)
    stu_tier = _student_class_tier(student.get("student_class"))
    my_subs = [
        s for s in get_student_submissions(student["id"], student["email"])
        if (s.get("tier") or "").lower() != "business"
    ]
    habit_summary = get_student_habits(student["id"])
    latest_sub = next((s for s in my_subs if s.get("tier") != "swot5"), None)
    recommended_careers = recommend_careers_for_submission(latest_sub, min_count=5, tier=stu_tier)
    student_items = list_portal_items(target_type="student", target_user_id=student["id"], active_only=True)
    return _render_template(
        request,
        "student_dashboard.html",
        "student_dashboard",
        {
            "my_submissions": my_subs,
            "habit_summary": habit_summary,
            "recommended_careers": recommended_careers,
            "portal_items": student_items,
            "student_tier": stu_tier,
        },
    )

# ==============================================================================
# Admin Panel Routes
# ==============================================================================

@app.get("/admin/login")
async def admin_login_page(request: Request):
    """
    Executive Login Interface.
    Never silently auto-bypasses without user clarity; blocks signed-in Student/Business users from entering Admin Login.
    """
    already_auth = is_admin_authenticated(request)
    if not already_auth:
        portal_user = get_authenticated_student(request)
        if portal_user:
            acct = (portal_user.get("account_type") or "student").lower()
            return RedirectResponse(url="/business/dashboard" if acct == "business" else "/student/dashboard", status_code=302)
    client_ip = request.headers.get("x-forwarded-for", request.client.host if request.client else "127.0.0.1").split(",")[0].strip()
    locked = is_ip_locked(client_ip)
    return templates.TemplateResponse(
        request=request,
        name="admin_login.html",
        context={
            "active_page": "admin_login",
            "error": "Security lock active: Too many failed login attempts. Please wait 15 minutes." if locked else None,
            "already_authenticated": already_auth,
            "is_admin": already_auth,
            "cms": get_all_cms_content(),
        }
    )

@app.post("/admin/login")
async def admin_login_submit(request: Request):
    """
    Authenticates administrative user with IP brute-force protection and cryptographic session signing.
    """
    if not is_admin_authenticated(request) and get_authenticated_student(request):
        raise HTTPException(status_code=403, detail="Role isolation enforced: signed-in Student or Business accounts cannot access the Admin Panel.")
    client_ip = request.headers.get("x-forwarded-for", request.client.host if request.client else "127.0.0.1").split(",")[0].strip()

    if is_ip_locked(client_ip):
        return templates.TemplateResponse(
            request=request,
            name="admin_login.html",
            context={
                "active_page": "admin_login",
                "error": "IP temporarily locked due to repeated failed attempts. Please retry after 15 minutes.",
                "already_authenticated": False,
                "is_admin": False,
                "cms": get_all_cms_content(),
            },
            status_code=429
        )

    form = await request.form()
    username = form.get("username", "").strip()
    password = form.get("password", "").strip()

    # Timing-safe authentication & session generation
    if verify_admin_credentials(username, password, client_ip):
        token = create_authenticated_session(username, client_ip)
        response = RedirectResponse(url="/admin", status_code=302)
        is_secure = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
        response.set_cookie(
            key=ADMIN_COOKIE_NAME,
            value=token,
            httponly=True,
            max_age=14400,  # 4-hour active session
            samesite="lax",
            path="/",
            secure=is_secure
        )
        return response

    return templates.TemplateResponse(
        request=request,
        name="admin_login.html",
        context={
            "active_page": "admin_login",
            "error": "Invalid Administrative ID or Executive Passkey. Access Denied.",
            "already_authenticated": False,
            "is_admin": False,
            "cms": get_all_cms_content(),
        },
        status_code=401
    )

@app.get("/admin/logout")
async def admin_logout(request: Request):
    """Destroys active admin session token from SQLite and clears auth cookie."""
    response = RedirectResponse(url="/admin/login", status_code=302)
    revoke_session(request, response)
    return response

@app.get("/admin")
async def admin_dashboard(request: Request):
    if not is_admin_authenticated(request):
        portal_user = get_authenticated_student(request)
        if portal_user:
            acct = (portal_user.get("account_type") or "student").lower()
            return RedirectResponse(url="/business/dashboard" if acct == "business" else "/student/dashboard", status_code=302)
        return RedirectResponse(url="/admin/login", status_code=302)
    
    submissions = load_submissions()
    student_submissions = [s for s in submissions if (s.get("tier") or "").lower() != "business"]
    business_submissions = [s for s in submissions if (s.get("tier") or "").lower() == "business"]
    business_finder_submissions = get_all_business_finder_submissions()
    inquiries = load_inquiries()
    cms_data = get_all_cms_content()
    
    total_submissions = len(submissions)
    high_risks = sum(1 for s in submissions if "HIGH" in str(s.get("consistency_risk", "")).upper())
    pending_evals = sum(1 for s in submissions if s.get("status") in ["New Submission", "Pending Review"])
    avg_gap = round(sum(s.get("execution_gap", 0) for s in submissions) / max(total_submissions, 1))

    return templates.TemplateResponse(
        request=request,
        name="admin.html",
        context={
            "active_page": "admin",
            "submissions": submissions,
            "student_submissions": student_submissions,
            "business_submissions": business_submissions,
            "business_finder_submissions": business_finder_submissions,
            "total_student_submissions": len(student_submissions),
            "total_business_submissions": len(business_submissions),
            "total_business_finder": len(business_finder_submissions),
            "inquiries": inquiries,
            "total_submissions": total_submissions,
            "total_inquiries": len(inquiries),
            "high_risks": high_risks,
            "pending_evals": pending_evals,
            "avg_gap": avg_gap,
            "cms": cms_data,
            "db_status": get_database_status(),
            "wa_num": _extract_wa_digits(cms_data),
        }
    )

# ==============================================================================
# Public API Endpoints
# ==============================================================================

@app.get("/api/cms/public")
async def api_cms_public():
    """
    Public endpoint delivering live CMS content for front-of-house components and client applications.
    """
    return get_all_cms_content()

@app.get("/api/photos")
async def api_photos(category: Optional[str] = None):
    """Returns all categorized photos with captions, optionally filtered by category_id."""
    photos = CACHED_PHOTOS or get_all_photos()
    if category and category != "all":
        return [p for p in photos if p.get("category_id") == category]
    return photos

@app.get("/uploads/{asset_id}")
async def serve_uploaded_asset(asset_id: str):
    """Serves admin-uploaded photos, leader logos, course covers, and event posters."""
    clean_id = asset_id.split(".")[0].strip()
    asset = get_uploaded_asset(clean_id)
    if not asset:
        raise HTTPException(status_code=404, detail="Uploaded media asset not found")
    return Response(
        content=asset["bytes"],
        media_type=asset["mime_type"],
        headers={"Cache-Control": "public, max-age=31536000, immutable"}
    )

@app.get("/api/videos")
async def api_videos(q: Optional[str] = None, category: Optional[str] = None):
    """Returns all YouTube videos from @TusharDodia with optional search and category filters."""
    vids = CACHED_VIDEOS or get_all_videos()
    if category and category != "all":
        vids = [v for v in vids if v.get("category") == category]
    if q:
        query = q.lower().strip()
        vids = [v for v in vids if query in v.get("title", "").lower()]
    return vids

class ContactInquiry(BaseModel):
    name: str
    org: Optional[str] = ""
    phone: str
    email: Optional[str] = ""
    program: Optional[str] = "general"
    message: Optional[str] = ""

@app.post("/api/contact")
async def api_submit_contact(data: ContactInquiry):
    """Saves incoming institutional and individual inquiries to persistent database and Admin desk."""
    inq_id = f"INQ-2026-{random.randint(100, 999)}"
    
    program_map = {
        "bank": "Cooperative Bank & Branch Leadership (₹35,000)",
        "teachers": "Teacher Faculty Development Workshop (₹35,000)",
        "students": "Student Personality & Career Vision (₹30,000)",
        "counselling": "1-on-1 Student & Parent Counselling (₹150/hr)",
        "trekking": "Training Through Trekking (Wilderness Immersion)",
        "keynote": "Keynote / Motivational Speech Engagement",
        "general": "General Institutional Inquiry"
    }
    
    new_inq = {
        "id": inq_id,
        "name": data.name,
        "org": data.org or "Individual / Parent",
        "phone": data.phone,
        "email": data.email or "",
        "program": data.program,
        "program_name": program_map.get(data.program, data.program),
        "message": data.message,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "status": "New Inquiry"
    }
    
    save_new_inquiry(new_inq)
    
    return {
        "success": True,
        "inquiry_id": inq_id,
        "message": "Thank you! Your inquiry has been received at Mr. Tushar Dodia's executive desk. We will respond within 24 hours."
    }

class AssessmentSubmission(BaseModel):
    tier: str = "senior"
    student_name: str
    student_class: str
    school_name: str
    parent_name: Optional[str] = ""
    parent_phone: str
    parent_email: Optional[str] = ""
    last_year_score: Optional[str] = ""
    father_name: Optional[str] = ""
    father_occupation: Optional[str] = ""
    father_qualification: Optional[str] = ""
    mother_name: Optional[str] = ""
    mother_occupation: Optional[str] = ""
    mother_qualification: Optional[str] = ""
    academic_score: Optional[int] = 85
    consistency_score: Optional[int] = 40
    idea_score: Optional[int] = 90
    completion_score: Optional[int] = 30
    user_answers: Optional[Dict[str, Any]] = None


def _allowed_tiers_for_session(student: Optional[Dict[str, Any]], is_admin: bool) -> set:
    """Enforces strict isolation: Admin -> all, Business -> business only, Student -> assigned class tier only."""
    if is_admin:
        return {"swot5", "junior", "senior", "college", "business"}
    if not student:
        return set()
    acct_type = (student.get("account_type") or "student").lower().strip()
    if acct_type == "business":
        return {"business"}
    assigned = _student_class_tier(student.get("student_class"))
    return {assigned} if assigned else set()


@app.get("/api/assessment/questions")
async def api_get_assessment_questions(request: Request, tier: Optional[str] = None):
    """Serves strictly isolated Junior (1-6), Senior (7-10), College (11-12), or Business question banks."""
    bank = load_question_bank()
    req_tier = (tier or "").lower().strip()
    student = get_authenticated_student(request)
    is_admin = is_admin_authenticated(request)
    if not student and not is_admin:
        raise HTTPException(
            status_code=401,
            detail="Sign-in required. Please sign in with Google or your Portal account to take any psychometric assessment.",
        )
    allowed = _allowed_tiers_for_session(student, is_admin)
    if not allowed:
        raise HTTPException(
            status_code=400,
            detail="Please select your Class / Grade (1-6, 7-10, or 11-12) in your Student Profile first.",
        )
    if req_tier:
        if req_tier not in bank:
            raise HTTPException(status_code=400, detail="Invalid assessment tier.")
        if req_tier not in allowed:
            raise HTTPException(
                status_code=403,
                detail="Track access restricted: You can only view and take the assessment matching your registered role/class.",
            )
        return {"success": True, "tier": req_tier, **bank[req_tier]}
    return {
        "success": True,
        **{t_key: bank.get(t_key) for t_key in ("swot5", "junior", "senior", "college", "business") if t_key in allowed and bank.get(t_key)},
    }


@app.post("/api/submit-assessment")
async def api_submit_assessment(data: AssessmentSubmission, request: Request):
    """
    Submits psychometric responses for Junior, Senior, College, Business, or 5-Question SWOT Preview.
    - 'swot5' generates an online-only 10% SWOT preview with NO PDF download even for guests/free users.
    - Student/College diagnostics suggest >= 5 tailored career paths and enforce Pro/Unlock for PDF downloads.
    """
    student = get_authenticated_student(request)
    is_admin = is_admin_authenticated(request)
    tier = (data.tier or "senior").lower().strip()
    if tier not in ("junior", "senior", "college", "swot5", "business"):
        tier = "senior"

    if not student and not is_admin:
        raise HTTPException(
            status_code=401,
            detail="Please sign in before submitting any psychometric assessment.",
        )
    allowed = _allowed_tiers_for_session(student, is_admin)
    if not allowed:
        raise HTTPException(
            status_code=400,
            detail="Please select your Class / Grade (1-6, 7-10, or 11-12) before submitting your psychometric assessment.",
        )
    if tier not in allowed:
        raise HTTPException(
            status_code=403,
            detail="Track access restricted: You can only submit the assessment matching your registered role/class.",
        )

    tier_prefix = {"senior": "SR", "junior": "JR", "college": "CL", "swot5": "SW", "business": "BZ"}.get(tier, "SR")
    report_id = f"DA-2026-{tier_prefix}-{random.randint(1000, 9999)}"
    clean_name = data.student_name.replace(" ", "_")
    is_swot5 = (tier == "swot5")
    custom_pdf_filename = "" if is_swot5 else f"{clean_name}_{report_id}.pdf"
    created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    raw_answers = dict(data.user_answers or {})
    meta_family = {
        "last_year_score": data.last_year_score or "",
        "father_name": data.father_name or data.parent_name or "",
        "father_occupation": data.father_occupation or "",
        "father_qualification": data.father_qualification or "",
        "mother_name": data.mother_name or "",
        "mother_occupation": data.mother_occupation or "",
        "mother_qualification": data.mother_qualification or "",
    }
    if any(v for v in meta_family.values()):
        raw_answers["__meta"] = meta_family

    student_info = {
        "name": data.student_name,
        "student_class": data.student_class,
        "school_name": data.school_name,
        "academic_score": data.last_year_score or f"{data.academic_score or 85}%",
        "father_name": data.father_name or data.parent_name or f"Parent of {data.student_name}",
        "father_occupation": data.father_occupation or f"Guardian / Family ({data.school_name})",
        "father_qualification": data.father_qualification or "",
        "mother_name": data.mother_name or "Family Support",
        "mother_occupation": data.mother_occupation or "Homemaker",
        "mother_qualification": data.mother_qualification or "",
        "assessment_date": created_at[:10],
        "report_id": report_id,
    }
    fallback_scores = {
        "academic": data.academic_score if data.academic_score is not None else 85,
        "consistency": data.consistency_score if data.consistency_score is not None else 40,
        "idea": data.idea_score if data.idea_score is not None else 90,
        "completion": data.completion_score if data.completion_score is not None else 30,
    }

    eval_report, eval_summary = evaluate_full_psychometric(
        tier=tier,
        student_info=student_info,
        responses=raw_answers,
        fallback_scores=fallback_scores,
    )
    scores = eval_summary["scores"]
    gap = scores["gap"]
    risk = scores["risk"]
    answered_count = eval_summary["answered_count"]
    total_questions = eval_summary["total_questions"]

    perf_dict = eval_report.performance.dict()
    beh_dict = eval_report.behaviour.dict()
    strengths_list = [f"{s.code}: {s.title} — {s.description}" for s in eval_report.strengths]
    risks_list = [f"{r.code}: {r.title} — {r.description}" for r in eval_report.risks]

    if answered_count >= 8:
        notes = (
            f"Full {answered_count}/{total_questions}-Question {tier.title()} Diagnostic evaluated. "
            f"Execution Gap: {gap}%. Pending clinical debrief review by Mr. Tushar Dodia."
        )
    else:
        notes = (
            f"Submitted via online diagnostic portal. Execution Gap: {gap}%. "
            f"Pending clinical debrief review by Mr. Tushar Dodia."
        )

    plan_tier = (student or {}).get("plan_tier", "free") if student else ("free" if is_swot5 else "pro")
    biz_admin_only = (tier == "business") and not is_admin
    is_unlocked = False if (is_swot5 or biz_admin_only) else bool(is_admin or plan_tier == "pro")
    student_uid = (student or {}).get("id", "")
    resolved_email = (data.parent_email or "").strip() or (student or {}).get("email", "")

    new_record = {
        "id": report_id,
        "tier": tier,
        "student_name": data.student_name,
        "student_class": data.student_class,
        "school_name": data.school_name,
        "parent_name": data.parent_name or data.father_name or f"Parent of {data.student_name}",
        "parent_phone": data.parent_phone,
        "parent_email": resolved_email,
        "created_at": created_at,
        "academic_score": scores["academic"],
        "consistency_score": scores["consistency"],
        "idea_score": scores["idea"],
        "completion_score": scores["completion"],
        "execution_gap": gap,
        "consistency_risk": risk,
        "status": "SWOT 10% Preview" if is_swot5 else "New Submission",
        "notes": notes,
        "pdf_filename": custom_pdf_filename,
        "performance": perf_dict,
        "behaviour": beh_dict,
        "strengths": strengths_list,
        "risks": risks_list,
        "user_answers": raw_answers,
        "student_user_id": student_uid,
        "is_unlocked": is_unlocked,
    }

    new_record["pdf_generated"] = False
    save_new_submission(new_record)

    # Pre-render 6-page PDF asynchronously only when unlocked (never for swot5 free preview)
    if is_unlocked and not is_swot5:
        _PENDING_PDF_TASKS[report_id] = asyncio.create_task(
            _background_render_submission_pdf(report_id, eval_report, custom_pdf_filename)
        )

    all_sections = eval_summary.get("section_scores", [])
    all_careers = eval_summary.get("career_fit", [])
    if not is_swot5 and len(all_careers) < 5:
        lib_recs = recommend_careers_for_submission(new_record, min_count=5, tier=tier)
        all_careers = [
            {"title": c["title"], "subtext": c["summary"][:90], "fit_level": c.get("fit_level", "GOOD FOCUS" if tier == "junior" else "GOOD FIT")}
            for c in lib_recs
        ]

    if biz_admin_only:
        return {
            "success": True,
            "report_id": report_id,
            "tier": tier,
            "student_name": data.student_name,
            "admin_only": True,
            "is_unlocked": False,
            "no_pdf": True,
            "dashboard_url": "/business/dashboard",
            "pdf_url": None,
            "answered_count": answered_count,
            "total_questions": total_questions,
            "career_fit": [],
            "section_scores": [],
            "scores": {},
            "message": (
                f"Business Executive Assessment submitted ({answered_count}/{total_questions} responses recorded). "
                "Full psychometric evaluation reports are confidential and accessible exclusively to Admin / Tushar Dodia."
            ),
        }

    return {
        "success": True,
        "report_id": report_id,
        "tier": tier,
        "student_name": data.student_name,
        "plan_tier": plan_tier,
        "is_unlocked": is_unlocked,
        "no_pdf": is_swot5,
        "is_swot_preview": is_swot5,
        "swot_reveal_pct": eval_summary.get("swot_reveal_pct", 10 if is_swot5 else 100),
        "swot_preview": eval_summary.get("swot_preview"),
        "dashboard_url": "/business/dashboard" if tier == "business" else "/student/dashboard",
        "pdf_url": (None if is_swot5 else (f"/api/reports/{report_id}/pdf" if is_unlocked else None)),
        "answered_count": answered_count,
        "total_questions": total_questions,
        "learning_style": eval_report.learning_style,
        "personality_title": eval_report.personality_title,
        "potential_rating": eval_report.potential_rating,
        "primary_talent": eval_summary.get("primary_talent"),
        "top_career": eval_summary.get("top_career"),
        "career_fit": ([] if is_swot5 else (all_careers if is_unlocked else all_careers[:5])),
        "section_scores": all_sections if is_unlocked else all_sections[:2],
        "locked_sections_count": 0 if is_unlocked else max(0, len(all_sections) - 2),
        "scores": scores,
        "message": (
            "Quick 5-Question SWOT Snapshot ready (10% analysis visible online; PDF disabled for free preview)."
            if is_swot5
            else (
                f"Full Dossier unlocked ({answered_count}/{total_questions} questions evaluated) with Top {len(all_careers)} Career Paths."
                if is_unlocked
                else f"Assessment complete ({answered_count}/{total_questions} questions)! Top {len(all_careers)} matched Career Paths are ready."
            )
        ),
    }

@app.get("/api/reports/{report_id}/pdf")
async def api_download_student_report_pdf(report_id: str, request: Request):
    """
    Authorized download of the full diagnostic dossier PDF.
    Explicitly disabled for 'swot5' 10% preview tests.
    """
    record = get_submission_by_id(report_id)
    if not record:
        raise HTTPException(status_code=404, detail="Diagnostic report ID not found.")
    if (record.get("tier") or "").lower() == "swot5":
        raise HTTPException(
            status_code=403,
            detail="The 5-Question Free SWOT Snapshot is an online-only 10% preview and has no downloadable PDF.",
        )
    if (record.get("tier") or "").lower() == "business" and not is_admin_authenticated(request):
        raise HTTPException(
            status_code=403,
            detail="Business psychometric evaluation reports are confidential and accessible exclusively to Admin.",
        )

    if not is_admin_authenticated(request):
        student = get_authenticated_student(request)
        if not student:
            raise HTTPException(status_code=401, detail="Please sign in to access your assessment report.")
        owner_match = (
            (record.get("student_user_id") and record["student_user_id"] == student["id"])
            or (record.get("parent_email") or "").strip().lower() == student["email"].strip().lower()
        )
        if not owner_match:
            raise HTTPException(status_code=403, detail="Unauthorized: You can only view your own diagnostic reports.")
        if not (record.get("is_unlocked") or student.get("plan_tier") == "pro"):
            raise HTTPException(
                status_code=403,
                detail="This 8-Page Confidential PDF is locked on the Free Plan. Upgrade to Pro or ask Mr. Tushar Dodia to unlock it.",
            )

    output_pdf, clean_name = await _ensure_report_pdf_file(record)

    return FileResponse(
        path=str(output_pdf),
        media_type="application/pdf",
        filename=f"{clean_name}_Official_Psychometric_Report_{report_id}.pdf"
    )

class EvaluationRequest(BaseModel):
    tier: str = "senior"
    student_info: Dict[str, Any]
    responses: Dict[str, Any]

@app.post("/api/evaluate")
async def api_evaluate(req: EvaluationRequest):
    """Runs psychometric scoring engine and returns structured report JSON."""
    try:
        if req.tier.lower() == "junior":
            engine = JuniorScoringEngine()
            report = engine.evaluate(req.student_info, req.responses)
        else:
            engine = SeniorScoringEngine()
            report = engine.evaluate(req.student_info, req.responses)
        return report.dict()
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Scoring error: {str(e)}")

@app.get("/api/download-sample-report")
async def api_download_sample_report(request: Request):
    """
    Public direct download is restricted.
    Psychometric reports are clinical evaluation documents accessible only in Admin Panel.
    """
    if not is_admin_authenticated(request):
        raise HTTPException(
            status_code=403,
            detail="Forbidden: Psychometric dossiers are confidential clinical documents accessible only via the Dodia Academy Executive Admin Panel."
        )
    
    output_pdf = DOSSIER_DIR / "downloads" / "Shardul_Jadhao_Psychometric_Report.pdf"
    if not output_pdf.exists():
        report = get_benchmark_shardul_report()
        await render_report_to_pdf(report, output_filename="Shardul_Jadhao_Psychometric_Report.pdf")

    return FileResponse(
        path=str(output_pdf),
        media_type="application/pdf",
        filename="Shardul_Jadhao_Psychometric_Report.pdf"
    )

@app.get("/api/stats")
async def api_stats():
    submissions = load_submissions()
    inquiries = load_inquiries()
    return {
        "photos_count": len(CACHED_PHOTOS),
        "videos_count": len(CACHED_VIDEOS),
        "institutions": 30,
        "video_impressions": 85000,
        "corporate_years": 8,
        "credentials": ["BE Computer Gold Medalist", "MBA Finance", "CFA USA", "FRM USA"],
        "total_assessments_filed": len(submissions),
        "total_inquiries_filed": len(inquiries)
    }

# ==============================================================================
# Admin Private API Endpoints
# ==============================================================================

@app.get("/api/admin/cms")
async def api_admin_get_cms(request: Request):
    """
    Returns all CMS sections for administrative management and editor hydration.
    Requires verified admin session authentication.
    """
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized: Administrative access required.")
    return get_all_cms_content()

@app.post("/api/admin/cms/section/{section_key}")
async def api_admin_update_cms_section(section_key: str, request: Request):
    """
    Updates configuration and contents for a specific CMS section.
    Persists to database engine and mirrors to dossier/cms_content.json.
    """
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized: Administrative access required.")

    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON request body.")

    data = payload.get("data") if (isinstance(payload, dict) and "data" in payload and len(payload) == 1) else payload

    if section_key == "event_popup" and isinstance(data, dict):
        data["version"] = str(int(datetime.now().timestamp()))

    success = save_cms_section(section_key, data)
    if not success:
        raise HTTPException(status_code=500, detail=f"Failed to persist CMS section '{section_key}'.")

    return {
        "success": True,
        "section_key": section_key,
        "data": get_cms_section(section_key),
        "message": f"Section '{section_key}' updated successfully."
    }

@app.post("/api/admin/cms/sections/reorder")
async def api_admin_reorder_sections(request: Request):
    """
    Updates homepage section display sequence and visibility toggles.
    Persists to database engine and mirrors to dossier/cms_content.json.
    """
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized: Administrative access required.")

    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON request body.")

    sections = payload.get("sections", payload) if isinstance(payload, dict) else payload
    if not isinstance(sections, list):
        raise HTTPException(status_code=400, detail="Payload must be a list of sections or {sections: [...]}")

    success = reorder_homepage_sections(sections)
    if not success:
        raise HTTPException(status_code=500, detail="Failed to reorder homepage sections.")

    return {
        "success": True,
        "homepage_sections": get_cms_section("homepage_sections"),
        "message": "Homepage sections order and visibility saved successfully."
    }

@app.post("/api/admin/cms/reset/{section_key}")
async def api_admin_reset_section(section_key: str, request: Request):
    """
    Restores a specific CMS section back to official baseline defaults.
    """
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized: Administrative access required.")

    if section_key not in DEFAULT_CMS_DATA:
        raise HTTPException(status_code=404, detail=f"No official baseline default found for section '{section_key}'.")

    success = reset_cms_section(section_key)
    if not success:
        raise HTTPException(status_code=500, detail=f"Failed to reset section '{section_key}'.")

    return {
        "success": True,
        "section_key": section_key,
        "data": get_cms_section(section_key),
        "message": f"Section '{section_key}' reset to official defaults."
    }

@app.get("/api/admin/submissions")
async def api_admin_submissions(request: Request):
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized")
    return load_submissions()

@app.get("/api/admin/inquiries")
async def api_admin_inquiries(request: Request):
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized")
    return load_inquiries()

def _safe_csv_cell(val: Any) -> str:
    s = str(val or "").strip()
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + s
    return s


def _build_csv_response(headers: List[str], rows: List[List[Any]], filename: str) -> Response:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)
    for row in rows:
        writer.writerow([_safe_csv_cell(c) if not isinstance(c, int) else c for c in row])
    csv_bytes = ("\ufeff" + buf.getvalue()).encode("utf-8")
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@app.get("/api/admin/reports/export")
async def api_admin_export_reports_csv(request: Request, section: Optional[str] = "all"):
    """Exports Student or Business Psychometric Reports summary as UTF-8 CSV."""
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized")
    sec = (section or "all").lower().strip()
    all_subs = load_submissions()
    if sec == "student":
        filtered = [s for s in all_subs if (s.get("tier") or "").lower() != "business"]
        fname = "dodia_student_reports.csv"
    elif sec == "business":
        filtered = [s for s in all_subs if (s.get("tier") or "").lower() == "business"]
        fname = "dodia_business_reports.csv"
    else:
        filtered = all_subs
        fname = "dodia_all_reports.csv"

    rows = []
    for s in filtered:
        strengths_txt = " | ".join(str(x) for x in (s.get("strengths") or [])[:5])
        risks_txt = " | ".join(str(x) for x in (s.get("risks") or [])[:5])
        rows.append([
            s.get("id"),
            (s.get("tier") or "").upper(),
            s.get("student_name"),
            s.get("student_class"),
            s.get("school_name"),
            s.get("parent_name"),
            s.get("parent_phone"),
            s.get("parent_email"),
            int(s.get("academic_score") or 0),
            int(s.get("consistency_score") or 0),
            s.get("consistency_risk"),
            int(s.get("idea_score") or 0),
            int(s.get("completion_score") or 0),
            int(s.get("execution_gap") or 0),
            s.get("status"),
            strengths_txt,
            risks_txt,
            s.get("notes") or "",
            s.get("created_at"),
        ])
    return _build_csv_response(
        [
            "Report ID", "Tier", "Participant Name", "Class / Role", "School / Organization",
            "Parent / Contact Name", "Phone", "Email", "Academic / Clarity %",
            "Consistency %", "Risk Tier", "Idea %", "Completion %", "Execution Gap %",
            "Status", "Top Strengths", "Top Risks", "Clinical Notes", "Submitted At",
        ],
        rows,
        fname,
    )


@app.get("/api/admin/reports/{report_id}")
async def api_admin_get_report(report_id: str, request: Request):
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized")
    
    record = get_submission_by_id(report_id)
    if not record:
        raise HTTPException(status_code=404, detail="Report not found")
    return record

@app.post("/api/admin/reports/{report_id}/status")
async def api_admin_update_status(report_id: str, request: Request):
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized")
    
    data = await request.json()
    new_status = data.get("status")
    new_notes = data.get("notes")
    
    success = update_submission(report_id, status=new_status, notes=new_notes)
    if not success:
        raise HTTPException(status_code=404, detail="Report not found")
    
    record = get_submission_by_id(report_id)
    return {"success": True, "record": record}

@app.delete("/api/admin/reports/{report_id}")
async def api_admin_delete_report(report_id: str, request: Request):
    """Deletes a single assessment record and any cached PDF."""
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized")

    record = get_submission_by_id(report_id)
    success = delete_submission(report_id)
    if not success:
        raise HTTPException(status_code=404, detail="Report ID not found")

    downloads_dir = DOSSIER_DIR / "downloads"
    if record and record.get("pdf_filename"):
        pdf_path = downloads_dir / record["pdf_filename"]
        if pdf_path.exists():
            pdf_path.unlink(missing_ok=True)
    for orphan in downloads_dir.glob(f"*{report_id}*.pdf"):
        orphan.unlink(missing_ok=True)

    return {"success": True, "message": f"Report {report_id} permanently deleted from database."}


@app.delete("/api/admin/reports")
async def api_admin_delete_all_reports(request: Request):
    """Permanently deletes ALL assessment submission records and cached dossier PDFs."""
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized")

    deleted_count = delete_all_submissions()
    downloads_dir = DOSSIER_DIR / "downloads"
    if downloads_dir.exists():
        for pdf_file in downloads_dir.glob("*.pdf"):
            if pdf_file.name == "tushar_dodia_brochure.pdf":
                continue
            pdf_file.unlink(missing_ok=True)

    return {
        "success": True,
        "deleted_count": deleted_count,
        "message": f"Cleared {deleted_count} report(s) permanently from database and PDF cache.",
    }


@app.post("/api/admin/reports/{report_id}/unlock")
async def api_admin_unlock_report(report_id: str, request: Request):
    """Unlocks or locks an individual student's 8-page PDF report under the Freemium model."""
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized")
    try:
        payload = await request.json()
    except Exception:
        payload = {}
    unlocked = bool(payload.get("unlocked", True))
    ok = set_submission_unlocked(report_id, unlocked=unlocked)
    if not ok:
        raise HTTPException(status_code=404, detail="Report ID not found")
    return {"success": True, "report_id": report_id, "is_unlocked": unlocked}


@app.get("/api/admin/business-finder")
async def api_admin_list_business_finder(request: Request):
    """Returns all Business Finder ('Apna Business Khojein') submissions for Admin review."""
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized")
    return {"success": True, "items": get_all_business_finder_submissions()}


@app.get("/api/admin/business-finder/export")
async def api_admin_export_business_finder_csv(request: Request):
    """Exports all Business Finder assessments and top matched business recommendations as CSV."""
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized")
    entries = get_all_business_finder_submissions()
    rows = []
    for bf in entries:
        summary = bf.get("result_summary") or {}
        edu_txt = " | ".join(f"{i.get('title')} ({i.get('match_pct')}%)" for i in (bf.get("top_education_ideas") or [])[:5])
        oth_txt = " | ".join(f"{i.get('title')} ({i.get('match_pct')}%)" for i in (bf.get("top_other_ideas") or [])[:6])
        rows.append([
            bf.get("id"),
            bf.get("participant_name"),
            bf.get("company_name"),
            bf.get("designation"),
            bf.get("phone"),
            bf.get("email"),
            bf.get("city"),
            bf.get("address"),
            int(bf.get("readiness_score") or 0),
            int(bf.get("attitude_score") or 0),
            bf.get("education_level"),
            bf.get("current_status"),
            bf.get("region"),
            " | ".join(summary.get("strengths") or []),
            " | ".join(summary.get("improvements") or []),
            edu_txt,
            oth_txt,
            bf.get("created_at"),
        ])
    return _build_csv_response(
        [
            "Finder ID", "Participant Name", "Company / Organization", "Designation",
            "Phone", "Email", "City", "Address", "Readiness Score (/100)", "Attitude Score (/100)",
            "Education Level", "Current Status", "Region", "Strengths", "Focus Areas",
            "Top Education-Matched Ideas", "Top Skill/Interest-Matched Ideas", "Evaluated At",
        ],
        rows,
        "dodia_business_finder_reports.csv",
    )


@app.get("/api/admin/business-finder/export-pack")
async def api_admin_export_business_finder_pack(request: Request):
    """Downloads a printable standalone HTML compilation of all Business Finder recommendation reports."""
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized")
    entries = get_all_business_finder_submissions()
    cards = []
    for bf in entries:
        summary = bf.get("result_summary") or {}
        edu_items = "".join(
            f"<li><strong>{html_lib.escape(str(it.get('title') or ''))}</strong> ({int(it.get('match_pct') or 0)}%) — {html_lib.escape(str(it.get('capital_label') or ''))} · {html_lib.escape(str(it.get('day_1_30') or ''))}</li>"
            for it in (bf.get("top_education_ideas") or [])
        )
        oth_items = "".join(
            f"<li><strong>{html_lib.escape(str(it.get('title') or ''))}</strong> ({int(it.get('match_pct') or 0)}%) — {html_lib.escape(str(it.get('capital_label') or ''))} · {html_lib.escape(str(it.get('day_1_30') or ''))}</li>"
            for it in (bf.get("top_other_ideas") or [])
        )
        cards.append(
            f"<section class='report-card'>"
            f"<div class='head'><div><span class='badge'>{html_lib.escape(str(bf.get('id') or ''))}</span> "
            f"<h2>{html_lib.escape(str(bf.get('participant_name') or 'Participant'))}</h2>"
            f"<div class='meta'>{html_lib.escape(str(bf.get('company_name') or 'Independent'))} · {html_lib.escape(str(bf.get('phone') or '-'))} · {html_lib.escape(str(bf.get('city') or '-'))} · {html_lib.escape(str(bf.get('created_at') or ''))}</div></div>"
            f"<div class='scores'>Readiness: <b>{int(bf.get('readiness_score') or 0)}/100</b><br>Attitude: <b>{int(bf.get('attitude_score') or 0)}/100</b></div></div>"
            f"<p class='headline'>{html_lib.escape(str(summary.get('readiness_headline') or ''))}</p>"
            f"<h3>1. Education-Matched Business Ideas</h3><ul>{edu_items or '<li>None selected</li>'}</ul>"
            f"<h3>2. Skills &amp; Interest-Matched Business Ideas</h3><ul>{oth_items or '<li>None</li>'}</ul>"
            f"</section>"
        )
    doc = (
        "<!DOCTYPE html><html lang='en'><head><meta charset='UTF-8'>"
        "<title>Dodia Academy — Business Finder All Reports</title>"
        "<style>body{font-family:Segoe UI,Arial,sans-serif;background:#f8fafc;color:#0f172a;margin:24px auto;max-width:960px;padding:0 16px;}"
        "h1{color:#0f172a;margin-bottom:4px;} .sub{color:#475569;margin-bottom:20px;}"
        ".report-card{background:#fff;border:1.5px solid #e2e8f0;border-radius:12px;padding:18px 20px;margin-bottom:18px;page-break-inside:avoid;}"
        ".head{display:flex;justify-content:space-between;gap:12px;border-bottom:1px solid #f1f5f9;padding-bottom:10px;margin-bottom:10px;}"
        ".badge{background:#fef3c7;color:#92400e;font-family:monospace;font-weight:700;padding:2px 8px;border-radius:6px;font-size:12px;}"
        "h2{margin:4px 0 2px;font-size:18px;color:#1e3a8a;} .meta{font-size:13px;color:#475569;}"
        ".scores{text-align:right;font-size:13px;background:#eff6ff;padding:8px 12px;border-radius:8px;white-space:nowrap;}"
        "h3{font-size:14px;color:#065f46;margin:10px 0 6px;} ul{margin:0 0 8px 18px;padding:0;} li{font-size:13px;margin-bottom:4px;line-height:1.45;}"
        "@media print{body{background:#fff;margin:0;} .noprint{display:none;}}</style></head>"
        f"<body><div class='noprint' style='margin-bottom:14px;'><button onclick='window.print()' style='padding:8px 16px;background:#1e3a8a;color:#fff;border:none;border-radius:8px;font-weight:700;cursor:pointer;'>Print / Save All as PDF</button></div>"
        f"<h1>Dodia Academy — Business Finder All Reports ({len(entries)})</h1>"
        f"<p class='sub'>Generated on {datetime.now().strftime('%Y-%m-%d %H:%M')} · Executive Admin Compilation</p>"
        f"{''.join(cards) if cards else '<p>No Business Finder submissions found.</p>'}</body></html>"
    )
    return Response(
        content=doc.encode("utf-8"),
        media_type="text/html; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=dodia_business_finder_all_reports.html"},
    )


@app.get("/api/admin/business-finder/{entry_id}")
async def api_admin_get_business_finder(entry_id: str, request: Request):
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized")
    entry = get_business_finder_by_id(entry_id)
    if not entry:
        raise HTTPException(status_code=404, detail="Business Finder submission not found")
    return {"success": True, "entry": entry}


@app.delete("/api/admin/business-finder/{entry_id}")
async def api_admin_delete_business_finder(entry_id: str, request: Request):
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized")
    ok = delete_business_finder_submission(entry_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Business Finder submission not found")
    return {"success": True, "deleted_id": entry_id}


@app.get("/api/admin/students")
async def api_admin_list_students(request: Request, account_type: Optional[str] = None):
    """Returns registered student and/or business portal accounts separated by type."""
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized")
    all_accounts = get_all_students(account_type=account_type)
    students_only = [u for u in all_accounts if (u.get("account_type") or "student") != "business"]
    business_only = [u for u in all_accounts if (u.get("account_type") or "student") == "business"]
    return {
        "success": True,
        "students": all_accounts,
        "students_only": students_only,
        "business_only": business_only,
    }


@app.get("/api/admin/inquiries/export")
async def api_admin_export_inquiries_csv(request: Request):
    """Exports all Institutional & Client Inquiries as UTF-8 CSV."""
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized")
    inquiries = load_inquiries()
    rows = [
        [
            inq.get("id"), inq.get("name"), inq.get("org"), inq.get("phone"),
            inq.get("email"), inq.get("program_name"), inq.get("message"),
            inq.get("status"), inq.get("created_at"),
        ]
        for inq in inquiries
    ]
    return _build_csv_response(
        ["Inquiry ID", "Client Name", "Organization", "Phone", "Email", "Program", "Message", "Status", "Created At"],
        rows,
        "dodia_client_inquiries.csv",
    )


@app.get("/api/admin/students/export")
async def api_admin_export_students_csv(request: Request, account_type: Optional[str] = "all"):
    """Exports separate or combined Student / Business Person contacts (Name, Email, Phone, Profession, Business Name) as CSV."""
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized")
    acct_filter = None if (not account_type or account_type == "all") else account_type.lower().strip()
    rows = get_all_students(account_type=acct_filter)
    csv_rows = []
    for u in rows:
        acct = (u.get("account_type") or "student").lower()
        csv_rows.append([
            u.get("id"),
            "Business" if acct == "business" else "Student",
            u.get("name"),
            u.get("email"),
            u.get("phone"),
            u.get("designation"),
            u.get("company_name"),
            u.get("city"),
            u.get("address"),
            u.get("student_class"),
            u.get("school_name"),
            (u.get("plan_tier") or "free").upper(),
            u.get("auth_provider") or ("Google" if u.get("google_sub") else "Email"),
            int(u.get("assessments_count") or 0),
            u.get("created_at"),
            u.get("last_login_at"),
        ])
    fname = f"dodia_{acct_filter or 'all'}_contacts.csv"
    return _build_csv_response(
        [
            "Account ID", "Account Type", "Full Name", "Email", "Phone",
            "Profession / Designation", "Business / Organization Name",
            "City", "Address", "Class / Grade", "School / College", "Plan Tier",
            "Login Method", "Tests Taken", "Registered At", "Last Login",
        ],
        csv_rows,
        fname,
    )


@app.post("/api/admin/students/{student_id}/profile")
async def api_admin_update_student_profile(student_id: str, request: Request):
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized")
    try:
        payload = await request.json()
    except Exception:
        payload = {}
    updated = update_student_profile(
        student_id,
        name=payload.get("name"),
        student_class=payload.get("student_class"),
        school_name=payload.get("school_name"),
        phone=payload.get("phone"),
        company_name=payload.get("company_name"),
        designation=payload.get("designation"),
        city=payload.get("city"),
        address=payload.get("address"),
        bio_notes=payload.get("bio_notes"),
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Account not found")
    return {"success": True, "student": updated}


# ==============================================================================
# Admin Portal Offers, Custom Tests & Upskill Assignments + Test Bank Editor
# ==============================================================================

@app.get("/api/admin/portal-items")
async def api_admin_list_portal_items(request: Request, target_type: Optional[str] = None):
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized")
    return {"success": True, "items": list_portal_items(target_type=target_type, active_only=False)}


@app.post("/api/admin/portal-items")
async def api_admin_create_portal_item(request: Request):
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized")
    try:
        payload = await request.json()
    except Exception:
        payload = {}
    title = str(payload.get("title") or "").strip()
    if not title:
        raise HTTPException(status_code=400, detail="Title is required.")
    created = create_portal_item(
        title=title,
        target_type=str(payload.get("target_type") or "student"),
        target_user_id=str(payload.get("target_user_id") or ""),
        item_kind=str(payload.get("item_kind") or "offer"),
        subtitle=str(payload.get("subtitle") or ""),
        description=str(payload.get("description") or ""),
        badge_text=str(payload.get("badge_text") or ""),
        cta_label=str(payload.get("cta_label") or ""),
        cta_url=str(payload.get("cta_url") or ""),
        original_price=str(payload.get("original_price") or ""),
        discounted_price=str(payload.get("discounted_price") or ""),
        is_active=bool(payload.get("is_active", True)),
    )
    return {"success": True, "item": created, "message": "Portal offer / test / upskill assignment published!"}


@app.delete("/api/admin/portal-items/{item_id}")
async def api_admin_delete_portal_item(item_id: str, request: Request):
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized")
    ok = delete_portal_item(item_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Portal item not found")
    return {"success": True, "deleted_id": item_id}


@app.get("/api/admin/assessment-bank")
async def api_admin_get_assessment_bank(request: Request):
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized")
    bank = load_question_bank()
    return {"success": True, "bank": bank}


@app.post("/api/admin/assessment-bank/{tier}")
async def api_admin_save_assessment_tier(tier: str, request: Request):
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized")
    t_key = tier.lower().strip()
    if t_key not in ("junior", "senior", "college", "swot5", "business"):
        raise HTTPException(status_code=400, detail="Invalid assessment tier")
    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON payload")

    existing_override = get_cms_section("psychometric_questions")
    if not isinstance(existing_override, dict):
        existing_override = {}
    questions = payload.get("questions") or []
    sections = payload.get("sections") or []
    title = str(payload.get("title") or t_key.title()).strip()

    existing_override[t_key] = {
        "title": title,
        "total_questions": len(questions),
        "sections": sections,
        "questions": questions,
    }
    if not save_cms_section("psychometric_questions", existing_override):
        raise HTTPException(status_code=500, detail="Failed saving test bank.")
    bank = reload_question_bank()
    return {"success": True, "tier": t_key, "data": bank.get(t_key), "message": f"Updated {t_key.upper()} assessment questions!"}


# ==============================================================================
# Google Forms Webhook Sync + Admin OAuth Config + DB Persistence Backup
# ==============================================================================

@app.post("/api/webhooks/google-form")
async def api_webhook_google_form(request: Request):
    """
    Receives real-time submissions from Google Forms via Google Apps Script onFormSubmit trigger,
    evaluates the psychometric answers, stores the submission in DB, and links/creates a student account.
    """
    cms_contact = get_cms_section("contact") or {}
    expected_key = str(cms_contact.get("google_form_webhook_key") or "dodia-gform-sync-2026").strip()
    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON payload")

    provided_key = (request.headers.get("x-webhook-key") or payload.get("webhook_key") or "").strip()
    if not expected_key or not secrets.compare_digest(provided_key, expected_key):
        if not is_admin_authenticated(request):
            raise HTTPException(status_code=401, detail="Invalid Google Form webhook key")

    tier = str(payload.get("tier") or "senior").lower().strip()
    if tier not in ("junior", "senior", "college", "business"):
        tier = "senior"

    student_name = str(payload.get("student_name") or payload.get("name") or ("Executive Candidate" if tier == "business" else "Google Form Student")).strip()
    student_class = str(payload.get("student_class") or ("Business / Executive" if tier == "business" else ("Class IV" if tier == "junior" else "Class IX"))).strip()
    school_name = str(payload.get("school_name") or payload.get("company_name") or "Google Form Entry").strip()
    parent_name = str(payload.get("parent_name") or (payload.get("city") or "Self" if tier == "business" else f"Parent of {student_name}")).strip()
    parent_phone = str(payload.get("parent_phone") or payload.get("phone") or "Not Provided").strip()
    parent_email = str(payload.get("email") or payload.get("parent_email") or "").strip().lower()
    raw_answers = payload.get("answers") if isinstance(payload.get("answers"), dict) else {}

    student_uid = ""
    if parent_email and "@" in parent_email:
        existing_stu = get_student_by_email(parent_email)
        if not existing_stu:
            existing_stu = create_email_student(
                email=parent_email,
                name=student_name,
                password_hash=hash_password(secrets.token_urlsafe(12)),
                student_class=student_class,
                school_name=school_name,
                phone=parent_phone,
                account_type="business" if tier == "business" else "student",
            )
        if existing_stu:
            student_uid = existing_stu["id"]

    tier_prefix = {"senior": "SR", "junior": "JR", "college": "CL", "business": "BZ"}.get(tier, "SR")
    report_id = f"DA-2026-GF-{tier_prefix}-{random.randint(1000, 9999)}"
    created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    student_info = {
        "name": student_name,
        "student_class": student_class,
        "school_name": school_name,
        "academic_score": str(payload.get("academic_score") or "82%"),
        "father_name": parent_name,
        "assessment_date": created_at[:10],
        "report_id": report_id,
    }

    eval_report, eval_summary = evaluate_full_psychometric(tier, student_info, raw_answers)
    scores = eval_summary["scores"]
    new_record = {
        "id": report_id,
        "tier": tier,
        "student_name": student_name,
        "student_class": student_class,
        "school_name": school_name,
        "parent_name": parent_name,
        "parent_phone": parent_phone,
        "parent_email": parent_email,
        "created_at": created_at,
        "academic_score": scores["academic"],
        "consistency_score": scores["consistency"],
        "idea_score": scores["idea"],
        "completion_score": scores["completion"],
        "execution_gap": scores["gap"],
        "consistency_risk": scores["risk"],
        "status": "Google Form Synced",
        "notes": f"Synced from Google Form ({eval_summary['answered_count']} Qs evaluated).",
        "pdf_filename": f"{student_name.replace(' ', '_')}_{report_id}.pdf",
        "performance": eval_report.performance.dict(),
        "behaviour": eval_report.behaviour.dict(),
        "strengths": [f"{s.code}: {s.title} — {s.description}" for s in eval_report.strengths],
        "risks": [f"{r.code}: {r.title} — {r.description}" for r in eval_report.risks],
        "user_answers": raw_answers,
        "student_user_id": student_uid,
        "is_unlocked": False,
    }
    save_new_submission(new_record)
    return {
        "success": True,
        "report_id": report_id,
        "student_user_id": student_uid,
        "scores": scores,
        "message": "Google Form submission synced and evaluated into portal!",
    }


@app.get("/api/admin/oauth-config")
async def api_admin_get_oauth_status(request: Request):
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized")
    cid, csec = _google_oauth_config()
    return {
        "success": True,
        "configured": bool(cid and csec),
        "client_id_preview": (cid[:14] + "..." if len(cid) > 14 else cid),
        "callback_url": _google_redirect_uri(request),
    }


@app.post("/api/admin/oauth-config")
async def api_admin_save_oauth_config(request: Request):
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized")
    try:
        payload = await request.json()
    except Exception:
        payload = {}
    cid = str(payload.get("client_id") or "").strip()
    csec = str(payload.get("client_secret") or "").strip()
    if not cid or not csec:
        raise HTTPException(status_code=400, detail="Both Google Client ID and Client Secret are required.")
    set_admin_setting("google_client_id", cid)
    set_admin_setting("google_client_secret", csec)
    return {"success": True, "configured": True, "message": "Google OAuth credentials saved! Google Sign-In is now active."}


@app.get("/api/admin/system/backup")
async def api_admin_export_backup(request: Request):
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized")
    data = export_full_backup()
    return JSONResponse(
        content=data,
        headers={"Content-Disposition": "attachment; filename=dodia_academy_backup.json"},
    )


@app.post("/api/admin/system/restore")
async def api_admin_restore_backup(request: Request):
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized")
    try:
        snapshot = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid backup JSON")
    counts = import_full_backup(snapshot)
    return {"success": True, "restored": counts, "message": "Backup restored into active database!"}


@app.post("/api/admin/students/{student_id}/plan")
async def api_admin_update_student_plan(student_id: str, request: Request):
    """Upgrades or downgrades a student's Freemium tier ('free' <-> 'pro')."""
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized")
    try:
        payload = await request.json()
    except Exception:
        payload = {}
    plan_tier = payload.get("plan_tier", "pro")
    ok = update_student_plan(student_id, plan_tier)
    if not ok:
        raise HTTPException(status_code=404, detail="Student not found")
    updated = get_student_by_id(student_id)
    return {"success": True, "student": updated}


@app.get("/api/admin/master-key")
async def api_admin_get_master_key_status(request: Request):
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized")
    return {"success": True, **is_master_key_configured()}


@app.post("/api/admin/master-key")
async def api_admin_set_master_key(request: Request):
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized")
    try:
        payload = await request.json()
    except Exception:
        payload = {}
    new_key = str(payload.get("master_key") or "").strip()
    if len(new_key) < 8:
        raise HTTPException(status_code=400, detail="Master Key must be at least 8 characters long.")
    if not set_admin_setting("master_key_hash", hash_password(new_key)):
        raise HTTPException(status_code=500, detail="Could not save Master Key.")
    return {"success": True, **is_master_key_configured(), "message": "Master Key saved and active for all accounts."}


@app.delete("/api/admin/master-key")
async def api_admin_clear_master_key(request: Request):
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized")
    delete_admin_setting("master_key_hash")
    return {"success": True, **is_master_key_configured(), "message": "Admin-saved Master Key cleared."}

@app.post("/api/admin/inquiries/{inquiry_id}/status")
async def api_admin_update_inquiry_status(inquiry_id: str, request: Request):
    """Updates status for an institutional or individual inquiry in database."""
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized")
    
    data = await request.json()
    new_status = data.get("status")
    
    success = update_inquiry(inquiry_id, status=new_status)
    if not success:
        raise HTTPException(status_code=404, detail="Inquiry not found")
    
    record = get_inquiry_by_id(inquiry_id)
    return {"success": True, "record": record}

@app.delete("/api/admin/inquiries/{inquiry_id}")
async def api_admin_delete_inquiry(inquiry_id: str, request: Request):
    """Deletes an inquiry record from persistent database."""
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized")
    
    success = delete_inquiry(inquiry_id)
    if not success:
        raise HTTPException(status_code=404, detail="Inquiry ID not found")
    
    return {"success": True, "message": f"Inquiry {inquiry_id} permanently deleted from database."}

@app.get("/api/admin/reports/{report_id}/pdf")
async def api_admin_download_pdf(report_id: str, request: Request):
    """
    Admin-only PDF download of official 8-page diagnostic dossier.
    Dynamically generates personalized PDF with candidate's actual name,
    school, class, scores, and letter if not already generated.
    """
    if not is_admin_authenticated(request):
        raise HTTPException(
            status_code=403,
            detail="Forbidden: Clinical psychometric reports can only be downloaded from the Dodia Academy Executive Admin Panel."
        )
    
    record = get_submission_by_id(report_id)
    if not record:
        raise HTTPException(status_code=404, detail="Report ID not found")
    
    output_pdf, clean_name = await _ensure_report_pdf_file(record)
    
    return FileResponse(
        path=str(output_pdf),
        media_type="application/pdf",
        filename=f"{clean_name}_Official_Psychometric_Report_{report_id}.pdf"
    )

# ==============================================================================
# Admin Video Vault Management Endpoints (Add, Edit, Delete YouTube Videos)
# ==============================================================================

class VideoCreatePayload(BaseModel):
    url: str
    title: str
    category: Optional[str] = "2mins"
    duration: Optional[Any] = 120
    thumbnail_url: Optional[str] = ""
    order_index: Optional[int] = 0

class VideoUpdatePayload(BaseModel):
    title: Optional[str] = None
    url: Optional[str] = None
    category: Optional[str] = None
    duration: Optional[Any] = None
    thumbnail_url: Optional[str] = None
    is_active: Optional[bool] = None
    order_index: Optional[int] = None

@app.get("/api/admin/videos")
async def api_admin_get_videos(request: Request, q: Optional[str] = None, category: Optional[str] = None):
    """Admin endpoint to list all videos with full metadata for management."""
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized")
    
    vids = get_all_videos(active_only=False)
    if category and category != "all":
        vids = [v for v in vids if v.get("category") == category]
    if q:
        query = q.lower().strip()
        vids = [v for v in vids if query in v.get("title", "").lower() or query in v.get("id", "").lower()]
    return JSONResponse(content={"success": True, "count": len(vids), "videos": vids})

@app.post("/api/admin/videos")
async def api_admin_create_video(payload: VideoCreatePayload, request: Request):
    """Admin endpoint to add a new YouTube video link/episode to the vault."""
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized")
    
    global CACHED_VIDEOS
    raw_url = payload.url.strip()
    vid_id = extract_youtube_id(raw_url)
    if not vid_id:
        raise HTTPException(
            status_code=400,
            detail="Invalid YouTube link or Video ID. Provide a valid YouTube watch URL (e.g., https://youtube.com/watch?v=...), short link (youtu.be/...), or 11-char ID."
        )
    
    saved = save_new_video({
        "id": vid_id,
        "url": f"https://www.youtube.com/watch?v={vid_id}",
        "title": payload.title.strip() or "Untitled Episode",
        "category": payload.category or "2mins",
        "duration": payload.duration,
        "thumbnail_url": payload.thumbnail_url,
        "order_index": payload.order_index or 0,
        "is_active": True
    })
    
    CACHED_VIDEOS = get_all_videos()
    logger.info("Admin successfully added video: ID=%s, Title=%s", vid_id, saved.get("title"))
    return JSONResponse(content={"success": True, "video": saved, "message": "Video successfully added to vault!"})

@app.put("/api/admin/videos/{video_id}")
async def api_admin_update_video(video_id: str, payload: VideoUpdatePayload, request: Request):
    """Admin endpoint to edit an existing video's title, link, category, or duration."""
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized")
    
    global CACHED_VIDEOS
    existing = get_video_by_id(video_id)
    if not existing:
        raise HTTPException(status_code=404, detail=f"Video '{video_id}' not found in vault")
    
    update_data = {k: v for k, v in payload.dict().items() if v is not None}
    updated = update_video(video_id, update_data)
    CACHED_VIDEOS = get_all_videos()
    logger.info("Admin successfully updated video: ID=%s", video_id)
    return JSONResponse(content={"success": True, "video": updated, "message": "Video updated successfully!"})

@app.delete("/api/admin/videos/{video_id}")
async def api_admin_delete_video(video_id: str, request: Request):
    """Admin endpoint to permanently delete a video from the vault."""
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized")
    
    global CACHED_VIDEOS
    success = delete_video(video_id)
    if not success:
        raise HTTPException(status_code=404, detail=f"Video '{video_id}' could not be deleted or does not exist")
    
    CACHED_VIDEOS = get_all_videos()
    logger.info("Admin successfully deleted video: ID=%s", video_id)
    return JSONResponse(content={"success": True, "deleted_id": video_id, "message": f"Video '{video_id}' removed from vault."})

# ==============================================================================
# Admin Image Upload & Photo Archive Management Endpoints (Add, Edit, Delete)
# ==============================================================================

ALLOWED_IMAGE_MIMES = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/gif": ".gif",
    "image/svg+xml": ".svg"
}

@app.post("/api/admin/upload-image")
async def api_admin_upload_image(request: Request, file: UploadFile = File(...)):
    """
    Uploads an image (photo, company/institution logo, course cover, or event poster),
    stores it persistently in PostgreSQL/SQLite, and returns its public /uploads/ URL.
    """
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized")

    content_type = (file.content_type or "").lower().split(";")[0].strip()
    filename = file.filename or "upload.jpg"
    ext = Path(filename).suffix.lower()
    if content_type not in ALLOWED_IMAGE_MIMES and ext not in {".jpg", ".jpeg", ".png", ".webp", ".gif", ".svg"}:
        raise HTTPException(status_code=400, detail="Unsupported image format. Upload JPG, PNG, WebP, GIF, or SVG.")

    mime_type = content_type if content_type in ALLOWED_IMAGE_MIMES else {
        ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
        ".webp": "image/webp", ".gif": "image/gif", ".svg": "image/svg+xml"
    }.get(ext, "image/jpeg")

    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(raw_bytes) > 8 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Image exceeds 8 MB maximum size limit.")

    asset = save_uploaded_asset(filename, mime_type, raw_bytes)
    logger.info("Admin uploaded image asset: id=%s, filename=%s, size=%d", asset["id"], filename, len(raw_bytes))
    return JSONResponse(content={"success": True, "asset": asset, "url": asset["url"]})

class PhotoCreatePayload(BaseModel):
    title: str
    category_id: Optional[str] = "06_School_And_Student_Workshops"
    image_url: str
    full_caption: Optional[str] = ""
    order_index: Optional[int] = 0

class PhotoUpdatePayload(BaseModel):
    title: Optional[str] = None
    category_id: Optional[str] = None
    image_url: Optional[str] = None
    full_caption: Optional[str] = None
    is_active: Optional[bool] = None
    order_index: Optional[int] = None

@app.get("/api/admin/photos")
async def api_admin_get_photos(request: Request, q: Optional[str] = None, category: Optional[str] = None):
    """Admin endpoint returning all photos with metadata and categories."""
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized")

    photos = get_all_photos(active_only=False)
    if category and category != "all":
        photos = [p for p in photos if p.get("category_id") == category]
    if q:
        query = q.lower().strip()
        photos = [
            p for p in photos
            if query in (p.get("title") or "").lower()
            or query in (p.get("full_caption") or "").lower()
            or query in (p.get("category_name") or "").lower()
        ]
    return JSONResponse(content={
        "success": True,
        "count": len(photos),
        "categories": PHOTO_CATEGORY_MAP,
        "photos": photos
    })

@app.post("/api/admin/photos")
async def api_admin_create_photo(payload: PhotoCreatePayload, request: Request):
    """Admin endpoint to add a new documentary photo to the archive."""
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized")

    global CACHED_PHOTOS
    img_url = payload.image_url.strip()
    if not img_url:
        raise HTTPException(status_code=400, detail="Please upload a photo or provide a valid image URL.")

    saved = save_new_photo({
        "title": payload.title.strip() or "Field Documentary Photo",
        "category_id": payload.category_id or "06_School_And_Student_Workshops",
        "image_url": img_url,
        "full_caption": (payload.full_caption or "").strip(),
        "order_index": payload.order_index if payload.order_index is not None else 0,
        "is_active": True
    })
    CACHED_PHOTOS = get_all_photos()
    logger.info("Admin added photo: id=%s, title=%s", saved.get("id"), saved.get("title"))
    return JSONResponse(content={"success": True, "photo": saved, "message": "Photo added to gallery archive!"})

@app.put("/api/admin/photos/{photo_id}")
async def api_admin_update_photo(photo_id: str, payload: PhotoUpdatePayload, request: Request):
    """Admin endpoint to replace photo image, change title, category, or caption."""
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized")

    global CACHED_PHOTOS
    existing = get_photo_by_id(photo_id)
    if not existing:
        raise HTTPException(status_code=404, detail=f"Photo '{photo_id}' not found")

    update_data = {k: v for k, v in payload.dict().items() if v is not None}
    updated = update_photo(photo_id, update_data)
    CACHED_PHOTOS = get_all_photos()
    logger.info("Admin updated photo: id=%s", photo_id)
    return JSONResponse(content={"success": True, "photo": updated, "message": "Photo updated successfully!"})

@app.delete("/api/admin/photos/{photo_id}")
async def api_admin_delete_photo(photo_id: str, request: Request):
    """Admin endpoint to permanently delete a photo from the gallery archive."""
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized")

    global CACHED_PHOTOS
    success = delete_photo(photo_id)
    if not success:
        raise HTTPException(status_code=404, detail=f"Photo '{photo_id}' not found")

    CACHED_PHOTOS = get_all_photos()
    logger.info("Admin deleted photo: id=%s", photo_id)
    return JSONResponse(content={"success": True, "deleted_id": photo_id, "message": "Photo removed from archive."})


# ==============================================================================
# Career Pathfinder API, Cohort Access Codes & Daily Habit Tracker
# ==============================================================================

@app.get("/api/careers")
async def api_careers_library(cluster: str = "", stream: str = "", q: str = ""):
    items = filter_careers(cluster_query=cluster, stream_query=stream, search_q=q)
    return {"success": True, "count": len(items), "careers": items}


@app.post("/api/student/redeem-code")
async def api_student_redeem_code(request: Request):
    student = get_authenticated_student(request)
    if not student:
        raise HTTPException(status_code=401, detail="Please sign in first.")
    try:
        payload = await request.json()
    except Exception:
        payload = {}
    code = str(payload.get("code") or "")
    result = redeem_cohort_code(code, student["id"])
    if not result.get("ok"):
        raise HTTPException(status_code=400, detail=result.get("error", "Invalid access code"))
    return {"success": True, **result}


@app.get("/api/student/habits")
async def api_student_get_habits(request: Request):
    student = get_authenticated_student(request)
    if not student:
        raise HTTPException(status_code=401, detail="Please sign in first.")
    return {"success": True, "habits": get_student_habits(student["id"])}


@app.post("/api/student/habits")
async def api_student_log_habit(request: Request):
    student = get_authenticated_student(request)
    if not student:
        raise HTTPException(status_code=401, detail="Please sign in first.")
    try:
        payload = await request.json()
    except Exception:
        payload = {}
    summary = log_student_habit(
        student_id=student["id"],
        study_block_done=bool(payload.get("study_block_done", True)),
        finish_ritual_done=bool(payload.get("finish_ritual_done", True)),
        reflection_note=str(payload.get("reflection_note") or ""),
    )
    return {"success": True, "habits": summary}


@app.get("/api/admin/cohort-codes")
async def api_admin_list_cohort_codes(request: Request):
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized")
    return {"success": True, "codes": list_cohort_codes()}


@app.post("/api/admin/cohort-codes")
async def api_admin_create_cohort_code(request: Request):
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized")
    try:
        payload = await request.json()
    except Exception:
        payload = {}
    try:
        created = create_cohort_code(
            code=str(payload.get("code") or ""),
            institution_name=str(payload.get("institution_name") or ""),
            max_uses=int(payload.get("max_uses") or 100),
        )
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    return {"success": True, "cohort": created}


@app.delete("/api/admin/cohort-codes/{code}")
async def api_admin_delete_cohort_code(code: str, request: Request):
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized")
    ok = delete_cohort_code(code)
    if not ok:
        raise HTTPException(status_code=404, detail="Cohort code not found")
    return {"success": True, "deleted_code": code.upper()}

# 404 Fallback Handler
@app.exception_handler(404)
async def custom_404_handler(request: Request, exc: HTTPException):
    if request.url.path.startswith("/api/"):
        return JSONResponse(status_code=404, content={"detail": getattr(exc, "detail", "Resource not found")})
    return templates.TemplateResponse(
        request=request,
        name="404.html",
        context={"active_page": "404"},
        status_code=404
    )

if __name__ == "__main__":
    import os
    import uvicorn
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run("app:app", host="0.0.0.0", port=port, reload=False)
