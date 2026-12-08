"""
Curated Career & Stream Pathfinder Library mapped directly to Dodia Academy's
Psychometric Assessment clusters (Analytical & Tech, Management & Leadership,
Design & Creative, Helping & Teaching, Sports & Athletics, plus Junior Learning Modes).
"""

from typing import Dict, List, Optional


CAREER_LIBRARY: List[Dict] = [
    {
        "slug": "engineering-finance-data",
        "cluster_key": "Analytical & Tech",
        "title": "Engineering, Quantitative Finance (CFA/FRM) & Data Science",
        "stream_tag": "PCM / Commerce + Math",
        "badge_color": "#1d4ed8",
        "icon": "fa-microchip",
        "summary": "Ideal for structured problem-solvers who enjoy mathematical modeling, coding, financial risk systems, and building logical frameworks from first principles.",
        "best_for": "High Analytical Aptitude, Strong Logical Intelligence, Finishers who thrive on measurable precision.",
        "roles": [
            "Software & AI Systems Architect",
            "Chartered Financial Analyst (CFA) / Risk Manager (FRM)",
            "Quantitative & Data Scientist",
            "Aerospace / Robotics / Core Engineer",
        ],
        "key_exams": ["JEE Main & Advanced", "BITSAT / MHT-CET", "CFA / FRM", "CUET / ISI"],
        "thirty_day_habit": "Solve 3 deep multi-step problems daily with phone in another room (45-min uninterrupted focus block).",
    },
    {
        "slug": "management-entrepreneurship",
        "cluster_key": "Management & Leadership",
        "title": "Management, Entrepreneurship & Corporate Strategy",
        "stream_tag": "Commerce / Any Stream + Quantitative",
        "badge_color": "#b45309",
        "icon": "fa-chess-king",
        "summary": "Suited for decisive organisers who take ownership of group outcomes, see big-picture trade-offs, and enjoy converting ideas into sustainable organisations.",
        "best_for": "Decision Ownership, High Execution Drive, Strategic Risk Calibrators.",
        "roles": [
            "Business Strategist & Founder",
            "Investment Banker / Corporate Finance Lead",
            "Chartered Accountant (CA) / Management Consultant",
            "Operations & Growth Leader",
        ],
        "key_exams": ["IPMAT (IIM Indore/Rohtak)", "CAT / XAT", "CA Foundation", "CUET Business"],
        "thirty_day_habit": "Maintain a daily 'Idea -> Finish' closure sheet: finish 1 small deliverable completely before starting a new idea.",
    },
    {
        "slug": "medicine-allied-health",
        "cluster_key": "Analytical & Tech",
        "title": "Medicine, Clinical Psychology & Allied Life Sciences",
        "stream_tag": "PCB (Physics, Chemistry, Biology)",
        "badge_color": "#047857",
        "icon": "fa-stethoscope",
        "summary": "Combines disciplined scientific memory with human empathy and calm composure under pressure — built for students committed to patient care and deep research.",
        "best_for": "High Consistency Index, Emotional Resilience, Empathetic Service Orientation.",
        "roles": [
            "MBBS Physician & Surgeon",
            "Clinical / Counselling Psychologist",
            "Biotechnology & Neuroscience Researcher",
            "Public Health & Hospital Administrator",
        ],
        "key_exams": ["NEET-UG", "AIIMS / JIPMER", "CUET Psychology & Bio", "IISER IAT"],
        "thirty_day_habit": "Use active recall flashcards + teach one biological/psychological concept aloud for 10 minutes each evening.",
    },
    {
        "slug": "design-architecture-media",
        "cluster_key": "Design & Creative",
        "title": "Product Design, Architecture & Visual Storytelling",
        "stream_tag": "Any Stream + Spatial / Portfolio",
        "badge_color": "#7c3aed",
        "icon": "fa-compass-drafting",
        "summary": "For visual-spatial thinkers who spot patterns, craft intuitive experiences, and communicate ideas vividly through spatial, digital, or editorial mediums.",
        "best_for": "Visual / Spatial Learning Style, Original Synthesis, Aesthetic Curiosity.",
        "roles": [
            "UI/UX & Digital Product Designer",
            "Architect & Urban Spatial Planner",
            "Industrial / Automotive Designer",
            "Brand Director & Educational Media Architect",
        ],
        "key_exams": ["UCEED / CEED (IITs)", "NID DAT", "NATA (Architecture)", "CUET Fine Arts"],
        "thirty_day_habit": "Complete one 25-minute visual sketch, wireframe, or observational study daily — archive every finished piece.",
    },
    {
        "slug": "law-civil-services-education",
        "cluster_key": "Helping & Teaching",
        "title": "Law, Civil Services (UPSC/MPSC) & Human Mentorship",
        "stream_tag": "Humanities / Commerce / Science + Verbal",
        "badge_color": "#be123c",
        "icon": "fa-scale-balanced",
        "summary": "Built for articulate thinkers motivated by justice, governance, policy reform, and shaping communities with persuasive clarity and ethical backbone.",
        "best_for": "Verbal / Auditory Clarity, High Empathy, Ethical & Public Leadership Drive.",
        "roles": [
            "IAS / IPS / IFS Civil Servant",
            "Corporate & Constitutional Advocate",
            "Public Policy & Governance Fellow",
            "Academic Director & Educator",
        ],
        "key_exams": ["CLAT / AILET", "UPSC CSE / MPSC", "CUET Humanities", "NET / SET"],
        "thirty_day_habit": "Read one long-form editorial daily and write a 120-word structured summary stating thesis + 2 counter-arguments.",
    },
    {
        "slug": "defence-sports-leadership",
        "cluster_key": "Sports & Athletics",
        "title": "National Defence, Sports Science & Experiential Leadership",
        "stream_tag": "PCM / Any Stream + Physical & SSB Readiness",
        "badge_color": "#0f766e",
        "icon": "fa-shield-halved",
        "summary": "Tailored for kinesthetic learners with physical stamina, team spirit, crisis courage, and discipline forged outside passive classroom walls.",
        "best_for": "Kinesthetic Execution, High Grit & Stamina, Team Command Under Uncertainty.",
        "roles": [
            "Commissioned Officer (NDA / CDS)",
            "Sports Performance & Biomechanics Specialist",
            "Outdoor Leadership & Adventure Educator",
            "Disaster & Operations Commander",
        ],
        "key_exams": ["UPSC NDA / NA", "CDS / AFCAT", "SSB Interview", "NSNIS / B.P.Ed"],
        "thirty_day_habit": "Pair 35 minutes of morning physical discipline with a fixed 30-minute timed aptitude drill before dinner.",
    },
    {
        "slug": "commerce-chartered-accountancy",
        "cluster_key": "Management & Leadership",
        "title": "Chartered Accountancy (CA), CS, Actuarial & Cooperative Banking",
        "stream_tag": "Commerce / Applied Math + Financial Governance",
        "badge_color": "#0369a1",
        "icon": "fa-landmark",
        "summary": "Built for conscientious analysts who value financial discipline, statutory precision, taxation law, and institutional credit governance.",
        "best_for": "High Discipline, Precision Focus, Long-Horizon Regulatory Mastery.",
        "roles": [
            "Chartered Accountant (CA) / Statutory Auditor",
            "Company Secretary (CS) & Corporate Compliance Head",
            "Actuarial Analyst (IAI / IFoA)",
            "Cooperative & Commercial Bank Risk Officer",
        ],
        "key_exams": ["ICAI CA Foundation & Inter", "ICSI CS", "ACET (Actuarial)", "IBPS / RBI Grade B"],
        "thirty_day_habit": "Maintain a daily 45-minute numeric & balance-sheet accuracy drill without calculator distraction.",
    },
    {
        "slug": "ai-software-digital-economy",
        "cluster_key": "Analytical & Tech",
        "title": "AI Systems, Software Engineering & Cybersecurity Architecture",
        "stream_tag": "PCM / Computer Science + Logical Thinking",
        "badge_color": "#4338ca",
        "icon": "fa-laptop-code",
        "summary": "Suited for systems thinkers who enjoy debugging logic, building scalable applications, automating workflows, and securing digital infrastructure.",
        "best_for": "Pattern Recognition, Deep Work Endurance, Iterative Self-Correction.",
        "roles": [
            "Full-Stack & Cloud Infrastructure Engineer",
            "Applied AI / ML Engineer",
            "Cybersecurity & Forensics Architect",
            "FinTech Systems Developer",
        ],
        "key_exams": ["JEE Main / MHT-CET / BITSAT", "GATE CS", "NIMCET", "IOI / Informatics Olympiads"],
        "thirty_day_habit": "Build one small functioning code project weekly to turn theoretical learning into completed execution.",
    },
]


def filter_careers(cluster_query: str = "", stream_query: str = "", search_q: str = "") -> List[Dict]:
    """Return Career Pathfinder pathways matching cluster, stream, or keyword filters."""
    cq = (cluster_query or "").strip().lower()
    sq = (stream_query or "").strip().lower()
    kq = (search_q or "").strip().lower()
    results = []
    for item in CAREER_LIBRARY:
        if cq and cq != "all" and cq not in item["cluster_key"].lower():
            continue
        if sq and sq != "all" and sq not in item["stream_tag"].lower():
            continue
        if kq:
            haystack = " ".join([
                item["title"],
                item["cluster_key"],
                item["summary"],
                " ".join(item["roles"]),
                " ".join(item["key_exams"]),
            ]).lower()
            if kq not in haystack:
                continue
        results.append(item)
    return results


JUNIOR_ENRICHMENT_LIBRARY: List[Dict] = [
    {
        "slug": "junior-logic-curiosity",
        "cluster_key": "Cognitive Play",
        "title": "Logic Puzzles, Mental Maths & Everyday Science Lab",
        "stream_tag": "Classes 1–6 School Enrichment",
        "badge_color": "#1d4ed8",
        "icon": "fa-puzzle-piece",
        "summary": "Nurtures curiosity and structured reasoning through number riddles, Lego/tangram challenges, and fun hands-on science experiments at home.",
        "key_exams": ["15-Min Daily Puzzle Play", "Activity-Based Math Games"],
    },
    {
        "slug": "junior-creative-studio",
        "cluster_key": "Creative Expression",
        "title": "Drawing, Storytelling & Hands-On Craft Studio",
        "stream_tag": "Classes 1–6 Creative Play",
        "badge_color": "#7c3aed",
        "icon": "fa-palette",
        "summary": "Encourages visual imagination and original thinking through daily sketching, clay/origami craft, and narrating stories in their own words.",
        "key_exams": ["Weekend Sketch & Craft", "Picture-Book Storytelling"],
    },
    {
        "slug": "junior-reading-confidence",
        "cluster_key": "Confidence & Communication",
        "title": "Reading Circle, Vocabulary & Stage Confidence",
        "stream_tag": "Classes 1–6 Language & Social",
        "badge_color": "#be123c",
        "icon": "fa-book-open-reader",
        "summary": "Builds expressive speaking and reading stamina via 10 minutes of aloud reading each evening and sharing ideas warmly in school groups.",
        "key_exams": ["10-Min Aloud Reading", "Show & Tell Speaking"],
    },
    {
        "slug": "junior-outdoor-rhythm",
        "cluster_key": "Physical Vitality",
        "title": "Outdoor Sports, Motor Balance & Active Play Rhythm",
        "stream_tag": "Classes 1–6 Physical Wellness",
        "badge_color": "#0f766e",
        "icon": "fa-person-running",
        "summary": "Channels high energy constructively via 45 minutes of daily outdoor play (running, cycling, skating, or team games) before screen entertainment.",
        "key_exams": ["45-Min Outdoor Play", "Zero-Screen Evening Block"],
    },
    {
        "slug": "junior-finish-ritual",
        "cluster_key": "Study Foundation",
        "title": "25-Minute 'Finish What You Start' Study Ritual",
        "stream_tag": "Classes 1–6 Habit Builder",
        "badge_color": "#b45309",
        "icon": "fa-list-check",
        "summary": "Closes the early execution gap gently by completing one small school worksheet from start to finish on a neat desk before moving to play.",
        "key_exams": ["One-Task Completion Table", "Neat Bag Check at Night"],
    },
    {
        "slug": "junior-calm-resilience",
        "cluster_key": "Emotional Confidence",
        "title": "Mistake-Friendly Learning & Bedtime Praise Reflection",
        "stream_tag": "Classes 1–6 Emotional Security",
        "badge_color": "#047857",
        "icon": "fa-heart",
        "summary": "Replaces fear of mistakes with curiosity by celebrating effort at bedtime and gently trying one tricky question again after a calm breath.",
        "key_exams": ["Bedtime Effort Praise", "Calm Deep-Breath Pause"],
    },
]


def recommend_careers_for_submission(submission: Optional[Dict], min_count: int = 5, tier: Optional[str] = None) -> List[Dict]:
    """
    Returns matched post-test recommendations:
    - Returns [] (empty) when no completed assessment submission exists yet.
    - Returns Class 1-6 School Learning & Holistic Habit Enrichments (never adult careers) for 'junior'.
    - Returns Top 5+ matched career pathways for 'senior', 'college', and 'swot5' full diagnostic results.
    """
    if not submission:
        return []

    eff_tier = (tier or submission.get("tier") or "").strip().lower()
    if eff_tier == "business":
        return []

    perf = submission.get("performance") or {}
    if isinstance(perf, str):
        perf = {}
    analytical = int(perf.get("analytical_thinking") or submission.get("academic_score") or 70)
    creativity = int(perf.get("creativity") or 65)
    leadership = int(perf.get("leadership_potential") or 65)
    consistency = int(submission.get("consistency_score") or 60)
    emo = int(perf.get("emotional_control") or 65)

    if eff_tier == "junior":
        scored_jr = []
        for idx, item in enumerate(JUNIOR_ENRICHMENT_LIBRARY):
            slug = item["slug"]
            score = 68
            if slug == "junior-logic-curiosity":
                score += round((analytical - 55) * 0.3)
            elif slug == "junior-creative-studio":
                score += round((creativity - 55) * 0.3)
            elif slug == "junior-reading-confidence":
                score += round((leadership - 55) * 0.28)
            elif slug == "junior-outdoor-rhythm":
                score += round((consistency - 50) * 0.22)
            elif slug == "junior-finish-ritual":
                score += round((90 - consistency) * 0.25 if consistency < 70 else 18)
            elif slug == "junior-calm-resilience":
                score += round((emo - 55) * 0.24 if emo >= 55 else 20)
            match_pct = max(62, min(96, score))
            enriched = dict(item)
            enriched["match_pct"] = match_pct
            enriched["fit_level"] = "HIGH FOCUS" if match_pct >= 80 else "RECOMMENDED"
            enriched["is_junior_enrichment"] = True
            scored_jr.append((match_pct, -idx, enriched))
        scored_jr.sort(reverse=True)
        return [x[2] for x in scored_jr][:max(min_count, 5)]

    top_text = " ".join([
        str(submission.get("career_cluster") or ""),
        str(submission.get("top_career_label") or ""),
        str(submission.get("vark_primary") or ""),
        " ".join(submission.get("strengths") or []) if isinstance(submission.get("strengths"), list) else "",
    ]).lower()

    scored = []
    for idx, item in enumerate(CAREER_LIBRARY):
        score = 62  # Baseline compatibility %
        slug = item["slug"]
        if item["cluster_key"].lower() in top_text:
            score += 18
        if "analytical" in top_text and slug in ("engineering-finance-data", "ai-software-digital-economy", "commerce-chartered-accountancy"):
            score += 10
        if "management" in top_text and slug in ("management-entrepreneurship", "commerce-chartered-accountancy"):
            score += 10
        if "design" in top_text and slug == "design-architecture-media":
            score += 12
        if "helping" in top_text and slug in ("law-civil-services-education", "medicine-allied-health"):
            score += 12
        if "sports" in top_text and slug == "defence-sports-leadership":
            score += 14

        if slug in ("engineering-finance-data", "ai-software-digital-economy"):
            score += round((analytical - 60) * 0.25)
        elif slug in ("management-entrepreneurship", "commerce-chartered-accountancy"):
            score += round((leadership + consistency - 120) * 0.15)
        elif slug == "design-architecture-media":
            score += round((creativity - 60) * 0.28)
        elif slug in ("medicine-allied-health", "law-civil-services-education"):
            score += round((emo + consistency - 120) * 0.16)
        elif slug == "defence-sports-leadership":
            score += round((consistency - 55) * 0.2)

        match_pct = max(58, min(97, score))
        enriched = dict(item)
        enriched["match_pct"] = match_pct
        enriched["fit_level"] = "HIGH FIT" if match_pct >= 80 else ("GOOD FIT" if match_pct >= 70 else "PROMISING FIT")
        scored.append((match_pct, -idx, enriched))

    scored.sort(reverse=True)
    ranked = [x[2] for x in scored]
    return ranked[:max(min_count, 5)]
