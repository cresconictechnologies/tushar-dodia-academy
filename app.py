"""
Tushar Dodia & Dodia Academy - Production Web Portal & Diagnostic Platform
FastAPI server serving dynamic pages, API endpoints, photo archive, video vault,
and on-demand personalized PDF psychometric report generation with Executive Admin Panel.
"""
import os
import sys
import csv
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
from engine.psychometric_evaluator import load_question_bank, evaluate_full_psychometric
from engine.database import (
    get_all_submissions,
    get_submission_by_id,
    save_new_submission,
    update_submission,
    update_submission_pdf,
    delete_submission,
    get_all_inquiries,
    get_inquiry_by_id,
    save_new_inquiry,
    update_inquiry,
    delete_inquiry,
    sync_json_backups,
    db_insert_or_replace_submission_raw,
    db_insert_or_replace_inquiry_raw,
    get_db_connection,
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
    set_submission_unlocked,
    get_student_submissions,
    get_all_students,
    create_cohort_code,
    list_cohort_codes,
    delete_cohort_code,
    redeem_cohort_code,
    log_student_habit,
    get_student_habits,
    set_admin_setting,
    delete_admin_setting,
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
    cid = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    csec = os.getenv("GOOGLE_CLIENT_SECRET", "").strip()
    return cid, csec


def _safe_next_url(next_url: Optional[str], fallback: str = "/assessment") -> str:
    if next_url and isinstance(next_url, str) and next_url.startswith("/") and not next_url.startswith("//"):
        return next_url
    return fallback


def _render_template(request: Request, name: str, active_page: str, extra: Optional[Dict[str, Any]] = None):
    cms_data = get_all_cms_content()
    cid, csec = _google_oauth_config()
    ctx = {
        "active_page": active_page,
        "is_admin": is_admin_authenticated(request),
        "student": get_authenticated_student(request),
        "google_oauth_enabled": bool(cid and csec),
        "cms": cms_data,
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
    student = get_authenticated_student(request)
    my_subs = get_student_submissions(student["id"], student["email"]) if student else []
    latest_sub = my_subs[0] if my_subs else None
    recommended = recommend_careers_for_submission(latest_sub)
    return _render_template(
        request,
        "careers.html",
        "careers",
        {
            "careers": recommended,
            "latest_sub": latest_sub,
        },
    )


@app.get("/about")
async def about_page(request: Request):
    return _render_template(request, "about.html", "about")


@app.get("/assessment")
async def assessment_page(request: Request):
    return _render_template(request, "assessment.html", "assessment")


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
async def student_login_page(request: Request, next: Optional[str] = "/assessment", mode: Optional[str] = None, google_pending: Optional[str] = None, error: Optional[str] = None):
    student = get_authenticated_student(request)
    safe_next = _safe_next_url(next, "/assessment")
    if student:
        return RedirectResponse(url=safe_next, status_code=302)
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


@app.get("/auth/google")
async def auth_google_start(request: Request, next: Optional[str] = "/assessment"):
    cid, csec = _google_oauth_config()
    safe_next = _safe_next_url(next, "/assessment")
    if not cid or not csec:
        return RedirectResponse(
            url=f"/student/login?google_pending=1&next={safe_next}",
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
    cookie_payload = json.dumps({"state": state, "next": safe_next})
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
    if error:
        return RedirectResponse(url="/student/login?error=Google+sign-in+was+cancelled", status_code=302)
    if not cid or not csec or not code or not state:
        return RedirectResponse(url="/student/login?error=Invalid+Google+OAuth+response", status_code=302)

    raw_cookie = request.cookies.get("dodia_oauth_state", "")
    try:
        saved = json.loads(raw_cookie)
        expected_state = saved.get("state", "")
        safe_next = _safe_next_url(saved.get("next"), "/assessment")
    except Exception:
        expected_state = ""
        safe_next = "/assessment"

    if not expected_state or not secrets.compare_digest(state, expected_state):
        return RedirectResponse(url="/student/login?error=Security+check+failed+please+retry", status_code=302)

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
                return RedirectResponse(url="/student/login?error=Google+token+exchange+failed", status_code=302)

            user_resp = await client.get(
                "https://www.googleapis.com/oauth2/v3/userinfo",
                headers={"Authorization": f"Bearer {access_token}"},
            )
            profile = user_resp.json()
    except Exception as e:
        logger.error("Google OAuth callback error: %s", e)
        return RedirectResponse(url="/student/login?error=Could+not+reach+Google+servers", status_code=302)

    email = (profile.get("email") or "").strip().lower()
    if not email or profile.get("email_verified") is False:
        return RedirectResponse(url="/student/login?error=Verified+Google+email+required", status_code=302)

    student = upsert_google_student(
        email=email,
        name=profile.get("name") or email.split("@")[0],
        google_sub=profile.get("sub") or "",
        avatar_url=profile.get("picture") or "",
    )
    if not student:
        return RedirectResponse(url="/student/login?error=Account+creation+failed", status_code=302)

    client_ip = request.headers.get("x-forwarded-for", request.client.host if request.client else "127.0.0.1").split(",")[0].strip()
    session_token = create_student_auth_session(student["id"], ip=client_ip)
    resp = RedirectResponse(url=safe_next, status_code=302)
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
    )
    if not student:
        raise HTTPException(status_code=500, detail="Could not create student account.")

    client_ip = request.headers.get("x-forwarded-for", request.client.host if request.client else "127.0.0.1").split(",")[0].strip()
    token = create_student_auth_session(student["id"], ip=client_ip)
    safe_next = _safe_next_url(data.next_url, "/assessment")
    resp = JSONResponse({"success": True, "student": {"id": student["id"], "name": student["name"], "email": student["email"], "plan_tier": student["plan_tier"]}, "redirect": safe_next})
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
    safe_next = _safe_next_url(data.next_url, "/assessment")
    resp = JSONResponse({"success": True, "student": {"id": student["id"], "name": student["name"], "email": student["email"], "plan_tier": student["plan_tier"]}, "redirect": safe_next})
    _set_student_cookie(request, resp, token)
    return resp


@app.get("/api/student/me")
async def api_student_me(request: Request):
    student = get_authenticated_student(request)
    if not student:
        return {"authenticated": False, "student": None}
    return {
        "authenticated": True,
        "student": {
            "id": student["id"],
            "name": student["name"],
            "email": student["email"],
            "avatar_url": student.get("avatar_url", ""),
            "plan_tier": student.get("plan_tier", "free"),
            "student_class": student.get("student_class", ""),
            "school_name": student.get("school_name", ""),
            "phone": student.get("phone", ""),
        },
    }


@app.get("/student/logout")
async def student_logout(request: Request):
    resp = RedirectResponse(url="/", status_code=302)
    revoke_student_session(request, resp)
    return resp


@app.get("/student/dashboard")
async def student_dashboard_page(request: Request):
    student = get_authenticated_student(request)
    if not student:
        return RedirectResponse(url="/student/login?next=/student/dashboard", status_code=302)
    my_subs = get_student_submissions(student["id"], student["email"])
    habit_summary = get_student_habits(student["id"])
    latest_sub = my_subs[0] if my_subs else None
    recommended_careers = recommend_careers_for_submission(latest_sub)[:3]
    return _render_template(
        request,
        "student_dashboard.html",
        "student_dashboard",
        {
            "my_submissions": my_subs,
            "habit_summary": habit_summary,
            "recommended_careers": recommended_careers,
        },
    )

# ==============================================================================
# Admin Panel Routes
# ==============================================================================

@app.get("/admin/login")
async def admin_login_page(request: Request):
    """
    Executive Login Interface.
    Never silently auto-bypasses without user clarity; displays active session status if already logged in.
    """
    client_ip = request.headers.get("x-forwarded-for", request.client.host if request.client else "127.0.0.1").split(",")[0].strip()
    locked = is_ip_locked(client_ip)
    already_auth = is_admin_authenticated(request)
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
        return RedirectResponse(url="/admin/login", status_code=302)
    
    submissions = load_submissions()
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
            "inquiries": inquiries,
            "total_submissions": total_submissions,
            "total_inquiries": len(inquiries),
            "high_risks": high_risks,
            "pending_evals": pending_evals,
            "avg_gap": avg_gap,
            "cms": cms_data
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


@app.get("/api/assessment/questions")
async def api_get_assessment_questions(request: Request, tier: Optional[str] = None):
    """Serves the complete Junior (79 Qs) and Senior (75 Qs) psychometric question bank to signed-in students."""
    student = get_authenticated_student(request)
    if not student and not is_admin_authenticated(request):
        raise HTTPException(
            status_code=401,
            detail="Student sign-in required. Please sign in with Google or create a free student account to take the assessment.",
        )
    bank = load_question_bank()
    if tier:
        t = tier.lower().strip()
        if t not in ("junior", "senior"):
            raise HTTPException(status_code=400, detail="Invalid assessment tier. Choose 'junior' or 'senior'.")
        return {"success": True, "tier": t, **bank[t]}
    return {"success": True, "junior": bank["junior"], "senior": bank["senior"]}


@app.post("/api/submit-assessment")
async def api_submit_assessment(data: AssessmentSubmission, request: Request):
    """
    Submits student assessment responses and evaluates all 79 (Junior) or 75 (Senior)
    behavioral items using the unified psychometric scoring engine.
    Requires authenticated student (or admin) session; enforces Freemium report gating.
    """
    student = get_authenticated_student(request)
    is_admin = is_admin_authenticated(request)
    if not student and not is_admin:
        raise HTTPException(
            status_code=401,
            detail="Please sign in with Google or a student account before submitting your psychometric assessment.",
        )

    tier = data.tier.lower().strip()
    if tier not in ("junior", "senior"):
        tier = "senior"

    tier_prefix = "SR" if tier == "senior" else "JR"
    report_id = f"DA-2026-{tier_prefix}-{random.randint(1000, 9999)}"
    clean_name = data.student_name.replace(" ", "_")
    custom_pdf_filename = f"{clean_name}_{report_id}.pdf"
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

    plan_tier = (student or {}).get("plan_tier", "free") if student else "pro"
    is_unlocked = bool(is_admin or plan_tier == "pro")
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
        "status": "New Submission",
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

    # Pre-render 8-page PDF asynchronously only when unlocked (Pro/Admin) so Submit responds instantaneously
    if is_unlocked:
        _PENDING_PDF_TASKS[report_id] = asyncio.create_task(
            _background_render_submission_pdf(report_id, eval_report, custom_pdf_filename)
        )

    all_sections = eval_summary.get("section_scores", [])
    all_careers = eval_summary.get("career_fit", [])

    return {
        "success": True,
        "report_id": report_id,
        "tier": tier,
        "student_name": data.student_name,
        "plan_tier": plan_tier,
        "is_unlocked": is_unlocked,
        "dashboard_url": "/student/dashboard",
        "pdf_url": f"/api/reports/{report_id}/pdf" if is_unlocked else None,
        "answered_count": answered_count,
        "total_questions": total_questions,
        "learning_style": eval_report.learning_style,
        "personality_title": eval_report.personality_title,
        "potential_rating": eval_report.potential_rating,
        "primary_talent": eval_summary.get("primary_talent"),
        "top_career": eval_summary.get("top_career"),
        "career_fit": all_careers if is_unlocked else all_careers[:1],
        "section_scores": all_sections if is_unlocked else all_sections[:2],
        "locked_sections_count": 0 if is_unlocked else max(0, len(all_sections) - 2),
        "scores": scores,
        "message": (
            f"Full 8-Page Dossier unlocked ({answered_count}/{total_questions} questions evaluated)."
            if is_unlocked
            else f"Free Clinical Snapshot ready ({answered_count}/{total_questions} questions). Upgrade to Pro to unlock your 8-Page Confidential PDF & full counselling roadmap."
        ),
    }

@app.get("/api/reports/{report_id}/pdf")
async def api_download_student_report_pdf(report_id: str, request: Request):
    """
    Authorized download of the 8-page diagnostic dossier PDF.
    Accessible by Admin anytime, or by the owning Student ONLY when unlocked (Pro plan / Admin unlocked).
    """
    record = get_submission_by_id(report_id)
    if not record:
        raise HTTPException(status_code=404, detail="Diagnostic report ID not found.")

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
    """Deletes an assessment record from persistent SQLite database."""
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized")
    
    success = delete_submission(report_id)
    if not success:
        raise HTTPException(status_code=404, detail="Report ID not found")
    
    return {"success": True, "message": f"Report {report_id} permanently deleted from database."}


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


@app.get("/api/admin/students")
async def api_admin_list_students(request: Request):
    """Returns all registered student accounts (Google OAuth & Email) for Executive Desk."""
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=403, detail="Unauthorized")
    return {"success": True, "students": get_all_students()}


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
