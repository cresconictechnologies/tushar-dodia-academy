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


def recommend_careers_for_submission(submission: Optional[Dict]) -> List[Dict]:
    """Prioritize career pathways aligned with a student's latest psychometric cluster."""
    if not submission:
        return CAREER_LIBRARY
    top_text = " ".join([
        str(submission.get("career_cluster") or ""),
        str(submission.get("top_career_label") or ""),
        str(submission.get("vark_primary") or ""),
    ]).lower()
    scored = []
    for idx, item in enumerate(CAREER_LIBRARY):
        score = 0
        if item["cluster_key"].lower() in top_text:
            score += 10
        if "visual" in top_text and item["slug"] == "design-architecture-media":
            score += 5
        if "kinesthetic" in top_text and item["slug"] == "defence-sports-leadership":
            score += 5
        if "auditory" in top_text and item["slug"] == "law-civil-services-education":
            score += 5
        scored.append((score, -idx, item))
    scored.sort(reverse=True)
    return [x[2] for x in scored]
