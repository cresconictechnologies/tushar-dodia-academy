"""
Comprehensive E2E Verification Suite for Tushar Dodia & Dodia Academy Platform.
Tests all pages, APIs, forms, scoring engines, restricted security, admin authentication,
and dynamic 8-page PDF generation across local and live Render environments.
"""
import sys
import time
import requests

def run_suite(base_url: str):
    print(f"\n{'='*75}")
    print(f"RUNNING E2E VERIFICATION SUITE AGAINST: {base_url}")
    print(f"{'='*75}\n")
    
    passed = 0
    failed = 0
    
    def test_assert(desc: str, condition: bool, extra: str = ""):
        nonlocal passed, failed
        if condition:
            passed += 1
            print(f"  [PASS] {desc}")
        else:
            failed += 1
            print(f"  [FAIL] {desc} - {extra}")

    # -------------------------------------------------------------
    # 0. DEDICATED HEALTH CHECK & OWASP SECURITY HEADERS
    # -------------------------------------------------------------
    print("\n--- 0. Testing Dedicated Health Check & OWASP Security Headers ---")
    health_res = requests.get(f"{base_url}/api/health", timeout=20)
    test_assert("GET /api/health returns 200", health_res.status_code == 200)
    health_json = health_res.json()
    test_assert("Health payload has 'status': 'healthy'", health_json.get("status") == "healthy")
    test_assert("Health payload reports repository status", "repository" in health_json or "database" in health_json)
    
    # Verify OWASP Security Headers
    test_assert("X-Content-Type-Options: nosniff present", health_res.headers.get("X-Content-Type-Options") == "nosniff")
    test_assert("X-Frame-Options: SAMEORIGIN present", health_res.headers.get("X-Frame-Options") == "SAMEORIGIN")
    test_assert("Content-Security-Policy header present", "Content-Security-Policy" in health_res.headers)
    test_assert("Referrer-Policy header present", "Referrer-Policy" in health_res.headers)

    # -------------------------------------------------------------
    # 1. PUBLIC WEB PAGES
    # -------------------------------------------------------------
    print("--- 1. Testing Public Web Pages ---")
    pages = [
        ("/", "Modern Strategy", "Home Page"),
        ("/about", "Mr. Tushar Jagdish Dodia", "About Page"),
        ("/services", "Programs Engineered for Real Institutional Impact", "Services Page"),
        ("/gallery", "Visual Evidence of Transformation", "Gallery Page"),
        ("/videos", "Video Wisdom Vault", "Videos Page"),
        ("/contact", "Initiate an Institutional Dialogue", "Contact Page"),
        ("/assessment", "Psychometric Assessment", "Assessment Page"),
        ("/business/login", "Business", "Business Login Page"),
        ("/admin/login", "Executive Admin Desk", "Admin Login Page")
    ]
    for path, keyword, label in pages:
        res = requests.get(f"{base_url}{path}", timeout=20)
        test_assert(f"{label} (GET {path}) returns 200", res.status_code == 200, f"Got {res.status_code}")
        test_assert(f"{label} contains '{keyword}'", keyword in res.text, f"Keyword '{keyword}' missing")

    # -------------------------------------------------------------
    # 2. ANCIENT WISDOM HIGHLIGHTS
    # -------------------------------------------------------------
    print("\n--- 2. Testing Ancient Wisdom Content & References ---")
    home_res = requests.get(f"{base_url}/", timeout=20)
    test_assert("Lord Ram Maryada paradigm present", "Lord Ram: The Maryada" in home_res.text)
    test_assert("Lord Krishna dynamic realpolitik present", "Lord Krishna: Dynamic Realpolitik" in home_res.text)
    test_assert("Chhatrapati Shivaji Maharaj mawala empowerment present", "Chhatrapati Shivaji Maharaj: Grounded Grit" in home_res.text)
    test_assert("Sahyadri Trekking documented reference cited", "Slide 18" in home_res.text)

    # -------------------------------------------------------------
    # 3. RESTRICTED DOWNLOAD ACCESS (SECURITY RULE)
    # -------------------------------------------------------------
    print("\n--- 3. Testing Restricted Download Security ---")
    sample_res = requests.get(f"{base_url}/api/download-sample-report", timeout=20)
    test_assert("Public PDF download is BLOCKED (403 Forbidden)", sample_res.status_code == 403, f"Got {sample_res.status_code}")

    # Unauthenticated admin access should redirect (302)
    admin_unauth = requests.get(f"{base_url}/admin", timeout=20, allow_redirects=False)
    test_assert("Unauthenticated /admin redirects to login (302)", admin_unauth.status_code == 302, f"Got {admin_unauth.status_code}")

    # -------------------------------------------------------------
    # 4. DATA APIS
    # -------------------------------------------------------------
    print("\n--- 4. Testing Public Data APIs ---")
    photos_res = requests.get(f"{base_url}/api/photos", timeout=20)
    test_assert("GET /api/photos returns 200", photos_res.status_code == 200)
    photos = photos_res.json()
    test_assert("Photos array has >= 50 images", len(photos) >= 50, f"Count: {len(photos)}")

    videos_res = requests.get(f"{base_url}/api/videos", timeout=20)
    test_assert("GET /api/videos returns 200", videos_res.status_code == 200)
    videos = videos_res.json()
    test_assert("Videos array has >= 10 lectures", len(videos) >= 10, f"Count: {len(videos)}")

    # -------------------------------------------------------------
    # 5. CONTACT FORM SUBMISSION
    # -------------------------------------------------------------
    print("\n--- 5. Testing Contact Form Submission ---")
    contact_data = {
        "name": "Dr. Virendra Kulkarni",
        "email": "virendra.kulkarni@symbiosis.ac.in",
        "phone": "+91 98220 12345",
        "org": "Symbiosis Institute of Business Management",
        "program": "Corporate Leadership & High-Performance Culture",
        "message": "We would like to invite Mr. Tushar Dodia for a 2-day faculty and executive training program."
    }
    contact_res = requests.post(f"{base_url}/api/contact", json=contact_data, timeout=20)
    test_assert("POST /api/contact returns 200", contact_res.status_code == 200, f"Got {contact_res.status_code}")
    c_json = contact_res.json()
    test_assert("Contact response success is True", c_json.get("success") is True)
    test_inquiry_id = c_json.get("inquiry_id")
    test_assert("Contact returns valid Inquiry ID (INQ-2026-...)", bool(test_inquiry_id and test_inquiry_id.startswith("INQ-2026-")))

    # -------------------------------------------------------------
    # 6. STUDENT AUTH GATE, FREEMIUM & PSYCHOMETRIC ENGINES
    # -------------------------------------------------------------
    print("\n--- 6. Testing Student Login Gate, Freemium & Psychometric Diagnostic Engines ---")

    unauth_q = requests.get(f"{base_url}/api/assessment/questions", timeout=15)
    test_assert("Unauthenticated GET /api/assessment/questions blocked (401)", unauth_q.status_code == 401, f"Got {unauth_q.status_code}")

    sr_payload = {
        "tier": "senior",
        "student_name": "Siddharth Verma",
        "student_class": "Class 9",
        "school_name": "Bishop's High School Pune",
        "parent_name": "Anil Verma",
        "parent_email": "anil.verma@example.com",
        "parent_phone": "+91 98900 11223",
        "academic_score": 86,
        "consistency_score": 42,
        "idea_score": 92,
        "completion_score": 34,
        "user_answers": {str(i): (3 if i % 2 == 0 else 5) for i in range(1, 31)}
    }
    unauth_sub = requests.post(f"{base_url}/api/submit-assessment", json=sr_payload, timeout=15)
    test_assert("Unauthenticated POST /api/submit-assessment blocked (401)", unauth_sub.status_code == 401, f"Got {unauth_sub.status_code}")

    stu_sess = requests.Session()
    test_stu_email = f"e2e_{int(time.time())}@example.com"
    su_res = stu_sess.post(
        f"{base_url}/api/student/signup",
        json={"name": "Siddharth Verma", "email": test_stu_email, "password": "password123", "student_class": "Class 9", "address": "14 MG Road, Shivajinagar, Pune", "next_url": "/assessment"},
        timeout=15,
    )
    test_assert("POST /api/student/signup returns 200", su_res.status_code == 200, f"Got {su_res.status_code}")
    test_assert("Student signup redirects to /student/dashboard first", su_res.json().get("redirect") == "/student/dashboard")
    test_assert("Student session cookie established", "dodia_student_auth" in stu_sess.cookies.get_dict())

    pre_dash = stu_sess.get(f"{base_url}/student/dashboard", timeout=15)
    test_assert(
        "Pre-exam Student Dashboard shows 0 career paths, Give Senior Test CTA, Focus & Brain Puzzles, and hides Executive Login",
        pre_dash.status_code == 200
        and "Recommended Career Paths" not in pre_dash.text
        and "80% Match" not in pre_dash.text
        and "Give Senior Test (Classes 7–10)" in pre_dash.text
        and "Focus &amp; Brain Puzzles" in pre_dash.text
        and "Daily Execution Streak" not in pre_dash.text
        and "Executive Login" not in pre_dash.text,
    )

    auth_q = stu_sess.get(f"{base_url}/api/assessment/questions", timeout=15)
    test_assert("Authenticated GET /api/assessment/questions returns 200", auth_q.status_code == 200)
    q_json = auth_q.json()
    test_assert(
        "Senior student (Class 9) question bank returns ONLY Senior tier (75 Qs)",
        q_json.get("senior", {}).get("total_questions") == 75
        and all(t not in q_json for t in ("junior", "college", "swot5", "business")),
    )
    for blocked_stu_t in ("junior", "college", "swot5", "business"):
        r_sblk = stu_sess.get(f"{base_url}/api/assessment/questions?tier={blocked_stu_t}", timeout=15)
        test_assert(f"Class 9 Senior student blocked from {blocked_stu_t} questions API (403)", r_sblk.status_code == 403)
    stu_biz_sub = stu_sess.post(
        f"{base_url}/api/submit-assessment",
        json={"tier": "business", "student_name": "Siddharth Verma", "student_class": "Founder", "school_name": "Org", "parent_phone": "+91 98000 00001"},
        timeout=15,
    )
    test_assert("Student account blocked from submitting Business assessment (403)", stu_biz_sub.status_code == 403)

    # Senior Assessment (Free tier)
    sr_res = stu_sess.post(f"{base_url}/api/submit-assessment", json=sr_payload, timeout=65)
    test_assert("POST /api/submit-assessment (Senior) returns 200", sr_res.status_code == 200, f"Got {sr_res.status_code}")
    sr_json = sr_res.json()
    test_assert("Senior submission success is True", sr_json.get("success") is True)
    sr_report_id = sr_json.get("report_id")
    test_assert("Senior Report ID generated (DA-2026-SR-...)", bool(sr_report_id and sr_report_id.startswith("DA-2026-SR-")), f"Got {sr_report_id}")
    test_assert("Senior evaluation suggests >= 5 matched career paths", len(sr_json.get("career_fit", [])) >= 5, f"Count: {len(sr_json.get('career_fit', []))}")
    test_assert("Senior scores contains execution gap", "gap" in sr_json.get("scores", {}))
    test_assert("Senior scores contains risk tier", "risk" in sr_json.get("scores", {}))
    test_assert("Free tier keeps 6-page PDF locked initially", sr_json.get("is_unlocked") is False)

    locked_pdf_res = stu_sess.get(f"{base_url}/api/reports/{sr_report_id}/pdf", timeout=15)
    test_assert("Free tier student blocked from locked PDF download (403)", locked_pdf_res.status_code == 403, f"Got {locked_pdf_res.status_code}")

    # Junior Student (Class 4 -> strict Junior isolation + NON-career school enrichment recommendations)
    jr_sess = requests.Session()
    jr_email = f"jr_{int(time.time())}@example.com"
    jr_su = jr_sess.post(
        f"{base_url}/api/student/signup",
        json={"name": "Rhea Kulkarni", "email": jr_email, "password": "password123", "student_class": "Class 4"},
        timeout=15,
    )
    test_assert("Class 4 Junior student signup succeeds & redirects to /student/dashboard", jr_su.status_code == 200 and jr_su.json().get("redirect") == "/student/dashboard")
    jr_q = jr_sess.get(f"{base_url}/api/assessment/questions", timeout=15).json()
    test_assert(
        "Junior student (Class 4) question bank returns ONLY Junior tier (79 Qs)",
        jr_q.get("junior", {}).get("total_questions") == 79
        and all(t not in jr_q for t in ("senior", "college", "swot5", "business")),
    )
    jr_sr_blk = jr_sess.get(f"{base_url}/api/assessment/questions?tier=senior", timeout=15)
    test_assert("Class 4 Junior student blocked from Senior questions (403)", jr_sr_blk.status_code == 403)
    jr_ass = jr_sess.get(f"{base_url}/assessment", timeout=15).text
    test_assert(
        "Class 4 /assessment shows ONLY Junior card and hides Senior/College/Business/SWOT",
        "Junior Psychometric Assessment" in jr_ass
        and "Senior Psychometric Assessment" not in jr_ass
        and "College Diagnostic" not in jr_ass
        and "Business, Job &amp; Executive Psychometric" not in jr_ass,
    )
    jr_payload = {
        "tier": "junior",
        "student_name": "Rhea Kulkarni",
        "student_class": "Class 4",
        "school_name": "Vibgyor High School",
        "parent_name": "Pooja Kulkarni",
        "parent_email": jr_email,
        "parent_phone": "+91 98230 44556",
        "academic_score": 88,
        "consistency_score": 48,
        "idea_score": 90,
        "completion_score": 42,
        "user_answers": {str(i): (1 if i % 2 == 0 else 0) for i in range(1, 31)}
    }
    jr_res = jr_sess.post(f"{base_url}/api/submit-assessment", json=jr_payload, timeout=65)
    test_assert("POST /api/submit-assessment (Junior) returns 200", jr_res.status_code == 200, f"Got {jr_res.status_code}")
    jr_json = jr_res.json()
    test_assert("Junior submission success is True", jr_json.get("success") is True)
    jr_report_id = jr_json.get("report_id")
    test_assert("Junior Report ID generated (DA-2026-JR-...)", bool(jr_report_id and jr_report_id.startswith("DA-2026-JR-")), f"Got {jr_report_id}")
    jr_titles = " ".join(c.get("title", "") for c in jr_json.get("career_fit", []))
    test_assert(
        "Junior (1-6) evaluation returns School Learning & Habit Enrichment Focuses (NO adult career titles)",
        len(jr_json.get("career_fit", [])) >= 5
        and "Engineering" not in jr_titles
        and "Chartered" not in jr_titles
        and "Medicine" not in jr_titles,
    )
    jr_dash = jr_sess.get(f"{base_url}/student/dashboard", timeout=15).text
    test_assert(
        "Junior dashboard renders School Learning & Holistic Habit Focus Areas (Classes 1-6) instead of Career Paths",
        "School Learning &amp; Holistic Habit Focus Areas (Classes 1–6)" in jr_dash
        and "Give Junior Test (Classes 1–6)" in jr_dash
        and "Recommended Career Paths" not in jr_dash,
    )

    # Class 11-12 Student (strict College-tier isolation)
    col_sess = requests.Session()
    col_email = f"col_{int(time.time())}@example.com"
    col_su = col_sess.post(
        f"{base_url}/api/student/signup",
        json={"name": "Aarav Joshi", "email": col_email, "password": "password123", "student_class": "Class 12"},
        timeout=15,
    )
    test_assert("Class 12 student signup succeeds (200)", col_su.status_code == 200)
    col_q = col_sess.get(f"{base_url}/api/assessment/questions", timeout=15).json()
    test_assert(
        "Class 12 student question bank returns ONLY College tier (20 Qs)",
        col_q.get("college", {}).get("total_questions") == 20
        and all(t not in col_q for t in ("junior", "senior", "swot5", "business")),
    )
    col_ass = col_sess.get(f"{base_url}/assessment", timeout=15).text
    test_assert(
        "Class 12 /assessment shows ONLY College card and hides Junior/Senior/Business",
        "Junior &amp; Senior College Diagnostic" in col_ass
        and "Junior Psychometric Assessment" not in col_ass
        and "Senior Psychometric Assessment" not in col_ass
        and "Business, Job &amp; Executive Psychometric" not in col_ass,
    )

    stu_dash = stu_sess.get(f"{base_url}/student/dashboard", timeout=15)
    test_assert("Authenticated /student/dashboard returns 200", stu_dash.status_code == 200)
    test_assert("Student dashboard lists submitted report", sr_report_id in stu_dash.text)
    test_assert("Student dashboard displays >= 5 matched career options AFTER exam", "Recommended Career Paths" in stu_dash.text and "Top" in stu_dash.text)

    careers_redir = requests.get(f"{base_url}/careers", timeout=15, allow_redirects=False)
    test_assert("GET /careers removed from public tabs and redirects (302)", careers_redir.status_code == 302)

    # Guest blocked on SWOT5 too
    sw_payload = {
        "tier": "swot5",
        "student_name": "Guest Snapshot",
        "student_class": "Class 9",
        "school_name": "Demo School",
        "parent_name": "Demo Parent",
        "parent_phone": "+91 98000 00001",
        "user_answers": {"q1": 1, "q2": 2, "q3": 0, "q4": 2, "q5": 1},
    }
    sw_unauth_q = requests.get(f"{base_url}/api/assessment/questions?tier=swot5", timeout=15)
    test_assert("Guest GET /api/assessment/questions?tier=swot5 blocked (401)", sw_unauth_q.status_code == 401)
    sw_unauth = requests.post(f"{base_url}/api/submit-assessment", json=sw_payload, timeout=15)
    test_assert("Guest POST /api/submit-assessment (swot5) blocked (401)", sw_unauth.status_code == 401)

    # Business Login & 75-Q Universal Diagnostic
    biz_sess = requests.Session()
    biz_email = f"biz_{int(time.time())}@company.com"
    biz_su = biz_sess.post(
        f"{base_url}/api/business/signup",
        json={"name": "Vikramaditya Mehta", "email": biz_email, "password": "password123", "company_name": "Meridian Advisory", "designation": "Founder", "city": "Pune"},
        timeout=15,
    )
    test_assert("POST /api/business/signup succeeds (200)", biz_su.status_code == 200)
    biz_q = biz_sess.get(f"{base_url}/api/assessment/questions", timeout=15).json()
    test_assert(
        "Business question bank returns ONLY Business tier (75 Qs) & excludes Student tiers",
        biz_q.get("business", {}).get("total_questions") == 75
        and all(t not in biz_q for t in ("junior", "senior", "college", "swot5")),
    )
    for blocked_t in ("junior", "senior", "college", "swot5"):
        r_blk = biz_sess.get(f"{base_url}/api/assessment/questions?tier={blocked_t}", timeout=15)
        test_assert(f"Business account blocked from {blocked_t} questions (403)", r_blk.status_code == 403)
    biz_jr_sub = biz_sess.post(
        f"{base_url}/api/submit-assessment",
        json={"tier": "senior", "student_name": "Vikramaditya", "student_class": "Class IX", "school_name": "School", "parent_phone": "+91 98111 22334"},
        timeout=15,
    )
    test_assert("Business account blocked from submitting Student assessment (403)", biz_jr_sub.status_code == 403)

    # Pre-Exam Onboarding / Profile Completion Update (captures missing Google signup fields: Phone, Profession, Business Name, City, Address)
    biz_prof = biz_sess.post(
        f"{base_url}/api/student/profile",
        json={"phone": "+91 98111 22334", "designation": "Managing Partner", "company_name": "Meridian Advisory", "city": "Pune", "address": "Suite 402, Bund Garden Rd, Pune"},
        timeout=15,
    )
    test_assert("POST /api/student/profile updates Business profession/company/phone/city/address (200)", biz_prof.status_code == 200 and biz_prof.json().get("student", {}).get("company_name") == "Meridian Advisory" and biz_prof.json().get("student", {}).get("address") == "Suite 402, Bund Garden Rd, Pune")

    biz_ans = {f"b{i}": (0 if i <= 10 else 3) for i in range(1, 76)}
    biz_sub = biz_sess.post(
        f"{base_url}/api/submit-assessment",
        json={"tier": "business", "student_name": "Vikramaditya Mehta", "student_class": "Founder & Strategist", "school_name": "Meridian Advisory", "parent_name": "Pune", "parent_phone": "+91 98111 22334", "user_answers": biz_ans},
        timeout=65,
    )
    biz_json = biz_sub.json() if biz_sub.status_code == 200 else {}
    test_assert(
        "75-Q Business Diagnostic succeeds as Admin-only submission receipt (no scores/careers/PDF exposed to participant)",
        biz_sub.status_code == 200
        and biz_json.get("admin_only") is True
        and biz_json.get("career_fit") == []
        and biz_json.get("scores") == {}
        and biz_json.get("pdf_url") is None,
    )
    biz_pdf_blocked = biz_sess.get(f"{base_url}/api/reports/{biz_json.get('report_id')}/pdf", timeout=15)
    test_assert("Business participant blocked from /api/reports/{id}/pdf (403 Admin-only)", biz_pdf_blocked.status_code == 403)
    biz_dash = biz_sess.get(f"{base_url}/business/dashboard", timeout=15)
    test_assert(
        "GET /business/dashboard returns 200 with Admin-only submission receipt and zero score/PDF leakage",
        biz_dash.status_code == 200
        and "Meridian Advisory" in biz_dash.text
        and (biz_json.get("report_id") or "") in biz_dash.text
        and "Submitted for Admin Review" in biz_dash.text
        and "/api/reports/" not in biz_dash.text
        and "Execution Gap" not in biz_dash.text
        and "bizFinderSection" in biz_dash.text,
    )

    # Business Finder ("अपना बिज़नेस खोजें") instant personal recommendation + single-fill persistence + Student isolation
    stu_bf_blocked = stu_sess.post(
        f"{base_url}/api/business/finder",
        json={"participant_name": "Student Blocked", "readiness_score": 50, "attitude_score": 50, "answers": {"radios": {"cap": 2}}},
        timeout=15,
    )
    test_assert("Student account blocked from POST /api/business/finder (403)", stu_bf_blocked.status_code == 403)

    bf_payload = {
        "participant_name": "Vikramaditya Mehta",
        "phone": "+91 98111 22334 · Pune",
        "readiness_score": 85,
        "attitude_score": 90,
        "education_level": "pg",
        "current_status": "व्यवसायी",
        "region": "pun",
        "top_education_ideas": [{"title": "IT सर्विस: वेबसाइट, ऐप और सॉफ्टवेयर डेवलपमेंट", "match_pct": 94, "description": "कंपनियों व दुकानों के लिए वेबसाइट और सॉफ्टवेयर बनाना।", "capital_label": "कम", "speed_label": "मध्यम", "day_1_30": "3 डेमो वेबसाइट बनाएं", "day_31_60": "पहला पेड क्लाइंट", "day_61_90": "स्केल निर्णय", "why_fit": ["शिक्षा/क्षेत्र: कंप्यूटर / IT"], "gaps": []}],
        "top_other_ideas": [{"title": "कंसल्टिंग / HR / बिज़नेस सलाह", "match_pct": 89, "description": "संस्थाओं को रणनीति व HR सेवाएँ।", "capital_label": "कम", "speed_label": "तेज़", "day_1_30": "10 संस्थाओं को डायग्नोसिस दें", "day_31_60": "पहला पैकेज", "day_61_90": "रिटेनर बनाएं", "why_fit": ["कौशल: वित्त, प्रशिक्षण"], "gaps": []}],
        "dimensions": {"capability_dims": [{"key": "cap", "label": "पूंजी", "score": 4}], "attitude_dims": [{"key": "at1", "label": "लगन", "score": 5}]},
        "answers": {"radios": {"cap": 4, "reg": "pun"}, "skills": ["computer", "teach"], "education_fields": ["it"]},
        "result_summary": {"readiness_headline": "Vikramaditya Mehta, आपकी तैयारी मज़बूत है।", "strengths": ["पूंजी"], "improvements": ["नेटवर्क"], "selected_tags": [{"kind": "edu", "label": "कंप्यूटर / IT"}]},
    }
    bf_post = biz_sess.post(f"{base_url}/api/business/finder", json=bf_payload, timeout=15)
    bf_entry = (bf_post.json() or {}).get("entry", {}) if bf_post.status_code == 200 else {}
    bf_id = bf_entry.get("id", "")
    test_assert("POST /api/business/finder saves evaluation and returns personal recommendation immediately (200)", bf_post.status_code == 200 and bf_id.startswith("BF-") and bf_entry.get("readiness_score") == 85)
    biz_dash_after_bf = biz_sess.get(f"{base_url}/business/dashboard", timeout=15)
    test_assert("GET /business/dashboard persists saved Business Finder history across reloads (no repeat fill required)", biz_dash_after_bf.status_code == 200 and bf_id in biz_dash_after_bf.text and ("IT सर्विस: वेबसाइट, ऐप और सॉफ्टवेयर डेवलपमेंट" in biz_dash_after_bf.text or r"IT \u0938\u0930\u094d\u0935\u093f\u0938" in biz_dash_after_bf.text))

    pub_home = requests.get(f"{base_url}/", timeout=15).text
    pub_services = requests.get(f"{base_url}/services", timeout=15).text
    pub_about = requests.get(f"{base_url}/about", timeout=15).text
    pub_videos = requests.get(f"{base_url}/videos", timeout=15).text
    pub_contact = requests.get(f"{base_url}/contact", timeout=15).text
    pub_ass = requests.get(f"{base_url}/assessment", timeout=15).text
    pub_log = requests.get(f"{base_url}/student/login", timeout=15).text

    test_assert("V2 preview routes cleanly removed from V1 public pages", "/v2" not in pub_home)
    test_assert("Home page removes all pricing & fee labels", not any(p in pub_home for p in ("₹", "35,000", "50,000", "48,000", "30,000", "150 / Hour", "Fee Inquiry")))
    test_assert("About page embeds Head Office map", "Buldhana" in pub_about or "google.com/maps" in pub_about)
    test_assert("Videos page free of '160' text", "160" not in pub_videos)
    test_assert("Assessment page removes 'free of cost' and ₹3,000 fee", "free of cost" not in pub_ass.lower() and "3,000" not in pub_ass)
    test_assert("Business & Free SWOT cards hidden on /assessment before login", "Business, Job &amp; Executive Psychometric" not in pub_ass and "Quick 5-Question SWOT Snapshot" not in pub_ass and "startAssessment('business')" not in pub_ass and "startAssessment('swot5')" not in pub_ass)
    stu_ass = stu_sess.get(f"{base_url}/assessment", timeout=15).text
    test_assert(
        "Class 9 Senior /assessment shows ONLY Senior card and hides Junior/College/Business/SWOT",
        "Senior Psychometric Assessment" in stu_ass
        and "Junior Psychometric Assessment" not in stu_ass
        and "College Diagnostic" not in stu_ass
        and "Quick 5-Question SWOT Snapshot" not in stu_ass
        and "Business, Job &amp; Executive Psychometric" not in stu_ass,
    )

    # Role Isolation Security Audit: Students & Business Persons CANNOT access Admin Panel or spoof legacy token
    stu_admin_page = stu_sess.get(f"{base_url}/admin", timeout=15, allow_redirects=False)
    stu_admin_login = stu_sess.get(f"{base_url}/admin/login", timeout=15, allow_redirects=False)
    stu_admin_api = stu_sess.get(f"{base_url}/api/admin/students", timeout=15)
    biz_admin_page = biz_sess.get(f"{base_url}/admin", timeout=15, allow_redirects=False)
    biz_admin_login = biz_sess.get(f"{base_url}/admin/login", timeout=15, allow_redirects=False)
    biz_admin_api = biz_sess.get(f"{base_url}/api/admin/submissions", timeout=15)
    spoof_res = requests.get(f"{base_url}/api/admin/students", cookies={"dodia_admin_auth": "authenticated_tushar_executive"}, timeout=15)
    cross_stu_on_biz = requests.post(f"{base_url}/api/business/login", json={"email": test_stu_email, "password": "password123"}, timeout=15)
    cross_biz_on_stu = requests.post(f"{base_url}/api/student/login", json={"email": biz_email, "password": "password123"}, timeout=15)
    test_assert("Student redirected to /student/dashboard from /admin & /admin/login (302)", stu_admin_page.status_code == 302 and "/student/dashboard" in stu_admin_page.headers.get("location", "") and stu_admin_login.status_code == 302 and "/student/dashboard" in stu_admin_login.headers.get("location", ""))
    test_assert("Business redirected to /business/dashboard from /admin & /admin/login (302)", biz_admin_page.status_code == 302 and "/business/dashboard" in biz_admin_page.headers.get("location", "") and biz_admin_login.status_code == 302 and "/business/dashboard" in biz_admin_login.headers.get("location", ""))
    test_assert("Student & Business blocked from /api/admin/* (403)", stu_admin_api.status_code == 403 and biz_admin_api.status_code == 403)
    test_assert("Legacy hardcoded admin cookie token rejected (403)", spoof_res.status_code == 403)
    test_assert("Cross-portal email login rejected (403)", cross_stu_on_biz.status_code == 403 and cross_biz_on_stu.status_code == 403)
    auth_ass = biz_sess.get(f"{base_url}/assessment", timeout=15).text
    test_assert(
        "Business /assessment shows ONLY Business view & completely hides Parent/Student/Shardul sections",
        "Business, Job &amp; Executive Psychometric" in auth_ass
        and "What Every Executive &amp; Professional Receives" in auth_ass
        and "What Every Parent Receives" not in auth_ass
        and "Shardul Jadhao" not in auth_ass
        and "Junior Psychometric Assessment" not in auth_ass
        and "Senior Psychometric Assessment" not in auth_ass
        and "Quick 5-Question SWOT Snapshot" not in auth_ass,
    )
    test_assert("Services page shows discounted & crossed-out original fees + Inquiry drawers", "feeDrawer-" in pub_services and "line-through" in pub_services)

    leaked_terms = ["Freemium Student Portal", "GOOGLE_CLIENT_ID", "Sign In with Google to Unlock the Free 75 / 79", "₹0 FOREVER", "Free Psychometric Test"]
    test_assert("Public pages free of internal/mechanical phrasing", not any(t in (pub_home + pub_ass + pub_log) for t in leaked_terms))

    # -------------------------------------------------------------
    # 7. ADMIN AUTHENTICATION & MANAGEMENT
    # -------------------------------------------------------------
    print("\n--- 7. Testing Admin Authentication & Dashboard ---")
    session = requests.Session()
    
    # Bad Login
    bad_login = session.post(f"{base_url}/admin/login", data={"username": "wrong", "password": "wrongpassword"}, timeout=20)
    test_assert("Bad admin login fails (rejected with error message)", "Invalid username or password" in bad_login.text or bad_login.status_code == 401)

    # Valid Login
    login_res = session.post(f"{base_url}/admin/login", data={"username": "admin", "password": "tushar@dodia2026"}, timeout=20, allow_redirects=False)
    test_assert("Valid admin login redirects (302)", login_res.status_code == 302, f"Got {login_res.status_code}")
    test_assert("Admin auth cookie established", "dodia_admin_auth" in session.cookies.get_dict())

    # Dashboard Access
    admin_dash = session.get(f"{base_url}/admin", timeout=20)
    test_assert("Authenticated /admin returns 200", admin_dash.status_code == 200)
    test_assert(
        "Admin dashboard shows separate Student & Business Report tabs and Delete controls",
        "Student Diagnostic Reports" in admin_dash.text
        and "tabBizReportsBtn" in admin_dash.text
        and "Business Psychometric Reports" in admin_dash.text
        and "bizReportsViewSection" in admin_dash.text
        and "clearAllReportsBtn" in admin_dash.text
        and "delete-report-btn" in admin_dash.text,
    )
    stu_sec = admin_dash.text.split('id="bizReportsViewSection"')[0]
    biz_sec = admin_dash.text.split('id="bizReportsViewSection"')[1].split('id="inquiriesViewSection"')[0]
    test_assert("Newly submitted senior report present in Student Reports tab (and excluded from Business tab)", sr_report_id in stu_sec and sr_report_id not in biz_sec)
    test_assert("Newly submitted business report present ONLY in dedicated Business Psychometric Reports tab", (biz_json.get("report_id") or "") in biz_sec and (biz_json.get("report_id") or "") not in stu_sec)
    test_assert("Business Finder submission appears in Admin Business tab and detail endpoint works", bf_id in biz_sec and session.get(f"{base_url}/api/admin/business-finder/{bf_id}", timeout=15).status_code == 200)
    bf_del_res = session.delete(f"{base_url}/api/admin/business-finder/{bf_id}", timeout=15)
    test_assert("DELETE /api/admin/business-finder/{id} deletes test Business Finder record", bf_del_res.status_code == 200 and session.get(f"{base_url}/api/admin/business-finder/{bf_id}", timeout=15).status_code == 404)

    # Admin API: Status Update for Report
    status_update_res = session.post(f"{base_url}/api/admin/reports/{sr_report_id}/status", json={"status": "Evaluated by Tushar Sir"}, timeout=20)
    test_assert("POST update report status returns 200", status_update_res.status_code == 200)
    test_assert("Report status successfully updated", status_update_res.json().get("record", {}).get("status") == "Evaluated by Tushar Sir")

    # Admin API: Status Update for Inquiry
    inq_update_res = session.post(f"{base_url}/api/admin/inquiries/{test_inquiry_id}/status", json={"status": "Contacted"}, timeout=20)
    test_assert("POST update inquiry status returns 200", inq_update_res.status_code == 200)
    test_assert("Inquiry status successfully updated", inq_update_res.json().get("record", {}).get("status") == "Contacted")

    # Admin API: Get Report Details
    detail_res = session.get(f"{base_url}/api/admin/reports/{sr_report_id}", timeout=20)
    test_assert("GET single report details returns 200", detail_res.status_code == 200)
    test_assert("Report details has performance scores", "performance" in detail_res.json())

    # Admin API: Separate Students vs Business Directories & CSV Contact Extraction
    students_res = session.get(f"{base_url}/api/admin/students", timeout=20)
    test_assert("GET /api/admin/students returns separated students_only & business_only arrays", students_res.status_code == 200 and "students_only" in students_res.json() and "business_only" in students_res.json())
    stu_list = students_res.json().get("students_only", [])
    biz_list = students_res.json().get("business_only", [])
    test_assert("Newly signed-up student appears in students_only directory", any(s.get("email") == test_stu_email for s in stu_list) and not any(s.get("email") == biz_email for s in stu_list))
    test_assert("Newly signed-up business person appears in business_only directory", any(b.get("email") == biz_email and b.get("company_name") == "Meridian Advisory" for b in biz_list))

    csv_stu = session.get(f"{base_url}/api/admin/students/export?account_type=student", timeout=20)
    csv_biz = session.get(f"{base_url}/api/admin/students/export?account_type=business", timeout=20)
    test_assert("GET /api/admin/students/export?account_type=student returns UTF-8 CSV with Address & student contacts", csv_stu.status_code == 200 and "text/csv" in csv_stu.headers.get("content-type", "") and "Profession / Designation" in csv_stu.text and "Address" in csv_stu.text and "14 MG Road" in csv_stu.text and test_stu_email in csv_stu.text and biz_email not in csv_stu.text)
    test_assert("GET /api/admin/students/export?account_type=business returns UTF-8 CSV with Address & business contacts", csv_biz.status_code == 200 and "Business / Organization Name" in csv_biz.text and "Address" in csv_biz.text and "Bund Garden Rd" in csv_biz.text and biz_email in csv_biz.text and "Meridian Advisory" in csv_biz.text and test_stu_email not in csv_biz.text)

    # Master Key verification (Admin set -> Student login with Master Key -> Admin login with Master Key -> Clear)
    test_mkey = f"MasterKeyTest_{int(time.time())}"
    mk_set = session.post(f"{base_url}/api/admin/master-key", json={"master_key": test_mkey}, timeout=15)
    test_assert("POST /api/admin/master-key sets hashed Master Key (200)", mk_set.status_code == 200 and mk_set.json().get("configured") is True)
    mk_stu_sess = requests.Session()
    mk_stu_res = mk_stu_sess.post(f"{base_url}/api/student/login", json={"email": test_stu_email, "password": test_mkey}, timeout=15)
    test_assert("Master Key logs into registered student account (200)", mk_stu_res.status_code == 200 and "dodia_student_auth" in mk_stu_sess.cookies.get_dict())
    mk_bad_res = requests.post(f"{base_url}/api/student/login", json={"email": test_stu_email, "password": "WrongKeyValue123"}, timeout=15)
    test_assert("Wrong key rejected on student login (401)", mk_bad_res.status_code == 401)
    mk_adm_sess = requests.Session()
    mk_adm_res = mk_adm_sess.post(f"{base_url}/admin/login", data={"username": "admin", "password": test_mkey}, timeout=15, allow_redirects=False)
    test_assert("Master Key logs into /admin/login (302)", mk_adm_res.status_code == 302 and "dodia_admin_auth" in mk_adm_sess.cookies.get_dict())
    mk_del = session.delete(f"{base_url}/api/admin/master-key", timeout=15)
    test_assert("DELETE /api/admin/master-key clears temporary test key", mk_del.status_code == 200)

    unlock_res = session.post(f"{base_url}/api/admin/reports/{sr_report_id}/unlock", json={"unlocked": True}, timeout=20)
    test_assert("POST /api/admin/reports/{id}/unlock returns 200", unlock_res.status_code == 200 and unlock_res.json().get("is_unlocked") is True)

    # Admin API: Institutional Cohort Code Creation -> Student Redemption -> Cleanup
    cohort_tag = f"E2E{int(time.time()) % 100000}"
    cohort_create = session.post(
        f"{base_url}/api/admin/cohort-codes",
        json={"code": cohort_tag, "institution_name": "E2E Verification Academy", "max_uses": 5},
        timeout=20,
    )
    test_assert("POST /api/admin/cohort-codes creates cohort code (200)", cohort_create.status_code == 200)
    redeem_res = stu_sess.post(f"{base_url}/api/student/redeem-code", json={"code": cohort_tag}, timeout=20)
    test_assert("POST /api/student/redeem-code activates Pro access", redeem_res.status_code == 200 and redeem_res.json().get("success") is True)
    cohort_del = session.delete(f"{base_url}/api/admin/cohort-codes/{cohort_tag}", timeout=20)
    test_assert("DELETE /api/admin/cohort-codes/{code} removes test code", cohort_del.status_code == 200)

    # -------------------------------------------------------------
    # 8. HEADLESS PLAYWRIGHT 8-PAGE PDF GENERATION
    # -------------------------------------------------------------
    print("\n--- 8. Testing On-Demand 8-Page PDF Generation ---")
    print(f"Requesting dynamic PDF for report {sr_report_id} (this triggers headless Chromium)...")
    pdf_start = time.time()
    pdf_res = session.get(f"{base_url}/api/admin/reports/{sr_report_id}/pdf", timeout=75)
    pdf_duration = time.time() - pdf_start
    test_assert(f"GET /api/admin/reports/{sr_report_id}/pdf returns 200 (took {pdf_duration:.1f}s)", pdf_res.status_code == 200, f"Got {pdf_res.status_code}")
    test_assert("PDF content-type is application/pdf", pdf_res.headers.get("content-type") == "application/pdf")
    test_assert("PDF binary starts with '%PDF'", pdf_res.content[:4] == b"%PDF")
    test_assert("PDF file size is > 100 KB", len(pdf_res.content) > 100000, f"Size: {len(pdf_res.content)} bytes")

    biz_report_id = biz_json.get("report_id")
    if biz_report_id:
        biz_detail = session.get(f"{base_url}/api/admin/reports/{biz_report_id}", timeout=20)
        test_assert("Admin CAN view full Business report JSON", biz_detail.status_code == 200 and "performance" in biz_detail.json())
        biz_pdf = session.get(f"{base_url}/api/admin/reports/{biz_report_id}/pdf", timeout=75)
        test_assert(f"Admin Business Executive PDF ({biz_report_id}) renders 200 OK", biz_pdf.status_code == 200 and biz_pdf.content[:4] == b"%PDF")
        biz_del = session.delete(f"{base_url}/api/admin/reports/{biz_report_id}", timeout=20)
        test_assert("DELETE /api/admin/reports/{id} deletes single report (200)", biz_del.status_code == 200)
        biz_after = session.get(f"{base_url}/api/admin/reports/{biz_report_id}", timeout=20)
        test_assert("Deleted report returns 404 on Admin lookup", biz_after.status_code == 404)

    del_all_res = session.delete(f"{base_url}/api/admin/reports", timeout=20)
    test_assert("DELETE /api/admin/reports clears remaining reports (200)", del_all_res.status_code == 200 and del_all_res.json().get("success") is True)
    sr_after = session.get(f"{base_url}/api/admin/reports/{sr_report_id}", timeout=20)
    test_assert("Senior report returns 404 after DELETE /api/admin/reports", sr_after.status_code == 404)

    # -------------------------------------------------------------
    # 9. ADMIN LOGOUT
    # -------------------------------------------------------------
    print("\n--- 9. Testing Admin Logout ---")
    logout_res = session.get(f"{base_url}/admin/logout", timeout=20, allow_redirects=False)
    test_assert("GET /admin/logout redirects (302)", logout_res.status_code == 302)

    # SUMMARY
    print(f"\n{'='*75}")
    print(f"E2E SUITE RESULTS: {passed} PASSED | {failed} FAILED")
    print(f"{'='*75}\n")
    return failed == 0

if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
    success = run_suite(target)
    sys.exit(0 if success else 1)
