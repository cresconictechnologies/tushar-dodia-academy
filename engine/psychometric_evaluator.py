"""
Unified Psychometric Evaluation Engine for Dodia Academy
Scores all 79 Junior questions (6 domains) and 75 Senior questions (7 domains)
to produce genuine multi-dimensional reports, career fits, VARK styles,
execution funnels, and clinical diagnostics.
"""
import json
import re
from pathlib import Path
from typing import Dict, Any, List, Tuple
from collections import Counter

from .common import (
    EvaluationReport, StudentProfile, PerformanceSnapshot, BehaviourSnapshot,
    ExecutionFunnel, StrengthItem, RiskItem, RedFlagItem, MindsetShift,
    CareerFitItem, ActionPlanItem
)

BASE_DIR = Path(__file__).resolve().parent.parent
QUESTIONS_JSON = BASE_DIR / "dossier" / "psychometric_questions.json"

_QUESTIONS_CACHE: Dict[str, Any] = {}
_OPT_PREFIX_RE = re.compile(r"^[A-Ea-e]\s*\.\s*")


def reload_question_bank() -> Dict[str, Any]:
    """Forces refresh of cached question bank after Admin edits."""
    global _QUESTIONS_CACHE
    _QUESTIONS_CACHE = {}
    return load_question_bank()


def _enrich_tier_questions(tier_obj: Dict[str, Any]) -> Dict[str, Any]:
    enriched = dict(tier_obj or {})
    qs = []
    for idx_q, q in enumerate(enriched.get("questions", [])):
        q_copy = dict(q)
        q_copy.setdefault("number", idx_q + 1)
        q_copy.setdefault("section_id", "general")
        q_copy.setdefault("section", "ASSESSMENT SECTION")
        q_copy.setdefault("domain", "execution_habits")
        enriched_opts = []
        for idx, opt in enumerate(q_copy.get("options", [])):
            item = dict(opt)
            text_val = item.get("text", "")
            letter = chr(65 + idx)
            m = _OPT_PREFIX_RE.match(text_val)
            clean_label = text_val[m.end():].strip() if m else text_val.strip()
            item["index"] = idx
            item["letter"] = letter
            item["label"] = clean_label or text_val
            enriched_opts.append(item)
        q_copy["options"] = enriched_opts
        qs.append(q_copy)
    enriched["questions"] = qs
    enriched["total_questions"] = len(qs)
    return enriched


def load_question_bank() -> Dict[str, Any]:
    global _QUESTIONS_CACHE
    if not _QUESTIONS_CACHE:
        raw: Dict[str, Any] = {}
        if QUESTIONS_JSON.exists():
            with open(QUESTIONS_JSON, "r", encoding="utf-8") as f:
                raw = json.load(f)
        # Overlay Admin-edited test banks persisted in DB CMS
        try:
            from .database import get_cms_section
            override = get_cms_section("psychometric_questions")
            if isinstance(override, dict) and override:
                for t_key, t_val in override.items():
                    if isinstance(t_val, dict) and t_val.get("questions"):
                        raw[t_key] = t_val
        except Exception:
            pass
        for tier_key in list(raw.keys()):
            if isinstance(raw.get(tier_key), dict):
                raw[tier_key] = _enrich_tier_questions(raw[tier_key])
        _QUESTIONS_CACHE = raw
    return _QUESTIONS_CACHE


def _lookup_answer(q: Dict[str, Any], responses: Dict[str, Any]) -> Any:
    """Finds user answer index (int) for a question by id, form_id, number, or exact Google Form title."""
    if not responses:
        return None
    q_title = (q.get("question") or "").strip()
    candidate_keys = [q["id"], q.get("form_id"), str(q["number"])]
    if q_title:
        candidate_keys.append(q_title)
    # Match prefixed 'Q<num>.' keys sent directly by Google Forms Apps Script
    q_prefix = f"Q{q['number']}."
    matched_val = None
    found = False
    for key in candidate_keys:
        if key is not None and key in responses:
            matched_val = responses[key]
            found = True
            break
    if not found:
        for rk, rv in responses.items():
            if isinstance(rk, str) and rk.strip().startswith(q_prefix):
                matched_val = rv
                found = True
                break
    if not found:
        return None

    val = matched_val
    if isinstance(val, bool):
        return None
    if isinstance(val, int):
        return val
    if isinstance(val, str):
        s = val.strip()
        if s.isdigit():
            return int(s)
        if len(s) == 1 and "A" <= s.upper() <= "E":
            return ord(s.upper()) - 65
        s_low = s.lower()
        for idx, opt in enumerate(q["options"]):
            if (
                s_low == str(opt.get("text", "")).strip().lower()
                or s_low == str(opt.get("label", "")).strip().lower()
                or (opt.get("raw_value") is not None and s_low == str(opt.get("raw_value")).strip().lower())
            ):
                return idx
        # Likert scale numeric prefix match (e.g. "5" or "5 - Strongly agree")
        if s and s[0].isdigit():
            for idx, opt in enumerate(q["options"]):
                if str(opt.get("likert", "")) == s[0]:
                    return idx
    return None

def _domain_avg(domain_scores: Dict[str, List[int]], domain: str, default: int = 60) -> int:
    vals = domain_scores.get(domain, [])
    return round(sum(vals) / len(vals)) if vals else default

def _clamp(val: float, low: int = 15, high: int = 98) -> int:
    return max(low, min(high, int(round(val))))

def evaluate_full_psychometric(
    tier: str,
    student_info: Dict[str, Any],
    responses: Dict[str, Any],
    fallback_scores: Dict[str, int] = None
) -> Tuple[EvaluationReport, Dict[str, Any]]:
    """
    Evaluates complete Junior (79 Qs) or Senior (75 Qs) psychometric responses.
    Returns (EvaluationReport, summary_dict).
    If fewer than 8 actual question responses are provided (e.g. legacy partial calls),
    gracefully blends or falls back to calibrated baseline/provided scores.
    """
    tier = (tier or "senior").lower()
    if tier not in ("junior", "senior", "college", "swot5", "business"):
        tier = "senior"

    bank = load_question_bank()
    tier_data = bank.get(tier, {})
    questions = tier_data.get("questions", [])
    sections_meta = tier_data.get("sections", [])

    domain_scores: Dict[str, List[int]] = {}
    section_scores_raw: Dict[str, List[int]] = {}
    sector_scores: Dict[str, List[int]] = {}
    selected_opts: Dict[str, Dict[str, Any]] = {}
    idea_vals: List[int] = []
    comp_vals: List[int] = []
    vark_counts: Counter = Counter()
    talent_counts: Counter = Counter()
    career_counts: Counter = Counter()
    answered_count = 0

    for q in questions:
        opt_idx = _lookup_answer(q, responses)
        if opt_idx is None or opt_idx < 0 or opt_idx >= len(q["options"]):
            continue
        answered_count += 1
        opt = q["options"][opt_idx]
        selected_opts[q["id"]] = opt
        dom = q["domain"]
        sec_id = q["section_id"]

        if "style" in opt:
            vark_counts[opt["style"]] += 1
            domain_scores.setdefault(dom, []).append(84)
            section_scores_raw.setdefault(sec_id, []).append(84)
        elif "talent" in opt:
            talent_counts[opt["talent"]] += 1
            domain_scores.setdefault(dom, []).append(84)
            section_scores_raw.setdefault(sec_id, []).append(84)
        elif "career" in opt:
            career_counts[opt["career"]] += 1
            domain_scores.setdefault(dom, []).append(84)
            section_scores_raw.setdefault(sec_id, []).append(84)
        elif "sector" in opt:
            sc = int(opt.get("score", 60))
            sector_scores.setdefault(opt["sector"], []).append(sc)
            domain_scores.setdefault(dom, []).append(sc)
            section_scores_raw.setdefault(sec_id, []).append(sc)
            if "idea" in opt:
                idea_vals.append(int(opt["idea"]))
            if "comp" in opt:
                comp_vals.append(int(opt["comp"]))
        else:
            sc = int(opt.get("score", 60))
            domain_scores.setdefault(dom, []).append(sc)
            section_scores_raw.setdefault(sec_id, []).append(sc)
            if dom in ("execution_habits", "learning_persistence", "growth_mindset", "logical_intelligence", "risk_decision", "business_health", "personality_risk", "work_style"):
                if "idea" in opt:
                    idea_vals.append(int(opt["idea"]))
                if "comp" in opt:
                    comp_vals.append(int(opt["comp"]))

    has_full_answers = answered_count >= (3 if tier in ("swot5", "business") else 8)
    fb = fallback_scores or {}

    name = student_info.get("name", "Student")
    first_name = name.split()[0] if name else "Student"
    default_cls = {
        "junior": "Class IV",
        "senior": "Class IX",
        "college": "11th–12th / College",
        "swot5": "Quick SWOT Preview",
        "business": "Business Executive",
    }.get(tier, "Class IX")
    student_class = student_info.get("student_class", default_cls)
    academic_pct_str = str(student_info.get("academic_score", "85%"))
    academic_digits = "".join(c for c in academic_pct_str if c.isdigit())
    academic_input_num = _clamp(int(academic_digits) if academic_digits else 82, 35, 99)

    father_occ = student_info.get("father_occupation", "")
    mother_occ = student_info.get("mother_occupation", "")

    # Section percentage summary map
    section_breakdown: List[Dict[str, Any]] = []
    for s in sections_meta:
        vals = section_scores_raw.get(s["id"], [])
        pct = round(sum(vals) / len(vals)) if vals else None
        section_breakdown.append({
            "id": s["id"],
            "title": s["title"],
            "score": pct,
            "answered": len(vals),
            "total": s.get("count", len(vals))
        })

    if tier == "junior":
        return _build_junior_report(
            name, first_name, student_class, academic_pct_str, academic_input_num,
            student_info, father_occ, mother_occ,
            has_full_answers, answered_count, len(questions),
            domain_scores, section_breakdown, idea_vals, comp_vals,
            vark_counts, talent_counts, fb
        )
    elif tier == "swot5":
        return _build_swot5_report(
            name, first_name, student_class, academic_pct_str, academic_input_num,
            student_info, answered_count, len(questions),
            domain_scores, section_breakdown, idea_vals, comp_vals,
            career_counts, fb
        )
    elif tier == "business":
        return _build_business_report(
            name, first_name, student_class, academic_pct_str, academic_input_num,
            student_info, father_occ, mother_occ,
            has_full_answers, answered_count, len(questions),
            domain_scores, section_breakdown, sector_scores, selected_opts,
            idea_vals, comp_vals, fb
        )
    else:
        return _build_senior_report(
            name, first_name, student_class, academic_pct_str, academic_input_num,
            student_info, father_occ, mother_occ,
            has_full_answers, answered_count, len(questions),
            domain_scores, section_breakdown, idea_vals, comp_vals,
            career_counts, fb, tier=tier
        )


def _build_junior_report(
    name, first_name, student_class, academic_pct_str, academic_input_num,
    student_info, father_occ, mother_occ,
    has_full_answers, answered_count, total_questions,
    domain_scores, section_breakdown, idea_vals, comp_vals,
    vark_counts, talent_counts, fb
) -> Tuple[EvaluationReport, Dict[str, Any]]:

    # VARK dominant learning style
    if sum(vark_counts.values()) > 0:
        ranked_vark = vark_counts.most_common()
        total_v = sum(vark_counts.values())
        top1, c1 = ranked_vark[0]
        p1 = round(c1 * 100 / total_v)
        if len(ranked_vark) > 1:
            top2, c2 = ranked_vark[1]
            p2 = round(c2 * 100 / total_v)
            learning_style = f"{top1} ({p1}%) + {top2} ({p2}%)"
        else:
            learning_style = f"{top1} ({p1}%)"
    else:
        learning_style = "Visual & Kinesthetic (Hands-On Explorer)"

    # Natural Talent Distribution
    top_talents = talent_counts.most_common() if sum(talent_counts.values()) > 0 else [("Analytical", 5), ("Creative", 5), ("Social", 4), ("Physical", 4)]
    primary_talent = top_talents[0][0]
    secondary_talent = top_talents[1][0] if len(top_talents) > 1 else top_talents[0][0]

    if has_full_answers:
        habits_avg = _domain_avg(domain_scores, "execution_habits", 65)
        persist_avg = _domain_avg(domain_scores, "learning_persistence", 68)
        mindset_avg = _domain_avg(domain_scores, "growth_mindset", 70)
        emo_avg = _domain_avg(domain_scores, "emotional_intelligence", 68)
        social_avg = _domain_avg(domain_scores, "social_behavior", 70)

        analytical = _clamp(0.45 * persist_avg + 0.35 * academic_input_num + 0.20 * mindset_avg)
        creativity = _clamp(78 + (12 if primary_talent == "Creative" else (8 if primary_talent == "Analytical" else 4)))
        consistency = _clamp(0.70 * habits_avg + 0.30 * persist_avg)
        discipline = _clamp(0.65 * habits_avg + 0.35 * social_avg)
        leadership = _clamp(0.60 * social_avg + 0.40 * mindset_avg)
        emotional_control = _clamp(0.55 * emo_avg + 0.45 * mindset_avg)

        start_enthusiasm = _clamp(sum(idea_vals) / len(idea_vals)) if idea_vals else 85
        task_completion = _clamp(sum(comp_vals) / len(comp_vals)) if comp_vals else consistency
        planning_strength = _clamp(0.55 * persist_avg + 0.45 * habits_avg)
        mid_task = _clamp((consistency + task_completion) / 2)
        self_correction = _clamp(0.65 * mindset_avg + 0.35 * emo_avg)
        conflict_handling = _clamp(0.60 * social_avg + 0.40 * emo_avg)

        idea_gen = _clamp(max(start_enthusiasm, 65))
        task_comp_rate = task_completion
        plan_strat = planning_strength
        init_exec = _clamp(0.5 * idea_gen + 0.5 * task_comp_rate)
        mid_follow = mid_task
    else:
        analytical = _clamp(fb.get("academic", academic_input_num or 76))
        consistency = _clamp(fb.get("consistency", 50))
        idea_gen = _clamp(fb.get("idea", 86))
        task_comp_rate = _clamp(fb.get("completion", 46))
        creativity = _clamp(0.6 * idea_gen + 28)
        discipline = _clamp(consistency * 0.92)
        leadership = _clamp(0.5 * idea_gen + 20)
        emotional_control = _clamp(0.5 * consistency + 35)
        start_enthusiasm = idea_gen
        task_completion = task_comp_rate
        planning_strength = _clamp(analytical * 0.85)
        mid_task = _clamp((consistency + task_comp_rate) / 2)
        self_correction = _clamp(0.5 * mindset_or_cons(consistency, 65))
        conflict_handling = _clamp(0.5 * emotional_control + 25)
        plan_strat = planning_strength
        init_exec = _clamp((idea_gen + task_comp_rate) / 2)
        mid_follow = mid_task

    gap = max(idea_gen - task_comp_rate, 0)
    if consistency < 55:
        consistency_risk = "HIGH RISK"
        potential_rating = "High Natural Curiosity (Needs Routine Structure)"
        tagline = f"High curiosity ({idea_gen}%) with attention & routine vulnerability ({consistency}%) — Early habit anchoring is essential."
        personality_desc_hindi = "जिज्ञासा और सीखने की इच्छा बहुत अच्छी है — लेकिन ध्यान जल्दी भटकता है और नियमित आदत की ज़रूरत है।"
    elif consistency < 75:
        consistency_risk = "MODERATE"
        potential_rating = "Promising All-Round Learner"
        tagline = f"Balanced early-learner profile ({consistency}% routine consistency) ready for structured focus stretching."
        personality_desc_hindi = "सीखने का संतुलन अच्छा है — रोज़ाना थोड़ा और नियमित अभ्यास इन्हें क्लास में बहुत आगे ले जाएगा।"
    else:
        consistency_risk = "STABLE EXECUTION"
        potential_rating = "Exceptional Foundational Grit"
        tagline = f"Rare early-age discipline ({consistency}%) paired with strong curiosity ({idea_gen}%)."
        personality_desc_hindi = "बहुत ही सुंदर आदतें और ध्यान क्षमता — अब इन्हें रचनात्मक और तार्किक चुनौतियों से आगे बढ़ाना है।"

    # Dynamic Strengths tailored to natural talents & responses
    talent_strengths_map = {
        "Analytical": StrengthItem(code="J–01", title="Analytical & Puzzle Curiosity", description="Puzzles, logic games और cause-effect reasoning में natural पकड़ दिखती है।", tag="DOMINANT TALENT"),
        "Creative": StrengthItem(code="J–01", title="Imaginative & Visual Expression", description="Drawing, storytelling और नए ideas create करने में गहरी रुचि और मौलिकता है।", tag="DOMINANT TALENT"),
        "Social": StrengthItem(code="J–01", title="Expressive Social & Empathy Quotient", description="दोस्तों से जुड़ना, खुलकर संवाद करना और दूसरों की मदद करना स्वाभाविक गुण है।", tag="DOMINANT TALENT"),
        "Physical": StrengthItem(code="J–01", title="High Kinesthetic Energy & Action Drive", description="Active play, sports और hands-on प्रयोगों से ऊर्जा के साथ तेज़ी से सीखता है।", tag="DOMINANT TALENT"),
    }
    strengths = [
        talent_strengths_map.get(primary_talent, talent_strengths_map["Analytical"]),
        StrengthItem(code="J–02", title=f"Secondary {secondary_talent} Orientation", description=f"{primary_talent} के साथ {secondary_talent} गतिविधियों में भी अच्छा संतुलन दिखाई देता है।", tag="KEY STRENGTH"),
        StrengthItem(code="J–03", title=f"Sensory Grasping ({learning_style.split('+')[0].strip()})", description="अपनी पसंदीदा learning style में concepts को सामान्य से दोगुनी गति से पकड़ता है।", tag="KEY STRENGTH"),
    ]
    if self_correction >= 70:
        strengths.append(StrengthItem(code="J–04", title="Growth Mindset & Receptivity", description="गलतियों से घबराने के बजाय सुधार करके दोबारा प्रयास करने का सकारात्मक स्वभाव है।", tag="RARE TRAIT"))
    else:
        strengths.append(StrengthItem(code="J–04", title="Encouragement-Driven Learner", description="प्यार, प्रशंसा और छोटे-छोटे लक्ष्यों के साथ पढ़ाने पर प्रदर्शन तुरंत 2x बेहतर होता है।", tag="KEY STRENGTH"))
    if conflict_handling >= 70:
        strengths.append(StrengthItem(code="J–05", title="Cooperative Peer Leadership", description="समूह में नियम मानना, साझा करना और शांत संवाद बनाए रखना मजबूत पक्ष है।", tag="KEY STRENGTH"))

    # Dynamic Risks
    risks: List[RiskItem] = []
    if consistency < 65:
        risks.append(RiskItem(code="JR–01", title=f"Attention Span & Consistency Vulnerability ({consistency}%)", description="काम शुरू करने का उत्साह अधिक है लेकिन बीच में ध्यान भटकने या छोड़ देने की प्रवृत्ति दिखती है।", severity="HIGH RISK" if consistency < 50 else "MEDIUM-HIGH"))
    if emotional_control < 65:
        risks.append(RiskItem(code="JR–02", title="Frustration Sensitivity Under Difficulty", description="कठिन प्रश्न या हार मिलने पर चिड़चिड़ापन या पीछे हटने की भावना आ सकती है।", severity="MEDIUM-HIGH"))
    if gap >= 30:
        risks.append(RiskItem(code="JR–03", title=f"Starter-Finisher Gap ({gap}%)", description=f"Idea Spark ({idea_gen}%) की तुलना में Task Completion ({task_comp_rate}%) कम है — अधूरे काम पूरे कराने की आदत डालनी होगी।", severity="HIGH RISK" if gap >= 45 else "MEDIUM"))
    if not risks:
        risks.append(RiskItem(code="JR–01", title="Over-Reliance on Routine Comfort", description="आदतें मजबूत हैं; अब धीरे-धीरे नई अनजानी चुनौतियों (stretch puzzles/stage speaking) में भेजना उपयोगी रहेगा।", severity="MEDIUM"))

    career_map_junior = {
        "Analytical": CareerFitItem(title="Logic Puzzles, Mental Maths & Curiosity Lab", subtext="Number riddles, tangram blocks & everyday science discoveries", fit_level="HIGH FOCUS"),
        "Creative": CareerFitItem(title="Creative Drawing, Storytelling & Model Making", subtext="Imagination sketching, origami craft & visual story expression", fit_level="HIGH FOCUS"),
        "Social": CareerFitItem(title="Reading Circle, Stage Confidence & Team Play", subtext="10-min daily aloud reading, show-and-tell & friendly teamwork", fit_level="HIGH FOCUS"),
        "Physical": CareerFitItem(title="Outdoor Sports, Balance & Active Movement Rhythm", subtext="45-min daily outdoor games for motor strength & focus calm", fit_level="HIGH FOCUS"),
    }
    best_fit = [career_map_junior.get(primary_talent), career_map_junior.get(secondary_talent)]
    for k, item in career_map_junior.items():
        if k not in (primary_talent, secondary_talent):
            best_fit.append(CareerFitItem(title=item.title, subtext=item.subtext, fit_level="GOOD FOCUS"))
    best_fit.append(CareerFitItem(title="25-Min 'Finish What You Start' Study Ritual", subtext="Complete one small homework task neatly before moving to play", fit_level="HABIT PRIORITY"))
    best_fit.append(CareerFitItem(title="Mistake-Friendly Confidence & Bedtime Praise", subtext="Replace fear of scolding with curious try-again reflection", fit_level="FOUNDATION"))
    dedup_fit: List[CareerFitItem] = []
    seen_titles = set()
    for bf in best_fit:
        if bf and bf.title not in seen_titles:
            seen_titles.add(bf.title)
            dedup_fit.append(bf)
    best_fit = dedup_fit[:6]

    red_flags = [
        RedFlagItem(severity="HIGH" if gap >= 35 else "MEDIUM", title=f"Execution Gap: {gap}% ({idea_gen}% Start → {task_comp_rate}% Finish)", description="बचपन में अधूरे काम छोड़ने की आदत आगे 8th–10th में exam fatigue का मुख्य कारण बनती है।"),
        RedFlagItem(severity="HIGH" if emotional_control < 60 else "MEDIUM", title="Mistake & Comparison Sensitivity", description="यदि गलती पर डाँट लगे तो बच्चा नए प्रयास करने से बचने लगता है — प्रशंसा और शांत मार्गदर्शन ज़रूरी है।")
    ]

    mindset_shifts = [
        MindsetShift(avoid_quote="मुझसे नहीं हो रहा, मैं नहीं करूँगा", adopt_quote="थोड़ा आराम करके दोबारा कोशिश करता हूँ"),
        MindsetShift(avoid_quote="गलती हो गई तो डाँट पड़ेगी", adopt_quote="गलती सीखने का पहला कदम है"),
        MindsetShift(avoid_quote="सिर्फ खेलूँगा, पढ़ना बोरिंग है", adopt_quote="25 मिनट पढ़ाई finish, फिर मस्ती का पूरा मज़ा"),
    ]

    action_plan = [
        ActionPlanItem(frequency="DAILY", focus_area="25-Min Zero-Screen Study Block", action_steps=f"बिना TV/mobile के रोज़ 25 min शांत table अभ्यास ({learning_style.split('(')[0].strip()} माध्यम से)।", purpose="Focus Endurance"),
        ActionPlanItem(frequency="DAILY", focus_area="Finish What You Start Ritual", action_steps="छोटा task (10–15 min) शुरू से अंत तक पूरा करने के बाद ही दूसरा काम लें।", purpose="Close Execution Gap"),
        ActionPlanItem(frequency="WEEKLY", focus_area=f"{primary_talent} Talent Nourishment", action_steps=f"सप्ताह में 2 घंटे {primary_talent} आधारित गतिविधि (puzzles/art/speaking/sport)।", purpose="Strength Mastery"),
        ActionPlanItem(frequency="DAILY", focus_area="Bedtime 2-Minute Reflection", action_steps="सोने से पहले दिन की 1 अच्छी बात और 1 कठिन प्रयास की माता-पिता द्वारा सराहना।", purpose="Emotional Security"),
    ]

    letter_content = (
        f"प्रिय {first_name} और आदरणीय अभिभावक: {total_questions} प्रश्नों के विस्तृत मूल्यांकन (79-Point Diagnostic) में "
        f"{first_name} का प्रमुख सीखने का तरीका {learning_style} और प्राकृतिक प्रतिभा '{primary_talent}' उभरकर आई है। "
        f"वर्तमान में Idea Spark {idea_gen}%, Consistency {consistency}%, और Completion {task_comp_rate}% है। "
        f"इस उम्र में अंकों के दबाव के बजाय रोज़ाना 25–30 मिनट शांत बैठकर काम पूरा करने की आदत डालना सबसे बड़ा निवेश होगा।"
    )

    student_prof = StudentProfile(
        name=name, student_class=student_class, academic_score=academic_pct_str,
        assessment_type="junior",
        assessment_date=student_info.get("assessment_date", "2026"),
        report_id=student_info.get("report_id", ""),
        role_badge="Junior Foundation (Grades 4-6)",
        organization_name=student_info.get("school_name", ""),
        cover_subtitle="Junior Talent, Learning Style & Habit Foundation Dossier",
        cover_theme="navy",
        father_name=student_info.get("father_name", ""), father_occupation=father_occ,
        father_qualification=student_info.get("father_qualification", ""),
        mother_name=student_info.get("mother_name", ""), mother_occupation=mother_occ,
        mother_qualification=student_info.get("mother_qualification", "")
    )

    report = EvaluationReport(
        student=student_prof,
        potential_rating=potential_rating,
        consistency_risk=consistency_risk,
        header_tagline=tagline,
        learning_style=learning_style,
        behaviour_pattern=f"{primary_talent} Explorer · {consistency}% Routine Consistency",
        personality_title=f"{primary_talent} Explorer — {learning_style.split('+')[0].strip()} Learner",
        personality_desc_hindi=personality_desc_hindi,
        personality_quote="बुनियाद मज़बूत हो तो भविष्य आसान हो जाता है।",
        performance=PerformanceSnapshot(
            analytical_thinking=analytical, creativity=creativity,
            consistency=consistency, discipline=discipline,
            leadership_potential=leadership, emotional_control=emotional_control
        ),
        behaviour=BehaviourSnapshot(
            start_enthusiasm=start_enthusiasm, task_completion=task_completion,
            planning_strength=planning_strength, mid_task_follow_through=mid_task,
            self_correction=self_correction, conflict_handling=conflict_handling
        ),
        hidden_traits=[
            f"प्राथमिक सीखने की शैली: {learning_style}",
            f"प्राकृतिक झुकाव: {primary_talent} (द्वितीयक: {secondary_talent})",
            "Encouragement और structured routine से output तुरंत 2x होता है"
        ],
        communication_style=[
            "Stories और visual/activity उदाहरणों से जल्दी जुड़ता है",
            f"Peer & social cooperation score: {conflict_handling}%",
            f"Self-correction mindset readiness: {self_correction}%"
        ],
        internal_dialogue="अगर सब मुझे समझकर प्रोत्साहित करेंगे तो मैं हर कठिन काम भी कर सकता हूँ",
        strengths=strengths,
        risks=risks,
        execution_funnel=ExecutionFunnel(
            idea_generation=idea_gen, planning_strategy=plan_strat,
            initial_execution=init_exec, mid_task_follow_through=mid_follow,
            task_completion_rate=task_comp_rate
        ),
        execution_quote=f"Start Enthusiasm {idea_gen}% → Task Completion {task_comp_rate}% (Gap: {gap}%).",
        red_flags=red_flags,
        mindset_shifts=mindset_shifts,
        career_inclination_summary=f"Natural Curiosity: {primary_talent} + {secondary_talent} — {learning_style} आधारित सीखने में सर्वश्रेष्ठ।",
        best_fit_careers=best_fit,
        not_suitable_careers=["Pure rote-memorization without visual/activity context", "Harsh comparative pressure"],
        action_plan=action_plan,
        final_verdict_quote="Nurture daily finishing habits today for effortless brilliance in senior classes.",
        if_no_improvement=["Attention span और routine अनियमित रह सकता है", f"Execution gap ({gap}%) बड़ी कक्षाओं में बढ़ सकता है"],
        if_corrected_now=[f"{primary_talent} प्रतिभा उत्कृष्ट परिणामों में बदलेगी", "Self-reliant और confident learner बनेगा"],
        personal_letter_student_name=first_name,
        personal_letter_content=letter_content,
        personal_letter_signoff="खूब सीखो, खूब बढ़ो — Dodia Academy सदैव तुम्हारे साथ है।"
    )

    summary = {
        "answered_count": answered_count,
        "total_questions": total_questions,
        "learning_style": learning_style,
        "primary_talent": primary_talent,
        "top_career": best_fit[0].title if best_fit else "STEM & Structured Thinking",
        "career_fit": [c.dict() for c in best_fit[:6]],
        "section_scores": section_breakdown,
        "scores": {
            "academic": analytical,
            "consistency": consistency,
            "idea": idea_gen,
            "completion": task_comp_rate,
            "gap": gap,
            "risk": consistency_risk
        }
    }
    return report, summary


def _build_business_report(
    name, first_name, student_class, academic_pct_str, academic_input_num,
    student_info, father_occ, mother_occ,
    has_full_answers, answered_count, total_questions,
    domain_scores, section_breakdown, sector_scores, selected_opts,
    idea_vals, comp_vals, fb
) -> Tuple[EvaluationReport, Dict[str, Any]]:
    """
    Universal 75-Question Business, Job & Executive Career Diagnostic Evaluator
    matched directly to the 6 sections of the Dodia Academy Executive Google Form.
    """
    def _opt_raw(qid: str, default: str = "") -> str:
        o = selected_opts.get(qid)
        if not o:
            return default
        return str(o.get("raw_value") or o.get("text") or default).strip()

    situation = _opt_raw("b1", "Business Owner / Working Professional")
    current_sector = _opt_raw("b2", student_info.get("company_name") or father_occ or "Independent / Corporate")
    experience = _opt_raw("b5", "3-7 years")
    city_tier = _opt_raw("b6", student_info.get("city") or "Metro / Growth Hub")
    turnover = _opt_raw("b7", "Pre-revenue / Salaried")
    team_size = _opt_raw("b8", "1-5 members")
    goal_3yr = _opt_raw("b9", "Scale income & build structured independence")
    challenge = _opt_raw("b10", "Time & execution consistency")

    sit_low = situation.lower()
    if "already run" in sit_low or "business" in sit_low and "no business" not in sit_low and "switching" not in sit_low:
        role_badge = "Business Owner & Entrepreneur"
        cover_subtitle = "Business Health, Cashflow & Strategic Expansion Dossier"
        cover_theme = "emerald"
        track_mode = "owner"
    elif "switching" in sit_low or "transition" in sit_low or "job" in sit_low:
        role_badge = "Working Professional / Pivot"
        cover_subtitle = "Career Acceleration, Risk & Transition Strategy Dossier"
        cover_theme = "emerald"
        track_mode = "professional"
    else:
        role_badge = "Aspiring Founder & Executive"
        cover_subtitle = "Universal Career, Entrepreneurship & Readiness Dossier"
        cover_theme = "emerald"
        track_mode = "aspiring"

    if has_full_answers:
        health_avg = _domain_avg(domain_scores, "business_health", 64)
        pers_avg = _domain_avg(domain_scores, "personality_risk", 68)
        work_avg = _domain_avg(domain_scores, "work_style", 66)
        res_avg = _domain_avg(domain_scores, "resources", 62)

        analytical = _clamp(0.42 * health_avg + 0.38 * pers_avg + 0.20 * res_avg)
        consistency = _clamp(0.55 * health_avg + 0.45 * work_avg)
        discipline = _clamp(0.60 * health_avg + 0.40 * work_avg)
        leadership = _clamp(0.55 * pers_avg + 0.45 * res_avg)
        creativity = _clamp(0.65 * pers_avg + 0.35 * work_avg)
        emotional_control = _clamp(0.50 * pers_avg + 0.50 * health_avg)

        start_enthusiasm = _clamp(sum(idea_vals) / len(idea_vals)) if idea_vals else _clamp(pers_avg + 10)
        task_completion = _clamp(sum(comp_vals) / len(comp_vals)) if comp_vals else consistency
        planning_strength = _clamp(0.55 * health_avg + 0.45 * analytical)
        mid_task = _clamp(0.60 * task_completion + 0.40 * discipline)
        self_correction = _clamp(0.55 * pers_avg + 0.45 * res_avg)
        conflict_handling = _clamp(0.55 * emotional_control + 0.45 * leadership)

        idea_gen = _clamp(max(start_enthusiasm, 58))
        task_comp_rate = task_completion
        plan_strat = planning_strength
        init_exec = _clamp(0.55 * idea_gen + 0.45 * task_comp_rate)
        mid_follow = mid_task
    else:
        health_avg = 64
        pers_avg = 72
        work_avg = 68
        res_avg = 62
        analytical = _clamp(fb.get("academic", academic_input_num or 76))
        consistency = _clamp(fb.get("consistency", 56))
        idea_gen = _clamp(fb.get("idea", 86))
        task_comp_rate = _clamp(fb.get("completion", 48))
        discipline = _clamp(consistency * 0.95)
        leadership = _clamp(0.6 * idea_gen + 0.4 * analytical)
        creativity = _clamp(0.7 * idea_gen + 20)
        emotional_control = _clamp(0.5 * consistency + 38)
        start_enthusiasm = idea_gen
        task_completion = task_comp_rate
        planning_strength = _clamp(analytical * 0.9)
        mid_task = task_comp_rate
        self_correction = 66
        conflict_handling = 60
        plan_strat = planning_strength
        init_exec = _clamp((idea_gen + task_comp_rate) / 2)
        mid_follow = mid_task

    gap = max(idea_gen - task_comp_rate, 0)
    if consistency < 55:
        consistency_risk = "HIGH RISK"
        potential_rating = "High Entrepreneurial Drive (Systemization Gap)"
        tagline = f"Strong strategic appetite ({analytical}%), but a {gap}% Execution Gap & {consistency}% operational discipline leaks profit & career momentum."
        personality_desc_hindi = f"व्यावसायिक और तार्किक समझ ({analytical}%) मजबूत है — लेकिन दैनिक सिस्टम, कैशफ़्लो अनुशासन ({consistency}%) और फॉलो-थ्रू पर नियंत्रण जरूरी है।"
    elif consistency < 75:
        consistency_risk = "MODERATE"
        potential_rating = "Growth-Ready Executive / Operator"
        tagline = f"Solid decision capability ({analytical}%) with developing process discipline ({consistency}%). Tightening delegation and KPIs unlocks scale."
        personality_desc_hindi = f"निर्णय क्षमता ({analytical}%) और अनुभव अच्छा है — स्पष्ट KPIs व सिस्टम जोड़ने से आय और स्थिरता तेजी से बढ़ेगी।"
    else:
        consistency_risk = "SCALABLE EXECUTION"
        potential_rating = "Institutional-Grade Operator & Leader"
        tagline = f"High strategic clarity ({analytical}%) reinforced by {consistency}% process rigor — ready for multi-city scale or senior leadership."
        personality_desc_hindi = "अत्यंत संतुलित व्यावसायिक अनुशासन और दूरदर्शिता — अब बड़े विस्तार या उच्च नेतृत्व भूमिका का सही समय है।"

    # Score all 8 Google Form D-section sectors -> produce Top 6 Fit Pathways (min 5!)
    sector_playbooks = {
        "Trading & Retail": ("Trading, Distribution & Specialty Retail", "B2B/D2C wholesale distribution, high-turn inventory & omnichannel supply"),
        "Manufacturing & Processing": ("Manufacturing, FMCG & Contract Processing", "Unit economics, value-added processing & repeat industrial contracts"),
        "Professional & Business Services": ("Consulting, Legal, HR & B2B Agencies", "Low-capex high-margin retainer advisory & corporate service delivery"),
        "Technology & Digital": ("SaaS, AI Automation, E-Commerce & Tech Leadership", "Scalable digital workflows, product management & IT systems"),
        "Food, Hospitality & Experiences": ("F&B Brands, Cloud Kitchens & Experience Franchises", "Unit-level economics, customer loyalty & branded hospitality"),
        "Education & Training": ("EdTech, Skill Academies & Corporate Coaching", "High-trust intellectual property, cohort delivery & mentorship scale"),
        "Finance & Advisory": ("Wealth Advisory, FinTech, CA/CFA Practice & Credit", "Risk-managed compounding, institutional finance & B2B CFO advisory"),
        "Agri, Rural & Green Business": ("Agri-Supply Chain, Solar, EV & Green Logistics", "Regional procurement arbitrage, clean energy & essential commodities"),
    }

    computed_sectors: List[Tuple[str, int]] = []
    for sec_name in sector_playbooks.keys():
        vals = sector_scores.get(sec_name, [])
        if vals:
            base = round(sum(vals) / len(vals))
            adjusted = _clamp(0.75 * base + 0.15 * res_avg + 0.10 * pers_avg)
        else:
            # Sensible differentiation when questions skipped
            seed_bias = {"Finance & Advisory": 74, "Professional & Business Services": 72, "Technology & Digital": 70, "Trading & Retail": 66}.get(sec_name, 58)
            adjusted = _clamp(0.55 * seed_bias + 0.25 * analytical + 0.20 * res_avg)
        computed_sectors.append((sec_name, adjusted))
    computed_sectors.sort(key=lambda x: x[1], reverse=True)

    best_fit: List[CareerFitItem] = []
    for idx_s, (s_name, s_pct) in enumerate(computed_sectors[:6]):
        title_s, sub_s = sector_playbooks[s_name]
        fit = "HIGH FIT" if (idx_s < 2 or s_pct >= 76) else ("GOOD FIT" if s_pct >= 62 else "MODERATE FIT")
        best_fit.append(CareerFitItem(
            title=f"{title_s} ({s_pct}%)",
            subtext=sub_s,
            fit_level=fit
        ))

    top_sector_name, top_sector_pct = computed_sectors[0]
    not_suitable = [
        f"{s_name} ({s_pct}% match — lower natural alignment with your risk/capital profile)"
        for s_name, s_pct in computed_sectors[-2:]
    ]
    career_summary = f"Top Aligned Arena: {top_sector_name} ({top_sector_pct}%) · Resource & Capital Readiness: {res_avg}% · Situation: {situation[:60]}"

    # Extract specific diagnostic insights from b13, b14, b16, b17, b60
    def _opt_score(qid: str, default: int = 60) -> int:
        o = selected_opts.get(qid)
        return int(o.get("score", default)) if o else default

    fin_clarity = _opt_score("b13", health_avg)
    delegation = _opt_score("b14", health_avg)
    stress_ctrl = _opt_score("b16", health_avg)
    processes = _opt_score("b17", health_avg)

    strengths: List[StrengthItem] = [
        StrengthItem(code="S-01", title=f"Primary Arena Resonance: {top_sector_name} ({top_sector_pct}%)", description=f"Across 24 multi-sector evaluation prompts, highest natural affinity and ROI clarity emerged in {top_sector_name}.", tag="TOP ARENA"),
        StrengthItem(code="S-02", title=f"Entrepreneurial & Career Initiative ({idea_gen}%)", description=f"Strong clarity on your 3-year direction ('{goal_3yr}') with proactive willingness to build value.", tag="KEY STRENGTH"),
        StrengthItem(code="S-03", title=f"Strategic & Risk Composure ({pers_avg}%)", description="Capable of weighing calculated commercial, career, and market risk without analysis paralysis.", tag="RARE TRAIT" if pers_avg >= 70 else "KEY STRENGTH"),
        StrengthItem(code="S-04", title=f"Financial & Cashflow Literacy ({fin_clarity}%)", description="Maintains visibility over income, margins, and unit economics rather than operating blindly." if fin_clarity >= 65 else "Recognizes the critical need for structured P&L and cashflow tracking to unlock next growth tier.", tag="KEY STRENGTH"),
        StrengthItem(code="S-05", title=f"Resource & Runway Foundation ({res_avg}%)", description=f"Aligned capital buffer, time commitment, and domain experience ({experience}) for {city_tier}.", tag="KEY STRENGTH"),
        StrengthItem(code="S-06", title=f"Leadership & Ownership Index ({leadership}%)", description="Natural inclination toward decision autonomy and accountable execution.", tag="LEADERSHIP"),
    ]

    risks: List[RiskItem] = []
    if delegation < 62:
        risks.append(RiskItem(code="R-01", title=f"Founder / Individual Bottleneck ({delegation}% Delegation)", description="Work or operations stall if you step away for 7 days — lack of SOPs caps income to personal hours.", severity="HIGH RISK"))
    if gap >= 22 or consistency < 60:
        risks.append(RiskItem(code="R-02", title=f"Strategy-to-Execution Leakage ({gap}% Gap)", description=f"Idea enthusiasm ({idea_gen}%) vs sustained completion ({task_comp_rate}%) slows milestone closure on '{challenge}'.", severity="HIGH RISK" if gap >= 30 else "MEDIUM-HIGH"))
    if processes < 62:
        risks.append(RiskItem(code="R-03", title=f"Informal Systems & KPI Discipline ({processes}%)", description="Decisions rely more on intuition/firefighting than repeatable SOPs, CRM tracking, and weekly review cadences.", severity="MEDIUM-HIGH"))
    if stress_ctrl < 58 or emotional_control < 60:
        risks.append(RiskItem(code="R-04", title=f"Cashflow & Pressure Burnout Exposure ({stress_ctrl}%)", description="Income unpredictability and unresolved bottlenecks create mental fatigue that clouds strategic judgment.", severity="HIGH RISK" if stress_ctrl < 50 else "MEDIUM-HIGH"))
    if res_avg < 58:
        risks.append(RiskItem(code="R-05", title=f"Capital / Runway Cushion Warning ({res_avg}%)", description="Expansion or job-switch moves need a strict 6–12 month runway buffer and staged validation before fixed capex.", severity="MEDIUM-HIGH"))
    supplemental_biz_risks = [
        ("Competitive Differentiation & Moat Erosion", "Avoid competing solely on price or personal hours; document 2 defensible value pillars and recurring retainers."),
        ("Monthly Financial Forecasting Cadence", "Pair daily operations with a fixed 1st-of-month rolling 90-day cashflow & pipeline conversion forecast."),
        ("Decision Fatigue Across Parallel Priorities", "Limit quarterly strategic initiatives to a maximum of 2 core KPIs so execution velocity stays high."),
    ]
    for s_title, s_desc in supplemental_biz_risks:
        if len(risks) >= 4:
            break
        risks.append(RiskItem(code=f"R-0{len(risks) + 1}", title=s_title, description=s_desc, severity="MEDIUM"))
    for idx_r, r_item in enumerate(risks):
        r_item.code = f"R-0{idx_r + 1}"

    red_flags = [
        RedFlagItem(
            severity="HIGH" if (gap >= 28 or delegation < 55) else "MEDIUM",
            title=f"Execution & Bottleneck Risk ({gap}% Funnel Drop | {delegation}% Independence)",
            description=f"Reported primary challenge: '{challenge}'. Without weekly SOP & delegation checkpoints, effort stays linear while stress compounds."
        ),
        RedFlagItem(
            severity="HIGH" if res_avg < 55 or fin_clarity < 55 else "MEDIUM",
            title=f"Unit Economics & Resource Guardrail ({res_avg}% Runway)",
            description=f"Segment ({current_sector}) in {city_tier} demands tight working-capital discipline before committing overhead."
        ),
    ]

    mindset_shifts = [
        MindsetShift(avoid_quote="I have to supervise every tiny detail myself", adopt_quote="Build a 1-page SOP so my team/system executes without me"),
        MindsetShift(avoid_quote="Chasing every new opportunity or role simultaneously", adopt_quote=f"Compound 90 days exclusively inside {top_sector_name} ({top_sector_pct}%)"),
        MindsetShift(avoid_quote="Deciding purely on gut feeling during stress", adopt_quote="Weekly P&L, cashflow runway & pipeline scorecard review"),
    ]

    action_plan = [
        ActionPlanItem(frequency="DAILY", focus_area="90-Min High-ROI Deep Work", action_steps=f"Dedicate first 90 mins exclusively to revenue, pipeline, or skill-building inside {top_sector_name} before reactive messages.", purpose="Protect Leverage"),
        ActionPlanItem(frequency="DAILY", focus_area="Financial & Cashflow Pulse", action_steps="Log daily cash inflow/outflow, receivables, or high-value deliverable progress in one master tracker.", purpose="Profit Clarity"),
        ActionPlanItem(frequency="WEEKLY", focus_area="Bottleneck & Delegation Audit", action_steps=f"Document 1 repeating task tied to '{challenge}' into a checklist/SOP and delegate or automate it.", purpose="Break Bottleneck"),
        ActionPlanItem(frequency="WEEKLY", focus_area="3-Year Goal & Career Review", action_steps=f"Every Sunday check 3-year target ('{goal_3yr}') against actual weekly conversion numbers and top-sector moves.", purpose="Long-Term Alignment"),
    ]

    letter_content = (
        f"Dear {first_name}: Your 75-point Universal Diagnostic maps a clear profile under '{role_badge}' "
        f"with {analytical}% Strategic Clarity, {leadership}% Leadership Ownership, and top natural alignment in "
        f"'{top_sector_name}' ({top_sector_pct}%). Your stated 3-year priority — '{goal_3yr}' — is directly achievable "
        f"provided we close the {gap}% Strategy-to-Execution Gap and address '{challenge}' via measurable weekly KPIs."
    )

    org_display = student_info.get("company_name") or student_info.get("school_name") or current_sector
    role_subtitle = student_class if student_class and student_class != "Business Executive" else f"{role_badge} · {current_sector}"

    student_prof = StudentProfile(
        name=name,
        student_class=role_subtitle,
        academic_score=f"{analytical}%",
        assessment_type="business",
        assessment_date=student_info.get("assessment_date", "2026"),
        report_id=student_info.get("report_id", ""),
        role_badge=role_badge,
        organization_name=org_display,
        cover_subtitle=cover_subtitle,
        cover_theme=cover_theme,
        father_name=student_info.get("city", city_tier),
        father_occupation=f"{current_sector} ({turnover})",
        father_qualification=experience,
        mother_name="",
        mother_occupation=goal_3yr,
        mother_qualification=challenge,
    )

    report = EvaluationReport(
        student=student_prof,
        potential_rating=potential_rating,
        consistency_risk=consistency_risk,
        header_tagline=tagline,
        learning_style=f"{role_badge} · Work Style {work_avg}% · {city_tier}",
        behaviour_pattern=f"Initiative {idea_gen}% → Closure {task_comp_rate}% · {consistency_risk}",
        personality_title=f"{top_sector_name} Specialist ({top_sector_pct}%) — {potential_rating}",
        personality_desc_hindi=personality_desc_hindi,
        personality_quote="बड़ी सफलता सिर्फ आइडिया से नहीं, बल्कि अनुशासित सिस्टम, कैशफ़्लो कंट्रोल और सही सेक्टर चुनाव से बनती है।",
        performance=PerformanceSnapshot(
            analytical_thinking=analytical,
            creativity=creativity,
            consistency=consistency,
            discipline=discipline,
            leadership_potential=leadership,
            emotional_control=emotional_control,
        ),
        behaviour=BehaviourSnapshot(
            start_enthusiasm=start_enthusiasm,
            task_completion=task_completion,
            planning_strength=planning_strength,
            mid_task_follow_through=mid_task,
            self_correction=self_correction,
            conflict_handling=conflict_handling,
        ),
        hidden_traits=[
            f"Current Situation: {situation} | Segment: {current_sector}",
            f"Runway & Resource Index: {res_avg}% | Scale Tier: {turnover} ({team_size})",
            f"Delegation Independence: {delegation}% | Execution Gap: {gap}%",
        ],
        communication_style=[
            f"3-Year Anchor: {goal_3yr}",
            f"Primary Challenge Flagged: {challenge}",
            f"Conflict & Negotiation Composure: {conflict_handling}% | Self-Correction: {self_correction}%",
        ],
        internal_dialogue="मेरा समय, पूँजी और ऊर्जा केवल उच्च-ROI और सिस्टमेटिक विकास पर लगनी चाहिए।",
        strengths=strengths[:6],
        risks=risks[:5],
        execution_funnel=ExecutionFunnel(
            idea_generation=idea_gen,
            planning_strategy=plan_strat,
            initial_execution=init_exec,
            mid_task_follow_through=mid_follow,
            task_completion_rate=task_comp_rate,
        ),
        execution_quote=f"Strategy Initiative {idea_gen}% → Consistent Follow-Through {task_comp_rate}% (Gap: {gap}%).",
        red_flags=red_flags,
        mindset_shifts=mindset_shifts,
        career_inclination_summary=career_summary,
        best_fit_careers=best_fit[:6],
        not_suitable_careers=not_suitable,
        action_plan=action_plan,
        final_verdict_quote=f"75-Dimension Executive Clarity locks your highest-ROI arena in {top_sector_name} ({top_sector_pct}%) with concrete system fixes.",
        if_no_improvement=[
            f"Working hours & stress rise while '{challenge}' remains unresolved",
            f"Execution gap ({gap}%) leaks compounding profit and career leverage",
        ],
        if_corrected_now=[
            f"Focused scale inside {top_sector_name} ({top_sector_pct}% fit) aligned with '{goal_3yr}'",
            "System-driven income & leadership freedom with predictable margins",
        ],
        personal_letter_student_name=first_name,
        personal_letter_content=letter_content,
        personal_letter_signoff="Clarity without execution is potential wasted — execute your 90-day system cleanly.",
    )

    summary = {
        "answered_count": answered_count,
        "total_questions": total_questions,
        "top_career": top_sector_name,
        "role_badge": role_badge,
        "career_fit": [c.dict() for c in best_fit[:6]],
        "section_scores": section_breakdown,
        "scores": {
            "academic": analytical,
            "consistency": consistency,
            "idea": idea_gen,
            "completion": task_comp_rate,
            "gap": gap,
            "risk": consistency_risk,
        },
    }
    return report, summary


def _build_swot5_report(
    name, first_name, student_class, academic_pct_str, academic_input_num,
    student_info, answered_count, total_questions,
    domain_scores, section_breakdown, idea_vals, comp_vals,
    career_counts, fb
) -> Tuple[EvaluationReport, Dict[str, Any]]:
    """Evaluates the 5-Question Free SWOT Snapshot: online-only ~10% glimpse, no downloadable PDF."""
    habits_avg = _domain_avg(domain_scores, "execution_habits", 64)
    logic_avg = _domain_avg(domain_scores, "logical_intelligence", 70)
    emo_avg = _domain_avg(domain_scores, "emotional_intelligence", 66)

    idea_gen = _clamp(sum(idea_vals) / len(idea_vals)) if idea_vals else 82
    comp_rate = _clamp(sum(comp_vals) / len(comp_vals)) if comp_vals else habits_avg
    gap = max(idea_gen - comp_rate, 0)
    consistency_risk = "HIGH RISK" if habits_avg < 55 else ("MODERATE" if habits_avg < 75 else "STABLE")

    top_drive = career_counts.most_common(1)[0][0] if career_counts else "Analytical & Tech"
    s_teaser = (
        f"Top Strength Glimpse (10% SWOT): Natural {top_drive} inclination with {logic_avg}% analytical spark."
    )
    swot_preview = {
        "reveal_percent": 10,
        "strength_teaser": s_teaser,
        "weakness_teaser": f"Locked (10% Hint: Execution Consistency is {habits_avg}% with a {gap}% start-to-finish drop).",
        "opportunity_locked": "Unlock full Psychometric Diagnostic to reveal your Top 5 personalized career pathways & exam roadmap.",
        "threat_locked": "Unlock full Psychometric Diagnostic to inspect distraction loops, stress triggers & 30-day recovery habits.",
    }

    student_prof = StudentProfile(
        name=name, student_class=student_class, academic_score=academic_pct_str,
        assessment_type="swot5",
        assessment_date=student_info.get("assessment_date", "2026"),
    )
    report = EvaluationReport(
        student=student_prof,
        potential_rating=f"Quick SWOT Snapshot ({consistency_risk})",
        consistency_risk=consistency_risk,
        header_tagline=s_teaser,
        learning_style=f"{top_drive} Orientation (Quick 5-Q Preview)",
        behaviour_pattern=f"Start {idea_gen}% → Finish {comp_rate}% (Gap: {gap}%)",
        personality_title=f"{top_drive} Starter Profile — 10% SWOT Glimpse",
        personality_desc_hindi="यह आपकी 5-प्रश्नीय प्रारंभिक SWOT झलक है (केवल 10% विश्लेषण)। पूर्ण रिपोर्ट हेतु मुख्य मूल्यांकन पूरा करें।",
        personality_quote="शुरुआत strong करो — और इस बार Finish भी करो।",
        performance=PerformanceSnapshot(
            analytical_thinking=logic_avg, creativity=72, consistency=habits_avg,
            discipline=habits_avg, leadership_potential=70, emotional_control=emo_avg,
        ),
        behaviour=BehaviourSnapshot(
            start_enthusiasm=idea_gen, task_completion=comp_rate, planning_strength=logic_avg,
            mid_task_follow_through=habits_avg, self_correction=emo_avg, conflict_handling=emo_avg,
        ),
        hidden_traits=[s_teaser],
        communication_style=["Unlock full test for full communication & stress breakdown."],
        internal_dialogue="मेरी क्षमता मजबूत है; सही दिशा और निरंतरता से उत्कृष्ट परिणाम मिलेंगे।",
        strengths=[StrengthItem(code="SW-1", title="10% Strength Signal", description=s_teaser, tag="10% PREVIEW")],
        risks=[RiskItem(code="RW-1", title=f"Execution Consistency ({habits_avg}%)", description="Complete the full Junior/Senior/College test to unlock detailed Risk Radar & 5 Career Paths.", severity=consistency_risk)],
        execution_funnel=ExecutionFunnel(
            idea_generation=idea_gen, planning_strategy=logic_avg, initial_execution=comp_rate,
            mid_task_follow_through=habits_avg, task_completion_rate=comp_rate,
        ),
        execution_quote=f"Initial Spark {idea_gen}% → Follow-Through {comp_rate}%",
        red_flags=[RedFlagItem(severity="MEDIUM", title="90% of SWOT & Career Matrix Locked", description="Full weaknesses, opportunities, threat prevention & 5 career options unlock in the full diagnostic.")],
        mindset_shifts=[MindsetShift(avoid_quote="Guessing career direction without data", adopt_quote="Completing full diagnostic for measurable clarity")],
        career_inclination_summary=f"Primary Spark: {top_drive} (Full Top 5 Career Matrix available in full diagnostic).",
        best_fit_careers=[CareerFitItem(title=f"{top_drive} Track (Preview)", subtext="Unlock full diagnostic for top 5 career recommendations", fit_level="10% PREVIEW")],
        not_suitable_careers=["Full elimination list unlocked in full assessment"],
        action_plan=[ActionPlanItem(frequency="NEXT", focus_area="Complete Full Diagnostic", action_steps="Take the full Junior, Senior, or College Psychometric Assessment for your complete dossier.", purpose="Full 100% SWOT")],
        final_verdict_quote="5-Question Quick SWOT Snapshot (No PDF downloadable).",
        if_no_improvement=["Incomplete clarity on career & execution blindspots"],
        if_corrected_now=["Full diagnostic reveals exact 90% unseen SWOT roadmap"],
        personal_letter_student_name=first_name,
        personal_letter_content="यह आपका 5-प्रश्नीय 10% SWOT प्रीव्यू है। संपूर्ण SWOT विश्लेषण और 5 करियर विकल्पों के लिए मुख्य परीक्षण पूरा करें।",
        personal_letter_signoff="Dodia Academy Mentorship Desk",
    )

    summary = {
        "answered_count": answered_count,
        "total_questions": total_questions,
        "is_swot_preview": True,
        "no_pdf": True,
        "swot_reveal_pct": 10,
        "swot_preview": swot_preview,
        "top_career": top_drive,
        "career_fit": [],
        "section_scores": section_breakdown,
        "scores": {
            "academic": logic_avg,
            "consistency": habits_avg,
            "idea": idea_gen,
            "completion": comp_rate,
            "gap": gap,
            "risk": consistency_risk,
        },
    }
    return report, summary


def mindset_or_cons(consistency: int, default: int) -> int:
    return consistency if consistency else default


def _build_senior_report(
    name, first_name, student_class, academic_pct_str, academic_input_num,
    student_info, father_occ, mother_occ,
    has_full_answers, answered_count, total_questions,
    domain_scores, section_breakdown, idea_vals, comp_vals,
    career_counts, fb, tier: str = "senior"
) -> Tuple[EvaluationReport, Dict[str, Any]]:

    if has_full_answers:
        logic_avg = _domain_avg(domain_scores, "logical_intelligence", 68)
        habits_avg = _domain_avg(domain_scores, "execution_habits", 55)
        family_avg = _domain_avg(domain_scores, "family_influence", 65)
        risk_avg = _domain_avg(domain_scores, "risk_decision", 64)
        emo_avg = _domain_avg(domain_scores, "emotional_intelligence", 62)
        skill_avg = _domain_avg(domain_scores, "skill_gap", 64)

        analytical = _clamp(0.55 * logic_avg + 0.25 * academic_input_num + 0.20 * risk_avg)
        consistency = _clamp(0.75 * habits_avg + 0.25 * skill_avg)
        discipline = _clamp(0.70 * habits_avg + 0.30 * emo_avg)
        leadership = _clamp(0.50 * logic_avg + 0.50 * risk_avg)
        emotional_control = _clamp(0.65 * emo_avg + 0.35 * family_avg)

        # Career creative percentage
        total_car = sum(career_counts.values()) or 1
        creative_pct = round(career_counts.get("Design & Creative", 0) * 100 / total_car)
        creativity = _clamp(max(logic_avg * 0.75, 52) + creative_pct * 0.45)

        start_enthusiasm = _clamp(sum(idea_vals) / len(idea_vals)) if idea_vals else 85
        task_completion = _clamp(sum(comp_vals) / len(comp_vals)) if comp_vals else consistency
        planning_strength = _clamp(0.50 * logic_avg + 0.50 * habits_avg)
        mid_task = _clamp(0.60 * task_completion + 0.40 * consistency)
        self_correction = _clamp(0.60 * emo_avg + 0.40 * skill_avg)
        conflict_handling = _clamp(0.55 * emo_avg + 0.45 * risk_avg)

        idea_gen = _clamp(max(start_enthusiasm, 60))
        task_comp_rate = task_completion
        plan_strat = planning_strength
        init_exec = _clamp(0.55 * idea_gen + 0.45 * task_comp_rate)
        mid_follow = mid_task
    else:
        family_avg = 65
        skill_avg = 60
        risk_avg = 60
        analytical = _clamp(fb.get("academic", academic_input_num or 78))
        consistency = _clamp(fb.get("consistency", 42))
        idea_gen = _clamp(fb.get("idea", 90))
        task_comp_rate = _clamp(fb.get("completion", 32))
        creativity = _clamp(0.65 * idea_gen + 15)
        discipline = _clamp(consistency * 0.9)
        leadership = _clamp((idea_gen + analytical) / 2 * 0.8)
        emotional_control = _clamp(0.5 * consistency + 35)
        start_enthusiasm = idea_gen
        task_completion = task_comp_rate
        planning_strength = _clamp(analytical * 0.85)
        mid_task = task_comp_rate
        self_correction = 62
        conflict_handling = 48
        plan_strat = planning_strength
        init_exec = _clamp((idea_gen + task_comp_rate) / 2)
        mid_follow = mid_task

    gap = max(idea_gen - task_comp_rate, 0)
    if consistency < 55:
        consistency_risk = "HIGH RISK"
        potential_rating = "High Cognitive Capability (Execution Gap Risk)"
        tagline = f"Strong analytical thinking ({analytical}%), but a {gap}% Execution Gap & {consistency}% consistency puts board/competitive goals at risk."
        personality_desc_hindi = f"सोच और समझ क्षमता ({analytical}%) अच्छी है — लेकिन consistency ({consistency}%) और long-term follow-through अभी मुख्य चुनौती है।"
    elif consistency < 75:
        consistency_risk = "MODERATE"
        potential_rating = "High Potential · Developing Execution"
        tagline = f"Balanced analytical base ({analytical}%) with moderate consistency ({consistency}%). Tightening daily systems will unlock top 10% outcomes."
        personality_desc_hindi = f"क्षमता और संतुलन अच्छा है — रोज़ाना structured execution से Top 10% प्रदर्शन आसानी से संभव है।"
    else:
        consistency_risk = "STABLE EXECUTION"
        potential_rating = "Elite Consistent Finisher"
        tagline = f"High aptitude ({analytical}%) matched with rare execution consistency ({consistency}%) — strong readiness for competitive streams."
        personality_desc_hindi = "अत्यंत मजबूत अनुशासन और तार्किक क्षमता — लक्ष्य के प्रति निरंतरता आपकी सबसे बड़ी ताकत है।"

    # Dynamic Career Inclination — guarantee at least 5 distinct career options tailored to report
    total_car = sum(career_counts.values())
    career_meta = {
        "Analytical & Tech": ("Engineering, Quantitative Finance (CFA) & Data Science", "Logical modeling, AI systems & structured precision"),
        "Management & Leadership": ("Management, Chartered Accountancy (CA) & Entrepreneurship", "Decision ownership, strategy & corporate governance"),
        "Design & Creative": ("Product Design, Architecture & Visual Communication", "Original synthesis, UX craft & creative innovation"),
        "Helping & Teaching": ("Medicine, Clinical Psychology, Civil Services (UPSC) & Law", "Human impact, advisory depth & ethical leadership"),
        "Sports & Athletics": ("National Defence (NDA/CDS), Sports Science & Command", "Physical grit, team action & crisis composure"),
    }
    extra_aligned_tracks = [
        CareerFitItem(title="Chartered Accountancy (CA), CS & Banking Governance", subtext="Financial accuracy, audit discipline & cooperative banking", fit_level="GOOD FIT"),
        CareerFitItem(title="AI Software Engineering, Cloud & Cybersecurity", subtext="Systems architecture, coding logic & deep work focus", fit_level="GOOD FIT"),
    ]
    if total_car > 0:
        ranked_careers = career_counts.most_common()
        best_fit = []
        seen_c = set()
        for idx_c, (c_name, cnt) in enumerate(ranked_careers):
            seen_c.add(c_name)
            pct = round(cnt * 100 / total_car)
            title_c, sub_c = career_meta.get(c_name, (c_name, "Strong aptitude fit"))
            fit = "HIGH FIT" if (idx_c == 0 or pct >= 30) else ("GOOD FIT" if pct >= 20 else "MODERATE FIT")
            best_fit.append(CareerFitItem(title=f"{title_c} ({pct}%)", subtext=sub_c, fit_level=fit))
        for c_name, (title_c, sub_c) in career_meta.items():
            if c_name not in seen_c:
                best_fit.append(CareerFitItem(title=title_c, subtext=sub_c, fit_level="ALTERNATIVE FIT"))
        for ex in extra_aligned_tracks:
            if len(best_fit) < 6:
                best_fit.append(ex)
        best_fit = best_fit[:6]
        career_summary = f"Top Career Inclination: {ranked_careers[0][0]} ({round(ranked_careers[0][1]*100/total_car)}%) · Skill-Alignment Index: {skill_avg}%."
        top_career_label = ranked_careers[0][0]
    else:
        best_fit = [
            CareerFitItem(title="Engineering, Quantitative Finance (CFA) & Data Analytics", subtext="Logical & structured reasoning", fit_level="HIGH FIT" if analytical >= 70 else "GOOD FIT"),
            CareerFitItem(title="Management, Entrepreneurship & Corporate Strategy", subtext="Strategic leadership & decision ownership", fit_level="HIGH FIT" if leadership >= 70 else "GOOD FIT"),
            CareerFitItem(title="Chartered Accountancy (CA), CS & Banking Risk", subtext="Financial discipline & regulatory mastery", fit_level="GOOD FIT"),
            CareerFitItem(title="Law, Civil Services (UPSC/MPSC) & Public Governance", subtext="Persuasive articulation & ethical clarity", fit_level="GOOD FIT" if emotional_control >= 65 else "MODERATE FIT"),
            CareerFitItem(title="Product Design, Architecture & Media Innovation", subtext="Visual pattern synthesis & creative execution", fit_level="GOOD FIT" if creativity >= 68 else "MODERATE FIT"),
            CareerFitItem(title="Medicine, Clinical Psychology & Allied Health", subtext="Scientific recall paired with calm empathy", fit_level="EXPLORE FIT"),
        ]
        career_summary = f"Analytical & Structured Reasoning ({analytical}%) — Performs best in problem-solving over rote tasks."
        top_career_label = "Analytical & Strategic Tracks"

    # Dynamic Strengths
    strengths: List[StrengthItem] = []
    if analytical >= 72:
        strengths.append(StrengthItem(code="S–01", title=f"Strong Logical & Conceptual Grasp ({analytical}%)", description="Concepts को रटने के बजाय तार्किक रूप से गहराई में समझने की मजबूत क्षमता।", tag="KEY STRENGTH"))
    else:
        strengths.append(StrengthItem(code="S–01", title=f"Practical Pattern Recognition ({analytical}%)", description="Real-world उदाहरणों और अभ्यास से कठिन विषयों को समझने की क्षमता।", tag="KEY STRENGTH"))
    strengths.append(StrengthItem(code="S–02", title=f"Primary Career Drive: {top_career_label}", description=f"75-प्रश्न मूल्यांकन में {top_career_label} के प्रति स्पष्ट स्वाभाविक रुचि दर्ज हुई है।", tag="CAREER COMPASS"))
    if self_correction >= 65:
        strengths.append(StrengthItem(code="S–03", title=f"Feedback Receptivity & Growth ({self_correction}%)", description="कमियों को पहचानकर खुद को सुधारने की मानसिक तैयारी अच्छी है।", tag="RARE TRAIT"))
    if risk_avg >= 68:
        strengths.append(StrengthItem(code="S–04", title=f"Decisive Risk Ownership ({risk_avg}%)", description="अनिश्चित या दबाव की स्थिति में सोच-समझकर निर्णय लेने का आत्मविश्वास है।", tag="RARE TRAIT"))
    if family_avg >= 72:
        strengths.append(StrengthItem(code="S–05", title=f"Healthy Family Support Alignment ({family_avg}%)", description="परिवार के साथ अपेक्षाओं और करियर दिशा में सकारात्मक तालमेल मौजूद है।", tag="KEY STRENGTH"))
    if emotional_control >= 68:
        strengths.append(StrengthItem(code="S–06", title=f"Emotional Stability Under Stress ({emotional_control}%)", description="दबाव और असहमति की स्थितियों में मानसिक संतुलन बनाए रखने की क्षमता।", tag="KEY STRENGTH"))

    # Dynamic Risks
    risks: List[RiskItem] = []
    if consistency < 65 or gap >= 25:
        risks.append(RiskItem(code="R–01", title=f"Starter-vs-Finisher Execution Gap ({gap}%)", description=f"शुरुआती ऊर्जा ({idea_gen}%) की तुलना में अंतिम समापन ({task_comp_rate}%) कम है — 10th–12th और प्रतियोगी परीक्षाओं में यही मुख्य अवरोध बनता है।", severity="HIGH RISK" if gap >= 35 or consistency < 55 else "MEDIUM-HIGH"))
    if discipline < 65:
        risks.append(RiskItem(code="R–02", title=f"Self-Discipline & Distraction Vulnerability ({discipline}%)", description="अकेले अध्ययन के दौरान एकाग्रता बनाए रखने और मोबाइल/अन्य विकर्षणों से बचने हेतु दैनिक नियम आवश्यक हैं।", severity="HIGH RISK" if discipline < 50 else "MEDIUM-HIGH"))
    if family_avg < 60:
        risks.append(RiskItem(code="R–03", title=f"Family Comparison / Expectation Pressure ({100 - family_avg}%)", description="तुलना या अपेक्षाओं के अनकहे दबाव से निर्णय लेते समय झिझक या मानसिक तनाव महसूस होता है।", severity="MEDIUM-HIGH"))
    if skill_avg < 65:
        risks.append(RiskItem(code="R–04", title=f"Interest vs. Skill Execution Gap ({skill_avg}%)", description="लक्ष्य आकर्षक लगता है लेकिन संबंधित कौशल में नियमित अभ्यास और दक्षता बढ़ाने की आवश्यकता है।", severity="MEDIUM-HIGH"))
    if emotional_control < 60:
        risks.append(RiskItem(code="R–05", title=f"Stress & Critique Sensitivity ({emotional_control}%)", description="आलोचना या कठिन परिस्थितियों में आत्मविश्वास डगमगाने से बचाने हेतु EQ प्रशिक्षण उपयोगी है।", severity="MEDIUM"))
    if not risks:
        risks.append(RiskItem(code="R–01", title="Perfectionism / Peak Performance Pacing", description="आधार मजबूत है; उच्च लक्ष्य प्राप्त करने हेतु समय प्रबंधन (timed mocks) पर ध्यान केंद्रित रखें।", severity="MEDIUM"))

    hidden_traits = [
        f"Family Alignment Score: {family_avg}% — " + ("परिवार की अपेक्षाओं के साथ तुलना का दबाव महसूस होता है" if family_avg < 62 else "सहायक पारिवारिक वातावरण आत्मविश्वास बढ़ाता है"),
        f"Execution Gap: {gap}% ({idea_gen}% Start → {task_comp_rate}% Completion)",
        f"Skill-Interest Readiness: {skill_avg}% | Decision Ownership: {risk_avg}%"
    ]

    red_flags = [
        RedFlagItem(severity="HIGH" if gap >= 30 else "MEDIUM", title=f"Execution Funnel Attrition ({gap}% Drop)", description=f"Idea/Start {idea_gen}% से Final Completion {task_comp_rate}% तक गिरावट — बिना daily habit structure के उच्च क्षमता भी औसत परिणाम दे सकती है।"),
        RedFlagItem(severity="HIGH" if skill_avg < 55 or family_avg < 55 else "MEDIUM", title="Skill-Reality & Family Pressure Check", description=f"Career Skill Readiness {skill_avg}% और Family Alignment {family_avg}% — सही मार्गदर्शन से तनाव समाप्त होकर दिशा स्पष्ट होगी।")
    ]

    mindset_shifts = [
        MindsetShift(avoid_quote="Interest नहीं है इसलिए नहीं करूँगा", adopt_quote="काम खत्म करना है — discipline के बाद result और interest दोनों आएंगे"),
        MindsetShift(avoid_quote="मैं stuck हूँ, छोड़ देता हूँ", adopt_quote="मैं 3 अलग तरीके और structured steps try करूँगा"),
        MindsetShift(avoid_quote="बाद में या कल से शुरू करूँगा", adopt_quote="आज 45 मिनट बिना मोबाइल के अभी पूरा करता हूँ"),
    ]

    action_plan = [
        ActionPlanItem(frequency="DAILY", focus_area="45-Min Deep Work Block", action_steps="फोन दूसरे कमरे में रखकर बिना किसी रुकावट के 1 कठिन विषय/समस्या पर 45 min ध्यान।", purpose="Build Consistency"),
        ActionPlanItem(frequency="DAILY", focus_area="Nightly Completion Audit", action_steps='"आज जो काम शुरू किया, क्या उसे 100% पूरा किया?" — सोने से पहले 5 min समीक्षा।', purpose="Finisher Identity"),
        ActionPlanItem(frequency="WEEKLY", focus_area=f"{top_career_label} Skill Sprint", action_steps=f"सप्ताह में 2 घंटे {top_career_label} से जुड़े वास्तविक प्रोजेक्ट या प्रश्नों का अभ्यास।", purpose="Close Skill Gap"),
        ActionPlanItem(frequency="WEEKLY", focus_area="Open Parent-Student Dialogue", action_steps="अंकों की तुलना के बजाय प्रयास, मानसिक शांति और अगले 30 दिनों के लक्ष्य पर 15 min चर्चा।", purpose="Emotional Balance"),
    ]

    letter_content = (
        f"प्रिय {first_name} और अभिभावक: संपूर्ण {total_questions}-प्रश्नीय मनोवैज्ञानिक मूल्यांकन के आधार पर "
        f"तार्किक क्षमता {analytical}%, निरंतरता (Consistency) {consistency}%, भावनात्मक संतुलन {emotional_control}%, "
        f"और करियर झुकाव '{top_career_label}' ({skill_avg}% Skill Readiness) प्राप्त हुआ है। "
        + (f"ध्यान देने योग्य मुख्य बिंदु {gap}% का Execution Gap है — अर्थात शुरुआत शानदार है लेकिन अंत तक टिकना बढ़ाना होगा। " if gap >= 25 else "आपकी निरंतरता और समापन क्षमता संतोषजनक है; अब लक्ष्य को और ऊँचा सेट करना है। ")
        + "नियमित दैनिक दिनचर्या से शीर्ष परिणाम निश्चित हैं।"
    )

    student_prof = StudentProfile(
        name=name, student_class=student_class, academic_score=academic_pct_str,
        assessment_type=tier,
        assessment_date=student_info.get("assessment_date", "2026"),
        report_id=student_info.get("report_id", ""),
        role_badge="Junior & Senior College" if tier == "college" else "Student Diagnostic (Grades 7-12)",
        organization_name=student_info.get("school_name", ""),
        cover_subtitle="College Readiness, Stream & Career Pathway Dossier" if tier == "college" else "Students Personality, Behaviour & Career Analysis",
        cover_theme="navy",
        father_name=student_info.get("father_name", ""), father_occupation=father_occ,
        father_qualification=student_info.get("father_qualification", ""),
        mother_name=student_info.get("mother_name", ""), mother_occupation=mother_occ,
        mother_qualification=student_info.get("mother_qualification", "")
    )

    tier_title_tag = {
        "college": "College Readiness & Career Map",
        "business": "Executive Leadership & Risk Map",
    }.get(tier, "Cognitive & Career Map")

    report = EvaluationReport(
        student=student_prof,
        potential_rating=potential_rating,
        consistency_risk=consistency_risk,
        header_tagline=tagline,
        learning_style=f"{total_questions}-Point {tier_title_tag} ({top_career_label})",
        behaviour_pattern=f"Start {idea_gen}% → Completion {task_comp_rate}% · {consistency_risk}",
        personality_title=f"{top_career_label} Profile — {potential_rating}",
        personality_desc_hindi=personality_desc_hindi,
        personality_quote="दिमाग और क्षमता के साथ-साथ काम को अंत तक पूरा करने की आदत ही असली सफलता तय करती है।",
        performance=PerformanceSnapshot(
            analytical_thinking=analytical, creativity=creativity,
            consistency=consistency, discipline=discipline,
            leadership_potential=leadership, emotional_control=emotional_control
        ),
        behaviour=BehaviourSnapshot(
            start_enthusiasm=start_enthusiasm, task_completion=task_completion,
            planning_strength=planning_strength, mid_task_follow_through=mid_task,
            self_correction=self_correction, conflict_handling=conflict_handling
        ),
        hidden_traits=hidden_traits,
        communication_style=[
            f"Decision Style Score: {risk_avg}% | Conflict Resolution: {conflict_handling}%",
            f"Self-Correction Readiness: {self_correction}%",
            f"Family Communication Alignment: {family_avg}%"
        ],
        internal_dialogue="जब मेरा प्लान और दैनिक अनुशासन स्पष्ट होता है तो मैं किसी भी लक्ष्य को पा सकता हूँ",
        strengths=strengths,
        risks=risks,
        execution_funnel=ExecutionFunnel(
            idea_generation=idea_gen, planning_strategy=plan_strat,
            initial_execution=init_exec, mid_task_follow_through=mid_follow,
            task_completion_rate=task_comp_rate
        ),
        execution_quote=f"Ideation {idea_gen}% → Completion {task_comp_rate}% (Execution Gap: {gap}%).",
        red_flags=red_flags,
        mindset_shifts=mindset_shifts,
        career_inclination_summary=career_summary,
        best_fit_careers=best_fit[:6],
        not_suitable_careers=["Misaligned repetitive roles without analytical/creative ownership", "Career paths chosen purely under social comparison"],
        action_plan=action_plan,
        final_verdict_quote=f"Quantified clarity across all {total_questions} behavioral dimensions eliminates guesswork in career & execution strategy.",
        if_no_improvement=[f"Execution gap ({gap}%) बोर्ड और प्रतियोगी परीक्षाओं में तनाव बढ़ा सकता है", "बिना दैनिक अनुशासन के क्षमता का पूरा उपयोग नहीं हो पाएगा"],
        if_corrected_now=[f"{top_career_label} में Top 5–10% प्रदर्शन संभव", "स्पष्ट करियर दिशा व आत्मविश्वास"],
        personal_letter_student_name=first_name,
        personal_letter_content=letter_content,
        personal_letter_signoff="शुरुआत strong करो — और इस बार Finish भी करो।"
    )

    summary = {
        "answered_count": answered_count,
        "total_questions": total_questions,
        "top_career": top_career_label,
        "career_fit": [c.dict() for c in best_fit[:6]],
        "section_scores": section_breakdown,
        "scores": {
            "academic": analytical,
            "consistency": consistency,
            "idea": idea_gen,
            "completion": task_comp_rate,
            "gap": gap,
            "risk": consistency_risk
        }
    }
    return report, summary


def _build_business_report(
    name, first_name, student_class, academic_pct_str, academic_input_num,
    student_info, father_occ, mother_occ,
    has_full_answers, answered_count, total_questions,
    domain_scores, section_breakdown, sector_scores, selected_opts,
    idea_vals, comp_vals, fb
) -> Tuple[EvaluationReport, Dict[str, Any]]:
    """
    Universal 75-Question Business, Job & Executive Career Diagnostic Evaluator
    matched directly to the 6 sections of the Dodia Academy Executive Google Form.
    """
    def _opt_raw(qid: str, default: str = "") -> str:
        o = selected_opts.get(qid)
        if not o:
            return default
        return str(o.get("raw_value") or o.get("text") or default).strip()

    situation = _opt_raw("b1", "Business Owner / Working Professional")
    current_sector = _opt_raw("b2", student_info.get("company_name") or father_occ or "Independent / Corporate")
    experience = _opt_raw("b5", "3-7 years")
    city_tier = _opt_raw("b6", student_info.get("city") or "Metro / Growth Hub")
    turnover = _opt_raw("b7", "Pre-revenue / Salaried")
    team_size = _opt_raw("b8", "1-5 members")
    goal_3yr = _opt_raw("b9", "Scale income & build structured independence")
    challenge = _opt_raw("b10", "Time & execution consistency")

    sit_low = situation.lower()
    if "already run" in sit_low or "business" in sit_low and "no business" not in sit_low and "switching" not in sit_low:
        role_badge = "Business Owner & Entrepreneur"
        cover_subtitle = "Business Health, Cashflow & Strategic Expansion Dossier"
        cover_theme = "emerald"
        track_mode = "owner"
    elif "switching" in sit_low or "transition" in sit_low or "job" in sit_low:
        role_badge = "Working Professional / Pivot"
        cover_subtitle = "Career Acceleration, Risk & Transition Strategy Dossier"
        cover_theme = "emerald"
        track_mode = "professional"
    else:
        role_badge = "Aspiring Founder & Executive"
        cover_subtitle = "Universal Career, Entrepreneurship & Readiness Dossier"
        cover_theme = "emerald"
        track_mode = "aspiring"

    if has_full_answers:
        health_avg = _domain_avg(domain_scores, "business_health", 64)
        pers_avg = _domain_avg(domain_scores, "personality_risk", 68)
        work_avg = _domain_avg(domain_scores, "work_style", 66)
        res_avg = _domain_avg(domain_scores, "resources", 62)

        analytical = _clamp(0.42 * health_avg + 0.38 * pers_avg + 0.20 * res_avg)
        consistency = _clamp(0.55 * health_avg + 0.45 * work_avg)
        discipline = _clamp(0.60 * health_avg + 0.40 * work_avg)
        leadership = _clamp(0.55 * pers_avg + 0.45 * res_avg)
        creativity = _clamp(0.65 * pers_avg + 0.35 * work_avg)
        emotional_control = _clamp(0.50 * pers_avg + 0.50 * health_avg)

        start_enthusiasm = _clamp(sum(idea_vals) / len(idea_vals)) if idea_vals else _clamp(pers_avg + 10)
        task_completion = _clamp(sum(comp_vals) / len(comp_vals)) if comp_vals else consistency
        planning_strength = _clamp(0.55 * health_avg + 0.45 * analytical)
        mid_task = _clamp(0.60 * task_completion + 0.40 * discipline)
        self_correction = _clamp(0.55 * pers_avg + 0.45 * res_avg)
        conflict_handling = _clamp(0.55 * emotional_control + 0.45 * leadership)

        idea_gen = _clamp(max(start_enthusiasm, 58))
        task_comp_rate = task_completion
        plan_strat = planning_strength
        init_exec = _clamp(0.55 * idea_gen + 0.45 * task_comp_rate)
        mid_follow = mid_task
    else:
        health_avg = 64
        pers_avg = 72
        work_avg = 68
        res_avg = 62
        analytical = _clamp(fb.get("academic", academic_input_num or 76))
        consistency = _clamp(fb.get("consistency", 56))
        idea_gen = _clamp(fb.get("idea", 86))
        task_comp_rate = _clamp(fb.get("completion", 48))
        discipline = _clamp(consistency * 0.95)
        leadership = _clamp(0.6 * idea_gen + 0.4 * analytical)
        creativity = _clamp(0.7 * idea_gen + 20)
        emotional_control = _clamp(0.5 * consistency + 38)
        start_enthusiasm = idea_gen
        task_completion = task_comp_rate
        planning_strength = _clamp(analytical * 0.9)
        mid_task = task_comp_rate
        self_correction = 66
        conflict_handling = 60
        plan_strat = planning_strength
        init_exec = _clamp((idea_gen + task_comp_rate) / 2)
        mid_follow = mid_task

    gap = max(idea_gen - task_comp_rate, 0)
    if consistency < 55:
        consistency_risk = "HIGH RISK"
        potential_rating = "High Entrepreneurial Drive (Systemization Gap)"
        tagline = f"Strong strategic appetite ({analytical}%), but a {gap}% Execution Gap & {consistency}% operational discipline leaks profit & career momentum."
        personality_desc_hindi = f"व्यावसायिक और तार्किक समझ ({analytical}%) मजबूत है — लेकिन दैनिक सिस्टम, कैशफ़्लो अनुशासन ({consistency}%) और फॉलो-थ्रू पर नियंत्रण जरूरी है।"
    elif consistency < 75:
        consistency_risk = "MODERATE"
        potential_rating = "Growth-Ready Executive / Operator"
        tagline = f"Solid decision capability ({analytical}%) with developing process discipline ({consistency}%). Tightening delegation and KPIs unlocks scale."
        personality_desc_hindi = f"निर्णय क्षमता ({analytical}%) और अनुभव अच्छा है — स्पष्ट KPIs व सिस्टम जोड़ने से आय और स्थिरता तेजी से बढ़ेगी।"
    else:
        consistency_risk = "SCALABLE EXECUTION"
        potential_rating = "Institutional-Grade Operator & Leader"
        tagline = f"High strategic clarity ({analytical}%) reinforced by {consistency}% process rigor — ready for multi-city scale or senior leadership."
        personality_desc_hindi = "अत्यंत संतुलित व्यावसायिक अनुशासन और दूरदर्शिता — अब बड़े विस्तार या उच्च नेतृत्व भूमिका का सही समय है।"

    # Score all 8 Google Form D-section sectors -> produce Top 6 Fit Pathways (min 5!)
    sector_playbooks = {
        "Trading & Retail": ("Trading, Distribution & Specialty Retail", "B2B/D2C wholesale distribution, high-turn inventory & omnichannel supply"),
        "Manufacturing & Processing": ("Manufacturing, FMCG & Contract Processing", "Unit economics, value-added processing & repeat industrial contracts"),
        "Professional & Business Services": ("Consulting, Legal, HR & B2B Agencies", "Low-capex high-margin retainer advisory & corporate service delivery"),
        "Technology & Digital": ("SaaS, AI Automation, E-Commerce & Tech Leadership", "Scalable digital workflows, product management & IT systems"),
        "Food, Hospitality & Experiences": ("F&B Brands, Cloud Kitchens & Experience Franchises", "Unit-level economics, customer loyalty & branded hospitality"),
        "Education & Training": ("EdTech, Skill Academies & Corporate Coaching", "High-trust intellectual property, cohort delivery & mentorship scale"),
        "Finance & Advisory": ("Wealth Advisory, FinTech, CA/CFA Practice & Credit", "Risk-managed compounding, institutional finance & B2B CFO advisory"),
        "Agri, Rural & Green Business": ("Agri-Supply Chain, Solar, EV & Green Logistics", "Regional procurement arbitrage, clean energy & essential commodities"),
    }

    computed_sectors: List[Tuple[str, int]] = []
    for sec_name in sector_playbooks.keys():
        vals = sector_scores.get(sec_name, [])
        if vals:
            base = round(sum(vals) / len(vals))
            adjusted = _clamp(0.75 * base + 0.15 * res_avg + 0.10 * pers_avg)
        else:
            # Sensible differentiation when questions skipped
            seed_bias = {"Finance & Advisory": 74, "Professional & Business Services": 72, "Technology & Digital": 70, "Trading & Retail": 66}.get(sec_name, 58)
            adjusted = _clamp(0.55 * seed_bias + 0.25 * analytical + 0.20 * res_avg)
        computed_sectors.append((sec_name, adjusted))
    computed_sectors.sort(key=lambda x: x[1], reverse=True)

    best_fit: List[CareerFitItem] = []
    for idx_s, (s_name, s_pct) in enumerate(computed_sectors[:6]):
        title_s, sub_s = sector_playbooks[s_name]
        fit = "HIGH FIT" if (idx_s < 2 or s_pct >= 76) else ("GOOD FIT" if s_pct >= 62 else "MODERATE FIT")
        best_fit.append(CareerFitItem(
            title=f"{title_s} ({s_pct}%)",
            subtext=sub_s,
            fit_level=fit
        ))

    top_sector_name, top_sector_pct = computed_sectors[0]
    not_suitable = [
        f"{s_name} ({s_pct}% match — lower natural alignment with your risk/capital profile)"
        for s_name, s_pct in computed_sectors[-2:]
    ]
    career_summary = f"Top Aligned Arena: {top_sector_name} ({top_sector_pct}%) · Resource & Capital Readiness: {res_avg}% · Situation: {situation[:60]}"

    # Extract specific diagnostic insights from b13, b14, b16, b17, b60
    def _opt_score(qid: str, default: int = 60) -> int:
        o = selected_opts.get(qid)
        return int(o.get("score", default)) if o else default

    fin_clarity = _opt_score("b13", health_avg)
    delegation = _opt_score("b14", health_avg)
    stress_ctrl = _opt_score("b16", health_avg)
    processes = _opt_score("b17", health_avg)

    strengths: List[StrengthItem] = [
        StrengthItem(code="S-01", title=f"Primary Arena Resonance: {top_sector_name} ({top_sector_pct}%)", description=f"Across 24 multi-sector evaluation prompts, highest natural affinity and ROI clarity emerged in {top_sector_name}.", tag="TOP ARENA"),
        StrengthItem(code="S-02", title=f"Entrepreneurial & Career Initiative ({idea_gen}%)", description=f"Strong clarity on your 3-year direction ('{goal_3yr}') with proactive willingness to build value.", tag="KEY STRENGTH"),
        StrengthItem(code="S-03", title=f"Strategic & Risk Composure ({pers_avg}%)", description="Capable of weighing calculated commercial, career, and market risk without analysis paralysis.", tag="RARE TRAIT" if pers_avg >= 70 else "KEY STRENGTH"),
        StrengthItem(code="S-04", title=f"Financial & Cashflow Literacy ({fin_clarity}%)", description="Maintains visibility over income, margins, and unit economics rather than operating blindly." if fin_clarity >= 65 else "Recognizes the critical need for structured P&L and cashflow tracking to unlock next growth tier.", tag="KEY STRENGTH"),
        StrengthItem(code="S-05", title=f"Resource & Runway Foundation ({res_avg}%)", description=f"Aligned capital buffer, time commitment, and domain experience ({experience}) for {city_tier}.", tag="KEY STRENGTH"),
        StrengthItem(code="S-06", title=f"Leadership & Ownership Index ({leadership}%)", description="Natural inclination toward decision autonomy and accountable execution.", tag="LEADERSHIP"),
    ]

    risks: List[RiskItem] = []
    if delegation < 62:
        risks.append(RiskItem(code="R-01", title=f"Founder / Individual Bottleneck ({delegation}% Delegation)", description="Work or operations stall if you step away for 7 days — lack of SOPs caps income to personal hours.", severity="HIGH RISK"))
    if gap >= 22 or consistency < 60:
        risks.append(RiskItem(code="R-02", title=f"Strategy-to-Execution Leakage ({gap}% Gap)", description=f"Idea enthusiasm ({idea_gen}%) vs sustained completion ({task_comp_rate}%) slows milestone closure on '{challenge}'.", severity="HIGH RISK" if gap >= 30 else "MEDIUM-HIGH"))
    if processes < 62:
        risks.append(RiskItem(code="R-03", title=f"Informal Systems & KPI Discipline ({processes}%)", description="Decisions rely more on intuition/firefighting than repeatable SOPs, CRM tracking, and weekly review cadences.", severity="MEDIUM-HIGH"))
    if stress_ctrl < 58 or emotional_control < 60:
        risks.append(RiskItem(code="R-04", title=f"Cashflow & Pressure Burnout Exposure ({stress_ctrl}%)", description="Income unpredictability and unresolved bottlenecks create mental fatigue that clouds strategic judgment.", severity="HIGH RISK" if stress_ctrl < 50 else "MEDIUM-HIGH"))
    if res_avg < 58:
        risks.append(RiskItem(code="R-05", title=f"Capital / Runway Cushion Warning ({res_avg}%)", description="Expansion or job-switch moves need a strict 6–12 month runway buffer and staged validation before fixed capex.", severity="MEDIUM-HIGH"))
    supplemental_biz_risks = [
        ("Competitive Differentiation & Moat Erosion", "Avoid competing solely on price or personal hours; document 2 defensible value pillars and recurring retainers."),
        ("Monthly Financial Forecasting Cadence", "Pair daily operations with a fixed 1st-of-month rolling 90-day cashflow & pipeline conversion forecast."),
        ("Decision Fatigue Across Parallel Priorities", "Limit quarterly strategic initiatives to a maximum of 2 core KPIs so execution velocity stays high."),
    ]
    for s_title, s_desc in supplemental_biz_risks:
        if len(risks) >= 4:
            break
        risks.append(RiskItem(code=f"R-0{len(risks) + 1}", title=s_title, description=s_desc, severity="MEDIUM"))
    for idx_r, r_item in enumerate(risks):
        r_item.code = f"R-0{idx_r + 1}"

    red_flags = [
        RedFlagItem(
            severity="HIGH" if (gap >= 28 or delegation < 55) else "MEDIUM",
            title=f"Execution & Bottleneck Risk ({gap}% Funnel Drop | {delegation}% Independence)",
            description=f"Reported primary challenge: '{challenge}'. Without weekly SOP & delegation checkpoints, effort stays linear while stress compounds."
        ),
        RedFlagItem(
            severity="HIGH" if res_avg < 55 or fin_clarity < 55 else "MEDIUM",
            title=f"Unit Economics & Resource Guardrail ({res_avg}% Runway)",
            description=f"Segment ({current_sector}) in {city_tier} demands tight working-capital discipline before committing overhead."
        ),
    ]

    mindset_shifts = [
        MindsetShift(avoid_quote="I have to supervise every tiny detail myself", adopt_quote="Build a 1-page SOP so my team/system executes without me"),
        MindsetShift(avoid_quote="Chasing every new opportunity or role simultaneously", adopt_quote=f"Compound 90 days exclusively inside {top_sector_name} ({top_sector_pct}%)"),
        MindsetShift(avoid_quote="Deciding purely on gut feeling during stress", adopt_quote="Weekly P&L, cashflow runway & pipeline scorecard review"),
    ]

    action_plan = [
        ActionPlanItem(frequency="DAILY", focus_area="90-Min High-ROI Deep Work", action_steps=f"Dedicate first 90 mins exclusively to revenue, pipeline, or skill-building inside {top_sector_name} before reactive messages.", purpose="Protect Leverage"),
        ActionPlanItem(frequency="DAILY", focus_area="Financial & Cashflow Pulse", action_steps="Log daily cash inflow/outflow, receivables, or high-value deliverable progress in one master tracker.", purpose="Profit Clarity"),
        ActionPlanItem(frequency="WEEKLY", focus_area="Bottleneck & Delegation Audit", action_steps=f"Document 1 repeating task tied to '{challenge}' into a checklist/SOP and delegate or automate it.", purpose="Break Bottleneck"),
        ActionPlanItem(frequency="WEEKLY", focus_area="3-Year Goal & Career Review", action_steps=f"Every Sunday check 3-year target ('{goal_3yr}') against actual weekly conversion numbers and top-sector moves.", purpose="Long-Term Alignment"),
    ]

    letter_content = (
        f"Dear {first_name}: Your 75-point Universal Diagnostic maps a clear profile under '{role_badge}' "
        f"with {analytical}% Strategic Clarity, {leadership}% Leadership Ownership, and top natural alignment in "
        f"'{top_sector_name}' ({top_sector_pct}%). Your stated 3-year priority — '{goal_3yr}' — is directly achievable "
        f"provided we close the {gap}% Strategy-to-Execution Gap and address '{challenge}' via measurable weekly KPIs."
    )

    org_display = student_info.get("company_name") or student_info.get("school_name") or current_sector
    role_subtitle = student_class if student_class and student_class != "Business Executive" else f"{role_badge} · {current_sector}"

    student_prof = StudentProfile(
        name=name,
        student_class=role_subtitle,
        academic_score=f"{analytical}%",
        assessment_type="business",
        assessment_date=student_info.get("assessment_date", "2026"),
        report_id=student_info.get("report_id", ""),
        role_badge=role_badge,
        organization_name=org_display,
        cover_subtitle=cover_subtitle,
        cover_theme=cover_theme,
        father_name=student_info.get("city", city_tier),
        father_occupation=f"{current_sector} ({turnover})",
        father_qualification=experience,
        mother_name="",
        mother_occupation=goal_3yr,
        mother_qualification=challenge,
    )

    report = EvaluationReport(
        student=student_prof,
        potential_rating=potential_rating,
        consistency_risk=consistency_risk,
        header_tagline=tagline,
        learning_style=f"{role_badge} · Work Style {work_avg}% · {city_tier}",
        behaviour_pattern=f"Initiative {idea_gen}% → Closure {task_comp_rate}% · {consistency_risk}",
        personality_title=f"{top_sector_name} Specialist ({top_sector_pct}%) — {potential_rating}",
        personality_desc_hindi=personality_desc_hindi,
        personality_quote="बड़ी सफलता सिर्फ आइडिया से नहीं, बल्कि अनुशासित सिस्टम, कैशफ़्लो कंट्रोल और सही सेक्टर चुनाव से बनती है।",
        performance=PerformanceSnapshot(
            analytical_thinking=analytical,
            creativity=creativity,
            consistency=consistency,
            discipline=discipline,
            leadership_potential=leadership,
            emotional_control=emotional_control,
        ),
        behaviour=BehaviourSnapshot(
            start_enthusiasm=start_enthusiasm,
            task_completion=task_completion,
            planning_strength=planning_strength,
            mid_task_follow_through=mid_task,
            self_correction=self_correction,
            conflict_handling=conflict_handling,
        ),
        hidden_traits=[
            f"Current Situation: {situation} | Segment: {current_sector}",
            f"Runway & Resource Index: {res_avg}% | Scale Tier: {turnover} ({team_size})",
            f"Delegation Independence: {delegation}% | Execution Gap: {gap}%",
        ],
        communication_style=[
            f"3-Year Anchor: {goal_3yr}",
            f"Primary Challenge Flagged: {challenge}",
            f"Conflict & Negotiation Composure: {conflict_handling}% | Self-Correction: {self_correction}%",
        ],
        internal_dialogue="मेरा समय, पूँजी और ऊर्जा केवल उच्च-ROI और सिस्टमेटिक विकास पर लगनी चाहिए।",
        strengths=strengths[:6],
        risks=risks[:5],
        execution_funnel=ExecutionFunnel(
            idea_generation=idea_gen,
            planning_strategy=plan_strat,
            initial_execution=init_exec,
            mid_task_follow_through=mid_follow,
            task_completion_rate=task_comp_rate,
        ),
        execution_quote=f"Strategy Initiative {idea_gen}% → Consistent Follow-Through {task_comp_rate}% (Gap: {gap}%).",
        red_flags=red_flags,
        mindset_shifts=mindset_shifts,
        career_inclination_summary=career_summary,
        best_fit_careers=best_fit[:6],
        not_suitable_careers=not_suitable,
        action_plan=action_plan,
        final_verdict_quote=f"75-Dimension Executive Clarity locks your highest-ROI arena in {top_sector_name} ({top_sector_pct}%) with concrete system fixes.",
        if_no_improvement=[
            f"Working hours & stress rise while '{challenge}' remains unresolved",
            f"Execution gap ({gap}%) leaks compounding profit and career leverage",
        ],
        if_corrected_now=[
            f"Focused scale inside {top_sector_name} ({top_sector_pct}% fit) aligned with '{goal_3yr}'",
            "System-driven income & leadership freedom with predictable margins",
        ],
        personal_letter_student_name=first_name,
        personal_letter_content=letter_content,
        personal_letter_signoff="Clarity without execution is potential wasted — execute your 90-day system cleanly.",
    )

    summary = {
        "answered_count": answered_count,
        "total_questions": total_questions,
        "top_career": top_sector_name,
        "role_badge": role_badge,
        "career_fit": [c.dict() for c in best_fit[:6]],
        "section_scores": section_breakdown,
        "scores": {
            "academic": analytical,
            "consistency": consistency,
            "idea": idea_gen,
            "completion": task_comp_rate,
            "gap": gap,
            "risk": consistency_risk,
        },
    }
    return report, summary
