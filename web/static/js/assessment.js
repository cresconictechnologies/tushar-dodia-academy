/**
 * Dodia Academy — Full 75 (Senior) & 79 (Junior) Psychometric Assessment Engine
 * Paginates questions cleanly into steps of 5–10 questions per page (10 per page,
 * final page 5 for Senior / 9 for Junior) with zero section label distraction,
 * auto-saved local progress, and multi-dimensional backend scoring.
 */

document.addEventListener("DOMContentLoaded", () => {
  const quizContainer = document.getElementById("quizSimulator");
  if (!quizContainer) return;

  const DRAFT_KEY = "dodia_assessment_draft_v3";
  const PAGE_SIZE = 10;
  const ALL_TIERS = ["swot5", "junior", "senior", "college", "business"];
  const TIER_LABELS = {
    swot5: "Quick 5-Q SWOT Snapshot (10% Preview)",
    junior: "Junior Psychometric Assessment",
    senior: "Senior Psychometric Assessment",
    college: "Junior & Senior College Diagnostic",
    business: "Executive & Business Mindset Assessment",
  };
  const DEFAULT_TIERS = { swot5: null, senior: null, junior: null, college: null, business: null };

  const isAdmin = Boolean(window.DODIA_IS_ADMIN);
  const stuAcctType = (window.DODIA_STUDENT && window.DODIA_STUDENT.account_type) ? window.DODIA_STUDENT.account_type : "";
  const stuAssignedTier = (window.DODIA_STUDENT && window.DODIA_STUDENT.student_tier) ? window.DODIA_STUDENT.student_tier : "";
  const isBizAccount = !isAdmin && stuAcctType === "business";
  const ALLOWED_TIERS = isAdmin
    ? ["swot5", "junior", "senior", "college", "business"]
    : (isBizAccount ? ["business"] : (window.DODIA_STUDENT ? (stuAssignedTier ? [stuAssignedTier] : []) : []));

  let bank = { ...DEFAULT_TIERS };
  let isBankLoading = false;
  let bankLoadPromise = null;
  let activeTier = isBizAccount ? "business" : (stuAssignedTier || "senior");
  let draftState = loadDraft();
  let currentPage = 0;

  if (ALL_TIERS.includes(draftState.activeTier) && (!ALLOWED_TIERS.length || ALLOWED_TIERS.includes(draftState.activeTier))) {
    activeTier = draftState.activeTier;
  }

  const params = new URLSearchParams(window.location.search);
  const queryTier = params.get("tier");
  if (queryTier && ALL_TIERS.includes(queryTier) && (!ALLOWED_TIERS.length || ALLOWED_TIERS.includes(queryTier))) {
    activeTier = queryTier;
  }

  const tierButtons = {
    swot5: document.getElementById("swot5TierBtn"),
    senior: document.getElementById("seniorTierBtn"),
    junior: document.getElementById("juniorTierBtn"),
    college: document.getElementById("collegeTierBtn"),
    business: document.getElementById("businessTierBtn"),
  };

  function loadDraft() {
    const emptyAnswers = { swot5: {}, senior: {}, junior: {}, college: {}, business: {} };
    const emptyPages = { swot5: 0, senior: 0, junior: 0, college: 0, business: 0 };
    try {
      const raw = localStorage.getItem(DRAFT_KEY);
      if (raw) {
        const parsed = JSON.parse(raw);
        return {
          activeTier: parsed.activeTier || "swot5",
          answers: { ...emptyAnswers, ...(parsed.answers || {}) },
          pages: { ...emptyPages, ...(parsed.pages || {}) },
        };
      }
    } catch (_) {}
    return { activeTier: "swot5", answers: emptyAnswers, pages: emptyPages };
  }

  function saveDraft() {
    try {
      draftState.activeTier = activeTier;
      if (!draftState.pages) draftState.pages = { swot5: 0, senior: 0, junior: 0, college: 0, business: 0 };
      draftState.pages[activeTier] = currentPage;
      localStorage.setItem(DRAFT_KEY, JSON.stringify(draftState));
    } catch (_) {}
  }

  function esc(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function trQ(str) {
    return window.DodiaI18n ? window.DodiaI18n.tq(str) : str;
  }

  function trUi(enStr) {
    return window.DodiaI18n ? window.DodiaI18n.t(enStr) : enStr;
  }

  function getTierData() {
    return bank[activeTier] || { questions: [], total_questions: 0 };
  }

  function getAnswers() {
    return draftState.answers[activeTier] || {};
  }

  function isAnswered(val) {
    return val !== undefined && val !== null && val !== "";
  }

  function setAnswer(questionId, optIndex) {
    if (!draftState.answers[activeTier]) draftState.answers[activeTier] = {};
    draftState.answers[activeTier][questionId] = optIndex;
    saveDraft();
  }

  function countAnswered() {
    const qs = getTierData().questions || [];
    const ans = getAnswers();
    let count = 0;
    for (const q of qs) {
      if (isAnswered(ans[q.id])) count += 1;
    }
    return count;
  }

  function syncTierButtons() {
    const activeStyle = {
      background: "var(--royal-blue)",
      color: "#ffffff",
      borderColor: "var(--royal-blue)",
      boxShadow: "0 4px 12px rgba(37,99,235,0.25)",
    };
    const idleStyle = {
      background: "#ffffff",
      color: "var(--text-secondary)",
      borderColor: "var(--border-light)",
      boxShadow: "none",
    };
    ALL_TIERS.forEach((tKey) => {
      const btn = tierButtons[tKey];
      if (!btn) return;
      if (tKey === "swot5" && activeTier !== "swot5") {
        Object.assign(btn.style, { background: "#fffbeb", color: "#92400e", borderColor: "#f59e0b", boxShadow: "none" });
      } else {
        Object.assign(btn.style, activeTier === tKey ? activeStyle : idleStyle);
      }
    });
  }

  function renderToolbar(totalQs, answeredCount) {
    const toolbar = document.getElementById("quizToolbar");
    if (!toolbar) return;
    const tierBadge = trUi(TIER_LABELS[activeTier] || "Psychometric Diagnostic");
    const pct = totalQs > 0 ? Math.round((answeredCount / totalQs) * 100) : 0;
    const curLang = window.DodiaI18n ? window.DodiaI18n.getLang() : "en";
    const ansWord = curLang === "hi" ? "उत्तर दिए" : (curLang === "mr" ? "उत्तरे दिली" : "Answered");
    const resetWord = curLang === "hi" ? "रीसेट करें" : (curLang === "mr" ? "रीसेट करा" : "Reset");

    toolbar.innerHTML = `
      <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
        <span style="font-size:0.78rem; font-weight:800; color:var(--royal-navy); background:#eff6ff; padding:4px 10px; border-radius:999px; border:1px solid #bfdbfe;">
          ${esc(tierBadge)}
        </span>
        <span style="font-size:0.78rem; font-weight:700; color:${answeredCount === totalQs && totalQs > 0 ? "#059669" : "#475569"};">
          <i class="fa-solid fa-check-double"></i> ${answeredCount}/${totalQs} ${esc(ansWord)} (${pct}%)
        </span>
      </div>
      <div style="display:flex; align-items:center; gap:8px;">
        <button type="button" id="quizResetDraftBtn" title="Clear saved answers for this level"
          style="border:1px solid #fecaca; background:#fff5f5; color:#b91c1c; font-size:0.75rem; font-weight:700; padding:5px 10px; border-radius:999px; cursor:pointer;">
          <i class="fa-solid fa-rotate-left"></i> ${esc(resetWord)}
        </button>
      </div>
    `;

    const resetBtn = document.getElementById("quizResetDraftBtn");
    if (resetBtn) {
      resetBtn.addEventListener("click", () => {
        if (resetBtn.dataset.armed !== "1") {
          resetBtn.dataset.armed = "1";
          resetBtn.innerHTML = `<i class="fa-solid fa-triangle-exclamation"></i> Confirm Reset?`;
          setTimeout(() => {
            if (resetBtn.isConnected) {
              resetBtn.dataset.armed = "0";
              resetBtn.innerHTML = `<i class="fa-solid fa-rotate-left"></i> Reset`;
            }
          }, 3000);
          return;
        }
        draftState.answers[activeTier] = {};
        currentPage = 0;
        saveDraft();
        renderPage();
      });
    }
  }

  function renderValidationNotice(msg) {
    let notice = document.getElementById("quizInlineNotice");
    if (!notice) {
      notice = document.createElement("div");
      notice.id = "quizInlineNotice";
      const actionRow = quizContainer.querySelector(".quiz-action-row");
      if (actionRow) quizContainer.insertBefore(notice, actionRow);
    }
    if (!msg) {
      notice.style.display = "none";
      notice.textContent = "";
      return;
    }
    notice.style.cssText =
      "display:block; margin-bottom:14px; padding:10px 14px; border-radius:8px; background:#fef2f2; border:1px solid #fecaca; color:#b91c1c; font-size:0.85rem; font-weight:700;";
    notice.textContent = msg;
  }

  function renderPage() {
    if (!document.getElementById("quizTitle") || !document.getElementById("quizOptions")) {
      restoreQuizScaffold();
    }
    syncTierButtons();
    if (!getTierData().questions?.length) {
      const fallbackTier = ALLOWED_TIERS.find((t) => bank[t]?.questions?.length);
      if (fallbackTier) {
        activeTier = fallbackTier;
        saveDraft();
        syncTierButtons();
      }
    }
    const { questions = [] } = getTierData();
    const categoryEl = document.getElementById("quizCategory");
    const stepEl = document.getElementById("quizStepLabel");
    const fillEl = document.getElementById("quizProgressFill");
    const titleEl = document.getElementById("quizTitle");
    const optionsGroup = document.getElementById("quizOptions");
    const prevBtn = document.getElementById("quizPrevBtn");
    const nextBtn = document.getElementById("quizNextBtn");

    if (!questions.length) {
      if (isBankLoading) {
        if (titleEl) titleEl.textContent = "Loading Psychometric Question Bank...";
        return;
      }
      if (titleEl) titleEl.textContent = "Unable to load question bank. Please refresh the page.";
      return;
    }

    const totalPages = Math.ceil(questions.length / PAGE_SIZE);
    if (currentPage < 0) currentPage = 0;
    if (currentPage >= totalPages) currentPage = totalPages - 1;

    const startIdx = currentPage * PAGE_SIZE;
    const endIdx = Math.min(startIdx + PAGE_SIZE, questions.length);
    const pageQuestions = questions.slice(startIdx, endIdx);

    const answeredCount = countAnswered();
    const pct = Math.max(4, Math.round((answeredCount / questions.length) * 100));
    const tierHeading = trUi(TIER_LABELS[activeTier] || "Psychometric Assessment");
    const curLang = window.DodiaI18n ? window.DodiaI18n.getLang() : "en";

    renderToolbar(questions.length, answeredCount);
    renderValidationNotice("");

    if (categoryEl) categoryEl.textContent = tierHeading;
    if (stepEl) {
      stepEl.textContent = curLang === "hi"
        ? `भाग ${currentPage + 1}/${totalPages} · प्रश्न ${startIdx + 1}–${endIdx} (${questions.length} में से)`
        : (curLang === "mr"
          ? `भाग ${currentPage + 1}/${totalPages} · प्रश्न ${startIdx + 1}–${endIdx} (${questions.length} पैकी)`
          : `Part ${currentPage + 1} of ${totalPages} · Questions ${startIdx + 1}–${endIdx} of ${questions.length}`);
    }
    if (fillEl) fillEl.style.width = `${pct}%`;
    if (titleEl) {
      titleEl.textContent = curLang === "hi"
        ? `प्रश्न ${startIdx + 1} से ${endIdx} (चरण ${currentPage + 1}/${totalPages})`
        : (curLang === "mr"
          ? `प्रश्न ${startIdx + 1} ते ${endIdx} (टप्पा ${currentPage + 1}/${totalPages})`
          : `Questions ${startIdx + 1} to ${endIdx} (Step ${currentPage + 1} of ${totalPages})`);
    }

    const ans = getAnswers();

    if (optionsGroup) {
      optionsGroup.innerHTML = `<div class="quiz-section-batch"></div>`;
      const batch = optionsGroup.querySelector(".quiz-section-batch");
      pageQuestions.forEach((q) => {
        const picked = ans[q.id];
        const card = document.createElement("div");
        card.className = `quiz-batch-card ${isAnswered(picked) ? "answered" : ""}`;
        card.id = `q-card-${q.id}`;
        card.innerHTML = `
          <div class="quiz-batch-qtitle">
            <span style="display:inline-block; background:#dbeafe; color:#1d4ed8; font-size:0.74rem; padding:2px 8px; border-radius:999px; margin-right:6px;">
              Q${q.number}/${questions.length}
            </span>
            ${esc(trQ(q.question))}
          </div>
          <div class="quiz-batch-options"></div>
        `;
        const optGrid = card.querySelector(".quiz-batch-options");
        q.options.forEach((opt) => {
          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = `quiz-batch-opt ${picked === opt.index ? "selected" : ""}`;
          btn.innerHTML = `
            <span style="font-weight:800; color:var(--royal-blue); min-width:18px;">${esc(opt.letter)}.</span>
            <span>${esc(trQ(opt.label))}</span>
          `;
          btn.addEventListener("click", () => {
            setAnswer(q.id, opt.index);
            card.classList.add("answered");
            card.style.borderColor = "";
            optGrid.querySelectorAll(".quiz-batch-opt").forEach((el) => el.classList.remove("selected"));
            btn.classList.add("selected");
            const updatedCount = countAnswered();
            renderToolbar(questions.length, updatedCount);
            if (fillEl) fillEl.style.width = `${Math.max(4, Math.round((updatedCount / questions.length) * 100))}%`;
            renderValidationNotice("");
          });
          optGrid.appendChild(btn);
        });
        batch.appendChild(card);
      });
    }

    if (prevBtn) {
      prevBtn.style.visibility = currentPage === 0 ? "hidden" : "visible";
      prevBtn.innerHTML = `<i class="fa-solid fa-chevron-left"></i> ${esc(trUi("Previous Step"))}`;
      prevBtn.onclick = () => {
        if (currentPage > 0) {
          currentPage -= 1;
          saveDraft();
          renderPage();
          quizContainer.scrollIntoView({ behavior: "smooth", block: "start" });
        }
      };
    }

    if (nextBtn) {
      const isLastPage = currentPage >= totalPages - 1;
      const finLabel = curLang === "hi"
        ? `परीक्षा पूरी करें व विवरण दर्ज करें`
        : (curLang === "mr"
          ? `चाचणी पूर्ण करा आणि तपशील भरा`
          : `Complete &amp; Enter Student Details`);
      nextBtn.innerHTML = isLastPage
        ? `${finLabel} <i class="fa-solid fa-arrow-right"></i>`
        : `${esc(trUi("Next Step"))} (${currentPage + 2}/${totalPages}) <i class="fa-solid fa-chevron-right"></i>`;
      nextBtn.onclick = () => {
        const curAns = getAnswers();
        const unansweredOnPage = pageQuestions.filter((q) => !isAnswered(curAns[q.id]));
        if (unansweredOnPage.length > 0) {
          unansweredOnPage.forEach((q) => {
            const c = document.getElementById(`q-card-${q.id}`);
            if (c) c.style.borderColor = "#ef4444";
          });
          const firstMissing = document.getElementById(`q-card-${unansweredOnPage[0].id}`);
          if (firstMissing) firstMissing.scrollIntoView({ behavior: "smooth", block: "center" });
          renderValidationNotice(
            `Please answer all questions in this step (${unansweredOnPage.length} remaining, starting at Q${unansweredOnPage[0].number}) before proceeding.`
          );
          return;
        }

        if (!isLastPage) {
          currentPage += 1;
          saveDraft();
          renderPage();
          quizContainer.scrollIntoView({ behavior: "smooth", block: "start" });
        } else {
          validateAndProceed();
        }
      };
    }
  }

  function validateAndProceed() {
    const { questions = [] } = getTierData();
    const ans = getAnswers();
    const missingIdx = questions.findIndex((q) => !isAnswered(ans[q.id]));
    if (missingIdx >= 0) {
      const missingCount = questions.filter((q) => !isAnswered(ans[q.id])).length;
      const missingQ = questions[missingIdx];
      currentPage = Math.floor(missingIdx / PAGE_SIZE);
      saveDraft();
      renderPage();
      renderValidationNotice(
        `${missingCount} question(s) still need an answer before report generation. Jumped to Question ${missingQ.number}.`
      );
      const cardEl = document.getElementById(`q-card-${missingQ.id}`);
      if (cardEl) {
        cardEl.style.borderColor = "#ef4444";
        cardEl.scrollIntoView({ behavior: "smooth", block: "center" });
      }
      return;
    }
    promptCandidateDetails();
  }

  function promptCandidateDetails() {
    const { questions = [] } = getTierData();
    const answeredCount = countAnswered();
    const badgeText = `${TIER_LABELS[activeTier] || activeTier.toUpperCase()} (${answeredCount}/${questions.length} Qs)`;
    const isSwot = activeTier === "swot5";
    const isBiz = activeTier === "business";
    const isCol = activeTier === "college";

    const nameLbl = isBiz ? "Full Name *" : "Student Full Name *";
    const roleLbl = isBiz ? "Current Role / Business Segment *" : (isCol ? "Stream / College Year *" : "Current Class / Grade *");
    const rolePh = isBiz ? "e.g. Founder / Senior Manager" : (isCol ? "e.g. SY B.Com / 12th Science" : (activeTier === "junior" ? "e.g. Class 4th" : "e.g. Class 10th"));
    const orgLbl = isBiz ? "Company / Firm / City *" : (isCol ? "Junior / Senior College Name *" : "School Name *");
    const orgPh = isBiz ? "e.g. Dodia Logistics · Pune" : (isCol ? "e.g. Fergusson College" : "e.g. Delhi Public School");
    const scoreLbl = isBiz ? "Years of Experience / City" : "Last Year % / Grade";
    const scorePh = isBiz ? "e.g. 5 Years · Pune" : "e.g. 88%";
    const phoneLbl = isBiz ? "WhatsApp Number *" : "Parent / Student WhatsApp *";
    const emailLbl = isBiz ? "Business / Work Email" : "Parent / Student Email";

    quizContainer.innerHTML = `
      <div style="text-align:center; padding-bottom: 18px;">
        <span style="display:inline-block; background:#eff6ff; color:#2563eb; padding:5px 14px; border-radius:30px; font-weight:800; font-size:0.8rem; margin-bottom:10px;">
          <i class="fa-solid fa-shield-halved"></i> STEP 2 · ${esc(badgeText)}
        </span>
        <h3 style="font-size:1.45rem; font-weight:800; color:var(--royal-navy); margin-bottom:6px;">${isSwot ? "Reveal Your 10% SWOT Snapshot" : (isBiz ? "Executive &amp; Business Profile" : "Candidate &amp; Family Details")}</h3>
        <p style="font-size:0.9rem; color:var(--text-secondary);">${isSwot ? "Instant online SWOT preview (no downloadable file or PDF)." : `All ${answeredCount} responses recorded. Submit to view your personalized diagnostic report &amp; career/sector matches.`}</p>
      </div>

      <form id="candidateSubmissionForm" style="display:grid; gap:12px;">
        <div style="display:grid; grid-template-columns:1fr 1fr; gap:12px;">
          <div>
            <label style="display:block; font-size:0.8rem; font-weight:700; color:#334155; margin-bottom:4px;">${nameLbl}</label>
            <input type="text" id="candName" required placeholder="${isBiz ? "e.g. Vikramaditya Mehta" : "e.g. Aarav Patel"}" style="width:100%; padding:10px 12px; border:2px solid #e2e8f0; border-radius:8px; font-size:0.92rem;">
          </div>
          <div>
            <label style="display:block; font-size:0.8rem; font-weight:700; color:#334155; margin-bottom:4px;">${roleLbl}</label>
            <input type="text" id="candClass" required placeholder="${rolePh}" style="width:100%; padding:10px 12px; border:2px solid #e2e8f0; border-radius:8px; font-size:0.92rem;">
          </div>
        </div>

        <div style="display:grid; grid-template-columns:1.3fr 0.7fr; gap:12px;">
          <div>
            <label style="display:block; font-size:0.8rem; font-weight:700; color:#334155; margin-bottom:4px;">${orgLbl}</label>
            <input type="text" id="candSchool" required placeholder="${orgPh}" style="width:100%; padding:10px 12px; border:2px solid #e2e8f0; border-radius:8px; font-size:0.92rem;">
          </div>
          <div>
            <label style="display:block; font-size:0.8rem; font-weight:700; color:#334155; margin-bottom:4px;">${scoreLbl}</label>
            <input type="text" id="candLastScore" placeholder="${scorePh}" style="width:100%; padding:10px 12px; border:2px solid #e2e8f0; border-radius:8px; font-size:0.92rem;">
          </div>
        </div>

        <div style="display:${isBiz || isSwot ? "none" : "grid"}; grid-template-columns:1fr 1fr; gap:12px;">
          <div>
            <label style="display:block; font-size:0.8rem; font-weight:700; color:#334155; margin-bottom:4px;">Father's Name</label>
            <input type="text" id="candFatherName" placeholder="e.g. Rajesh Patel" style="width:100%; padding:10px 12px; border:2px solid #e2e8f0; border-radius:8px; font-size:0.92rem;">
          </div>
          <div>
            <label style="display:block; font-size:0.8rem; font-weight:700; color:#334155; margin-bottom:4px;">Father's Occupation</label>
            <input type="text" id="candFatherOcc" placeholder="e.g. Business / Engineer" style="width:100%; padding:10px 12px; border:2px solid #e2e8f0; border-radius:8px; font-size:0.92rem;">
          </div>
        </div>

        <div style="display:${isBiz || isSwot ? "none" : "grid"}; grid-template-columns:1fr 1fr; gap:12px;">
          <div>
            <label style="display:block; font-size:0.8rem; font-weight:700; color:#334155; margin-bottom:4px;">Mother's Name</label>
            <input type="text" id="candMotherName" placeholder="e.g. Sunita Patel" style="width:100%; padding:10px 12px; border:2px solid #e2e8f0; border-radius:8px; font-size:0.92rem;">
          </div>
          <div>
            <label style="display:block; font-size:0.8rem; font-weight:700; color:#334155; margin-bottom:4px;">Mother's Occupation</label>
            <input type="text" id="candMotherOcc" placeholder="e.g. Teacher / Homemaker" style="width:100%; padding:10px 12px; border:2px solid #e2e8f0; border-radius:8px; font-size:0.92rem;">
          </div>
        </div>

        <div style="display:grid; grid-template-columns:1fr 1fr; gap:12px;">
          <div>
            <label style="display:block; font-size:0.8rem; font-weight:700; color:#334155; margin-bottom:4px;">${phoneLbl}</label>
            <input type="tel" id="candPhone" required placeholder="+91 98XXXXXXXX" style="width:100%; padding:10px 12px; border:2px solid #e2e8f0; border-radius:8px; font-size:0.92rem;">
          </div>
          <div>
            <label style="display:block; font-size:0.8rem; font-weight:700; color:#334155; margin-bottom:4px;">${emailLbl}</label>
            <input type="email" id="candEmail" placeholder="${isBiz ? "executive@company.com" : "parent@example.com"}" style="width:100%; padding:10px 12px; border:2px solid #e2e8f0; border-radius:8px; font-size:0.92rem;">
          </div>
        </div>

        <div style="display:flex; gap:10px; margin-top:6px; flex-wrap:wrap;">
          <button type="button" id="backToQuizBtn" class="btn btn-secondary" style="padding:12px 18px; border:none; background:#e2e8f0; color:#334155;">
            <i class="fa-solid fa-chevron-left"></i> Review Answers
          </button>
          <button type="submit" id="submitAssessBtn" class="btn btn-primary" style="flex:1; padding:13px; font-size:0.98rem; justify-content:center;">
            ${isSwot ? "View Free 10% SWOT Insight" : `Generate ${answeredCount}-Question Psychometric Evaluation`} <i class="fa-solid fa-file-shield"></i>
          </button>
        </div>
      </form>
    `;

    const stu = window.DODIA_STUDENT || null;
    if (stu) {
      if (stu.name) document.getElementById("candName").value = stu.name;
      if (isBiz) {
        if (stu.designation) document.getElementById("candClass").value = stu.designation;
        if (stu.company_name) document.getElementById("candSchool").value = stu.company_name;
        if (stu.city) document.getElementById("candLastScore").value = stu.city;
      } else {
        if (stu.student_class) document.getElementById("candClass").value = stu.student_class;
        if (stu.school_name) document.getElementById("candSchool").value = stu.school_name;
      }
      if (stu.phone) document.getElementById("candPhone").value = stu.phone;
      if (stu.email) document.getElementById("candEmail").value = stu.email;
    }

    document.getElementById("backToQuizBtn").addEventListener("click", () => {
      restoreQuizScaffold();
      renderPage();
    });

    document.getElementById("candidateSubmissionForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      const submitBtn = document.getElementById("submitAssessBtn");
      submitBtn.disabled = true;
      submitBtn.innerHTML = `<i class="fa-solid fa-spinner fa-spin"></i> Evaluating ${answeredCount} Responses & Generating Dossier...`;

      const fatherName = document.getElementById("candFatherName").value.trim();
      const motherName = document.getElementById("candMotherName").value.trim();

      const payload = {
        tier: activeTier,
        student_name: document.getElementById("candName").value.trim(),
        student_class: document.getElementById("candClass").value.trim(),
        school_name: document.getElementById("candSchool").value.trim(),
        last_year_score: document.getElementById("candLastScore").value.trim(),
        father_name: fatherName,
        father_occupation: document.getElementById("candFatherOcc").value.trim(),
        mother_name: motherName,
        mother_occupation: document.getElementById("candMotherOcc").value.trim(),
        parent_name: fatherName || motherName || `Parent of ${document.getElementById("candName").value.trim()}`,
        parent_phone: document.getElementById("candPhone").value.trim(),
        parent_email: document.getElementById("candEmail").value.trim(),
        user_answers: { ...getAnswers() },
      };

      try {
        const res = await fetch("/api/submit-assessment", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        if (res.status === 401) {
          window.location.href = `/student/login?next=${encodeURIComponent('/assessment?tier=' + activeTier)}`;
          return;
        }
        const resData = await res.json();
        if (res.ok && resData.success) {
          draftState.answers[activeTier] = {};
          if (!draftState.pages) draftState.pages = { senior: 0, junior: 0 };
          draftState.pages[activeTier] = 0;
          saveDraft();
          showResults(resData, payload);
        } else {
          alert("Error submitting evaluation: " + (resData.detail || "Please try again."));
          submitBtn.disabled = false;
          submitBtn.innerHTML = `Generate ${answeredCount}-Question Psychometric Evaluation <i class="fa-solid fa-file-shield"></i>`;
        }
      } catch (_) {
        alert("Network error connecting to Dodia Academy diagnostic server.");
        submitBtn.disabled = false;
      }
    });
  }

  function restoreQuizScaffold() {
    quizContainer.innerHTML = `
      <div id="quizToolbar" class="quiz-toolbar-row"></div>
      <div class="quiz-step-progress">
        <span id="quizCategory">Senior Psychometric Assessment</span>
        <span id="quizStepLabel">Part 1 of 8</span>
      </div>
      <div class="quiz-progress-bar-bg">
        <div id="quizProgressFill" class="quiz-progress-bar-fill"></div>
      </div>
      <h3 id="quizTitle" class="quiz-question-title">Loading...</h3>
      <div id="quizOptions" class="quiz-options-group"></div>
      <div class="quiz-action-row">
        <button id="quizPrevBtn" class="btn btn-secondary" style="background:#e2e8f0; color:#334155; border:none; padding:10px 20px;">
          <i class="fa-solid fa-chevron-left"></i> Previous Step
        </button>
        <button id="quizNextBtn" class="btn btn-primary" style="padding:10px 24px;">
          Next Step <i class="fa-solid fa-chevron-right"></i>
        </button>
      </div>
    `;
  }

  function showResults(resData, studentData) {
    const sc = resData.scores || {};
    const gap = sc.gap ?? 0;
    const risk = sc.risk || "MODERATE";
    const riskColor = risk === "HIGH RISK" ? "#ef4444" : risk === "MODERATE" ? "#f59e0b" : "#10b981";
    const sectionRows = Array.isArray(resData.section_scores) ? resData.section_scores : [];
    const careerList = Array.isArray(resData.career_fit) ? resData.career_fit : [];
    const isSwot = Boolean(resData.is_swot_preview || resData.no_pdf || activeTier === "swot5");
    const waNum = window.DODIA_WA_NUM || "917741823212";

    const waText = encodeURIComponent(
      `Namaste Tushar Sir, I have completed the ${resData.answered_count || ""}-Question Psychometric Assessment (${activeTier.toUpperCase()}) for ${studentData.student_name} (${studentData.student_class}). Reference ID: ${resData.report_id}.`
    );

    if (resData.admin_only || (activeTier === "business" && !isAdmin)) {
      quizContainer.innerHTML = `
        <div style="text-align:center; padding: 28px 18px;">
          <div style="display:inline-flex; align-items:center; gap:6px; background:#ecfdf5; color:#065f46; border:1px solid #a7f3d0; padding:5px 14px; border-radius:20px; font-size:0.78rem; font-weight:800; margin-bottom:14px;">
            <i class="fa-solid fa-shield-halved"></i> CONFIDENTIAL SUBMISSION · ADMIN ACCESS ONLY
          </div>
          <h3 style="font-size:1.5rem; font-weight:800; color:var(--royal-navy); margin-bottom:8px;">Thank You, ${esc(studentData.student_name)}</h3>
          <p style="font-size:0.94rem; color:var(--text-secondary); max-width:54ch; margin:0 auto 16px; line-height:1.6;">
            Your <strong>${resData.answered_count || 75}-Question Business &amp; Executive Diagnostic</strong> has been recorded under Reference ID <strong>${esc(resData.report_id)}</strong> and routed confidentially to Mr. Tushar Dodia's Admin Desk.
          </p>
          <div style="background:#f0fdf4; border:1.5px solid #86efac; border-radius:12px; padding:14px 18px; max-width:540px; margin:0 auto 20px; font-size:0.86rem; color:#065f46; line-height:1.55;">
            <i class="fa-solid fa-lock" style="margin-right:6px;"></i> Business psychometric evaluation reports are restricted to Admin review and are discussed personally during your 1-on-1 Executive Debrief.
          </div>
          <div style="display:flex; justify-content:center; gap:10px; flex-wrap:wrap;">
            <a href="https://wa.me/${waNum}?text=${waText}" target="_blank" rel="noopener noreferrer" class="btn btn-primary" style="background:#065f46; border-color:#065f46; padding:12px 22px;">
              <i class="fa-brands fa-whatsapp"></i> Schedule Debrief with Tushar Sir
            </a>
            <a href="/business/dashboard" class="btn btn-secondary" style="padding:12px 20px; border:1.5px solid var(--royal-blue); color:var(--royal-blue);">
              <i class="fa-solid fa-briefcase"></i> Executive Portal
            </a>
          </div>
        </div>
      `;
      return;
    }

    if (isSwot) {
      const sw = resData.swot_preview || {};
      quizContainer.innerHTML = `
        <div style="text-align:center; padding-bottom: 18px; border-bottom: 1px solid #fde68a;">
          <div style="display:inline-flex; align-items:center; gap:6px; background:#fffbeb; color:#92400e; border:1px solid #fcd34d; padding:4px 12px; border-radius:20px; font-size:0.78rem; font-weight:800; margin-bottom:10px;">
            <i class="fa-solid fa-bolt"></i> FREE 5-QUESTION SWOT SNAPSHOT · 10% ONLINE PREVIEW (NO PDF)
          </div>
          <h3 style="font-size:1.45rem; font-weight:800; color:var(--royal-navy); margin-bottom:4px;">${esc(studentData.student_name)} — 10% SWOT Insight</h3>
          <p style="font-size:0.88rem; color:var(--royal-blue); font-weight:700;">${esc(resData.personality_title || "")}</p>
        </div>

        <div style="display:grid; grid-template-columns:repeat(3, 1fr); gap:10px; margin:16px 0; text-align:center;">
          <div style="background:#f8fafc; padding:12px; border-radius:10px; border:1px solid #e2e8f0;">
            <div style="font-size:0.7rem; font-weight:700; color:#64748b; text-transform:uppercase;">Analytical Spark</div>
            <div style="font-size:1.35rem; font-weight:900; color:#2563eb;">${sc.academic ?? 0}%</div>
          </div>
          <div style="background:#f8fafc; padding:12px; border-radius:10px; border:1px solid #e2e8f0;">
            <div style="font-size:0.7rem; font-weight:700; color:#64748b; text-transform:uppercase;">Consistency Index</div>
            <div style="font-size:1.35rem; font-weight:900; color:${riskColor};">${sc.consistency ?? 0}%</div>
          </div>
          <div style="background:#f8fafc; padding:12px; border-radius:10px; border:1px solid #e2e8f0;">
            <div style="font-size:0.7rem; font-weight:700; color:#64748b; text-transform:uppercase;">Execution Gap</div>
            <div style="font-size:1.35rem; font-weight:900; color:#ef4444;">${gap}%</div>
          </div>
        </div>

        <div style="display:grid; grid-template-columns:1fr 1fr; gap:12px; margin-bottom:16px;">
          <div style="background:#f0fdf4; border:1.5px solid #86efac; border-radius:12px; padding:14px;">
            <div style="font-size:0.76rem; font-weight:800; color:#166534; text-transform:uppercase; margin-bottom:6px;"><i class="fa-solid fa-unlock"></i> S — 10% Strength Glimpse Revealed</div>
            <div style="font-size:0.86rem; color:#14532d; line-height:1.45;">${esc(sw.strength_teaser || resData.personality_title || "")}</div>
          </div>
          <div style="background:#fff7ed; border:1.5px solid #fdba74; border-radius:12px; padding:14px;">
            <div style="font-size:0.76rem; font-weight:800; color:#9a3412; text-transform:uppercase; margin-bottom:6px;"><i class="fa-solid fa-lock"></i> W — Execution Warning Hint</div>
            <div style="font-size:0.86rem; color:#7c2d12; line-height:1.45;">${esc(sw.weakness_teaser || "")}</div>
          </div>
          <div style="background:#f1f5f9; border:1.5px dashed #94a3b8; border-radius:12px; padding:14px;">
            <div style="font-size:0.76rem; font-weight:800; color:#334155; text-transform:uppercase; margin-bottom:6px;"><i class="fa-solid fa-lock"></i> O — Opportunities (90% Locked)</div>
            <div style="font-size:0.84rem; color:#475569; line-height:1.45;">${esc(sw.opportunity_locked || "")}</div>
          </div>
          <div style="background:#f1f5f9; border:1.5px dashed #94a3b8; border-radius:12px; padding:14px;">
            <div style="font-size:0.76rem; font-weight:800; color:#334155; text-transform:uppercase; margin-bottom:6px;"><i class="fa-solid fa-lock"></i> T — Threats &amp; Traps (90% Locked)</div>
            <div style="font-size:0.84rem; color:#475569; line-height:1.45;">${esc(sw.threat_locked || "")}</div>
          </div>
        </div>

        <div style="background:#fffbeb; border:1px solid #fde68a; border-radius:10px; padding:12px 14px; font-size:0.84rem; color:#78350f; margin-bottom:16px;">
          <strong>Note:</strong> The Quick 5-Question SWOT Snapshot reveals 10% of your SWOT profile online only (no downloadable PDF file). Complete the full Junior, Senior, or College assessment for your complete dossier &amp; Top 5+ matched career options.
        </div>

        <div style="display:flex; gap:10px; flex-wrap:wrap;">
          <a href="/student/login?next=/assessment?tier=senior" class="btn btn-primary" style="flex:1; padding:12px; justify-content:center;">
            <i class="fa-solid fa-graduation-cap"></i> Unlock Full Diagnostic &amp; 5 Career Paths
          </a>
          <a href="https://wa.me/${waNum}?text=${waText}" target="_blank" class="btn btn-secondary" style="background:#15803d; color:#fff; border:none; padding:12px 18px;">
            <i class="fa-brands fa-whatsapp"></i> Talk to Tushar Sir
          </a>
        </div>
      `;
      return;
    }

    quizContainer.innerHTML = `
      <div style="text-align:center; padding-bottom: 18px; border-bottom: 1px solid #e2e8f0;">
        <div style="display:inline-flex; align-items:center; gap:6px; background:#eff6ff; color:#2563eb; padding:4px 12px; border-radius:20px; font-size:0.78rem; font-weight:800; margin-bottom:10px;">
          <i class="fa-solid fa-check-circle"></i> ${resData.answered_count || 0}/${resData.total_questions || 0} QUESTIONS EVALUATED · ${esc(resData.report_id)}
        </div>
        <h3 style="font-size:1.45rem; font-weight:800; color:var(--royal-navy); margin-bottom:4px;">${esc(studentData.student_name)} — Diagnostic Snapshot</h3>
        <p style="font-size:0.9rem; font-weight:700; color:var(--royal-blue); margin-bottom:4px;">${esc(resData.personality_title || "")}</p>
        <p style="font-size:0.84rem; color:var(--text-secondary);">${esc(resData.learning_style || "")}</p>
      </div>

      <div style="display:grid; grid-template-columns:repeat(3, 1fr); gap:10px; margin:18px 0; text-align:center;">
        <div style="background:#f8fafc; padding:12px; border-radius:10px; border:1px solid #e2e8f0;">
          <div style="font-size:0.7rem; font-weight:700; color:#64748b; text-transform:uppercase;">${activeTier === "business" ? "Strategic Clarity" : "Analytical / Learning"}</div>
          <div style="font-size:1.4rem; font-weight:900; color:#2563eb;">${sc.academic ?? 0}%</div>
        </div>
        <div style="background:#f8fafc; padding:12px; border-radius:10px; border:1px solid #e2e8f0;">
          <div style="font-size:0.7rem; font-weight:700; color:#64748b; text-transform:uppercase;">Consistency Index</div>
          <div style="font-size:1.4rem; font-weight:900; color:${riskColor};">${sc.consistency ?? 0}%</div>
        </div>
        <div style="background:#f8fafc; padding:12px; border-radius:10px; border:1px solid #e2e8f0;">
          <div style="font-size:0.7rem; font-weight:700; color:#64748b; text-transform:uppercase;">Execution Gap</div>
          <div style="font-size:1.4rem; font-weight:900; color:${gap >= 30 ? "#ef4444" : "#0f766e"};">${gap}%</div>
        </div>
      </div>

      ${
        sectionRows.length
          ? `<div style="background:#f8fafc; border:1px solid #e2e8f0; border-radius:10px; padding:14px; margin-bottom:14px;">
              <div style="font-size:0.78rem; font-weight:800; color:#0f172a; margin-bottom:10px; text-transform:uppercase;">
                Section-by-Section Behavioural Profile
              </div>
              <div style="display:grid; grid-template-columns:repeat(auto-fit, minmax(220px, 1fr)); gap:8px;">
                ${sectionRows
                  .map(
                    (s) => `
                  <div style="background:#ffffff; border:1px solid #e2e8f0; border-radius:8px; padding:8px 10px;">
                    <div style="display:flex; justify-content:space-between; font-size:0.77rem; font-weight:700; color:#1e293b; margin-bottom:4px;">
                      <span>${esc(s.title)}</span>
                      <span style="color:var(--royal-blue);">${s.score}%</span>
                    </div>
                    <div style="height:6px; background:#e2e8f0; border-radius:999px; overflow:hidden;">
                      <div style="width:${Math.min(100, Math.max(0, s.score || 0))}%; height:100%; background:var(--royal-blue);"></div>
                    </div>
                  </div>`
                  )
                  .join("")}
              </div>
            </div>`
          : ""
      }

      ${
        careerList.length
          ? `<div style="background:#f0fdf4; border:1.5px solid #86efac; border-radius:12px; padding:14px; margin-bottom:14px;">
              <div style="font-size:0.8rem; font-weight:800; color:#065f46; margin-bottom:8px; text-transform:uppercase;">${activeTier === "business" ? `Top ${careerList.length} Aligned Business Sectors &amp; Career Paths` : (activeTier === "junior" ? `School Learning &amp; Habit Focus Areas (Classes 1–6)` : `Top ${careerList.length} Recommended Career Paths Based on Your Report`)}</div>
              <div style="display:grid; grid-template-columns:repeat(auto-fit, minmax(220px, 1fr)); gap:8px;">
                ${careerList
                  .slice(0, 6)
                  .map(
                    (c, i) =>
                      `<div style="background:#ffffff; border:1px solid #bbf7d0; border-radius:8px; padding:9px 11px;">
                        <div style="font-weight:800; font-size:0.82rem; color:var(--royal-navy);">#${i + 1}. ${esc(c.title)}</div>
                        <div style="font-size:0.74rem; color:#059669; font-weight:700;">${esc(c.fit_level)}</div>
                      </div>`
                  )
                  .join("")}
              </div>
            </div>`
          : ""
      }

      <div style="background:${resData.is_unlocked ? "#f0fdf4" : "#fffbeb"}; border:1px solid ${resData.is_unlocked ? "#bbf7d0" : "#fde68a"}; border-radius:10px; padding:14px; margin-bottom:16px; display:flex; align-items:flex-start; gap:10px;">
        <i class="fa-solid ${resData.is_unlocked ? "fa-circle-check" : "fa-crown"}" style="color:${resData.is_unlocked ? "#15803d" : "#d97706"}; margin-top:2px;"></i>
        <div style="font-size:0.84rem; color:${resData.is_unlocked ? "#14532d" : "#78350f"}; line-height:1.45;">
          ${
            resData.is_unlocked
              ? `<strong>Full Confidential Dossier Unlocked (${esc(resData.report_id)}):</strong> Your complete report PDF is ready for download below and in your Portal.`
              : `<strong>Diagnostic Snapshot Complete (${esc(resData.report_id)}):</strong> Your headline metrics &amp; Top ${careerList.length} matched options are ready! Unlock Pro access for full PDF dossier downloads.`
          }
        </div>
      </div>

      <div style="display:flex; gap:10px; flex-wrap:wrap;">
        ${
          resData.is_unlocked && resData.pdf_url
            ? `<a href="${esc(resData.pdf_url)}" target="_blank" class="btn btn-primary" style="flex:1; background:#15803d; border-color:#15803d; padding:13px; justify-content:center; font-size:0.95rem;">
                <i class="fa-solid fa-file-pdf"></i> Download Comprehensive Dossier PDF
              </a>`
            : `<a href="https://wa.me/${waNum}?text=${waText}" target="_blank" rel="noopener noreferrer"
                class="btn btn-primary" style="flex:1; background:#16a34a; border-color:#16a34a; padding:13px; justify-content:center; font-size:0.95rem;">
                <i class="fa-brands fa-whatsapp"></i> Unlock Full Report PDF with Tushar Sir
              </a>`
        }
        <a href="${esc(resData.dashboard_url || (activeTier === "business" ? "/business/dashboard" : "/student/dashboard"))}" class="btn btn-secondary" style="padding:12px 18px; border:2px solid var(--royal-blue); color:var(--royal-blue);">
          <i class="fa-solid ${activeTier === "business" ? "fa-briefcase" : "fa-user-graduate"}"></i> ${activeTier === "business" ? "Business Portal" : "My Portal"}
        </a>
        <button type="button" id="quizRestartFullBtn" class="btn btn-secondary" style="padding:12px 18px; border:2px solid var(--border-light);">
          <i class="fa-solid fa-rotate"></i> Retake
        </button>
      </div>
    `;

    document.getElementById("quizRestartFullBtn").addEventListener("click", () => {
      currentPage = 0;
      restoreQuizScaffold();
      renderPage();
    });
  }

  function needsOnboardingProfile() {
    const stu = window.DODIA_STUDENT;
    if (!stu || isAdmin) return false;
    const phone = (stu.phone || "").trim();
    if (!phone) return true;
    if (isBizAccount) {
      return !(stu.designation || "").trim() || !(stu.company_name || "").trim() || !(stu.city || "").trim() || !(stu.address || "").trim();
    }
    return !(stu.student_tier || "").trim() || !(stu.student_class || "").trim() || !(stu.school_name || "").trim() || !(stu.city || "").trim() || !(stu.address || "").trim();
  }

  function renderPreExamProfileForm(onComplete) {
    const stu = window.DODIA_STUDENT || {};
    const classOptions = ["Class 1","Class 2","Class 3","Class 4","Class 5","Class 6","Class 7","Class 8","Class 9","Class 10","Class 11","Class 12","Jr / Sr College"];
    const curCls = (stu.student_class || "").trim();
    const classOptHtml = [
      '<option value="">Select Your Class / Grade *</option>',
      ...classOptions.map((c) => `<option value="${esc(c)}" ${curCls === c ? "selected" : ""}>${esc(c)}</option>`),
      ...(curCls && !classOptions.includes(curCls) ? [`<option value="${esc(curCls)}" selected>${esc(curCls)}</option>`] : [])
    ].join("");
    quizContainer.innerHTML = `
      <div style="text-align:center; padding-bottom: 18px; border-bottom: 1px solid #e2e8f0; margin-bottom: 18px;">
        <span style="display:inline-block; background:${isBizAccount ? "#ecfdf5" : "#eff6ff"}; color:${isBizAccount ? "#065f46" : "#1d4ed8"}; padding:5px 14px; border-radius:30px; font-weight:800; font-size:0.78rem; margin-bottom:10px;">
          <i class="fa-solid fa-user-check"></i> PROFILE DETAILS REQUIRED BEFORE STARTING EXAM
        </span>
        <h3 style="font-size:1.42rem; font-weight:800; color:var(--royal-navy); margin-bottom:6px;">
          ${isBizAccount ? "Complete Your Business &amp; Profession Details" : "Complete Your Student Profile Before Test"}
        </h3>
        <p style="font-size:0.9rem; color:var(--text-secondary); max-width:56ch; margin:0 auto;">
          Please confirm your contact, ${isBizAccount ? "profession, business name, and city" : "class, school/college, career interest, and city"} before beginning your psychometric diagnostic.
        </p>
      </div>

      <form id="preExamOnboardingForm" style="display:grid; gap:12px;">
        <div class="dodia-form-2col" style="gap:12px;">
          <div>
            <label style="display:block; font-size:0.8rem; font-weight:700; color:#334155; margin-bottom:4px;">Full Name *</label>
            <input type="text" id="onbName" required value="${esc(stu.name || "")}" style="width:100%; padding:10px 12px; border:2px solid #e2e8f0; border-radius:8px; font-size:0.92rem;">
          </div>
          <div>
            <label style="display:block; font-size:0.8rem; font-weight:700; color:#334155; margin-bottom:4px;">WhatsApp / Phone Number *</label>
            <input type="tel" id="onbPhone" required value="${esc(stu.phone || "")}" placeholder="+91 98XXXXXXXX" style="width:100%; padding:10px 12px; border:2px solid #e2e8f0; border-radius:8px; font-size:0.92rem;">
          </div>
        </div>

        ${
          isBizAccount
            ? `<div class="dodia-form-2col" style="gap:12px;">
                <div>
                  <label style="display:block; font-size:0.8rem; font-weight:700; color:#334155; margin-bottom:4px;">Profession / Role *</label>
                  <input type="text" id="onbDesignation" required value="${esc(stu.designation || "")}" placeholder="e.g. Business Owner / CA / Finance Manager" style="width:100%; padding:10px 12px; border:2px solid #e2e8f0; border-radius:8px; font-size:0.92rem;">
                </div>
                <div>
                  <label style="display:block; font-size:0.8rem; font-weight:700; color:#334155; margin-bottom:4px;">Business / Organization Name *</label>
                  <input type="text" id="onbCompany" required value="${esc(stu.company_name || "")}" placeholder="e.g. Dodia Enterprise Pvt Ltd" style="width:100%; padding:10px 12px; border:2px solid #e2e8f0; border-radius:8px; font-size:0.92rem;">
                </div>
              </div>`
            : `<div class="dodia-form-2col" style="gap:12px;">
                <div>
                  <label style="display:block; font-size:0.8rem; font-weight:700; color:#334155; margin-bottom:4px;">Current Class / Grade *</label>
                  <select id="onbClass" required style="width:100%; padding:10px 12px; border:2px solid #e2e8f0; border-radius:8px; font-size:0.92rem; background:#ffffff;">
                    ${classOptHtml}
                  </select>
                </div>
                <div>
                  <label style="display:block; font-size:0.8rem; font-weight:700; color:#334155; margin-bottom:4px;">School / College Name *</label>
                  <input type="text" id="onbSchool" required value="${esc(stu.school_name || "")}" placeholder="e.g. Delhi Public School" style="width:100%; padding:10px 12px; border:2px solid #e2e8f0; border-radius:8px; font-size:0.92rem;">
                </div>
              </div>
              <div style="display:grid; grid-template-columns:1fr; gap:12px;">
                <div>
                  <label style="display:block; font-size:0.8rem; font-weight:700; color:#334155; margin-bottom:4px;">Aspired Profession / Stream Interest (Optional)</label>
                  <input type="text" id="onbDesignation" value="${esc(stu.designation || "")}" placeholder="e.g. Engineering / CA / Medicine / Entrepreneurship" style="width:100%; padding:10px 12px; border:2px solid #e2e8f0; border-radius:8px; font-size:0.92rem;">
                </div>
              </div>`
        }

        <div class="dodia-form-2col" style="gap:12px;">
          <div>
            <label style="display:block; font-size:0.8rem; font-weight:700; color:#334155; margin-bottom:4px;">City / Location *</label>
            <input type="text" id="onbCity" required value="${esc(stu.city || "")}" placeholder="e.g. Buldhana / Pune / Mumbai" style="width:100%; padding:10px 12px; border:2px solid #e2e8f0; border-radius:8px; font-size:0.92rem;">
          </div>
          <div>
            <label style="display:block; font-size:0.8rem; font-weight:700; color:#334155; margin-bottom:4px;">Registered Email</label>
            <input type="email" readonly value="${esc(stu.email || "")}" style="width:100%; padding:10px 12px; border:2px solid #f1f5f9; background:#f8fafc; color:#64748b; border-radius:8px; font-size:0.92rem;">
          </div>
        </div>
        <div>
          <label style="display:block; font-size:0.8rem; font-weight:700; color:#334155; margin-bottom:4px;">${isBizAccount ? "Office / Business Address *" : "Residential Address *"}</label>
          <input type="text" id="onbAddress" required value="${esc(stu.address || "")}" placeholder="House/Office No., Street, Area, Pin Code" style="width:100%; padding:10px 12px; border:2px solid #e2e8f0; border-radius:8px; font-size:0.92rem;">
        </div>

        <button type="submit" id="saveOnbProfileBtn" class="btn btn-primary" style="margin-top:6px; width:100%; padding:13px; font-size:0.96rem; justify-content:center; ${isBizAccount ? "background:#065f46; border-color:#065f46;" : ""}">
          Save Profile &amp; Start Psychometric Exam <i class="fa-solid fa-arrow-right" style="margin-left:6px;"></i>
        </button>
      </form>
    `;

    document.getElementById("preExamOnboardingForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      const btn = document.getElementById("saveOnbProfileBtn");
      btn.disabled = true;
      btn.innerHTML = `<i class="fa-solid fa-spinner fa-spin"></i> Saving Details...`;

      const body = {
        name: document.getElementById("onbName").value.trim(),
        phone: document.getElementById("onbPhone").value.trim(),
        city: document.getElementById("onbCity").value.trim(),
        address: (document.getElementById("onbAddress")?.value || "").trim(),
        designation: (document.getElementById("onbDesignation")?.value || "").trim(),
      };
      if (isBizAccount) {
        body.company_name = (document.getElementById("onbCompany")?.value || "").trim();
      } else {
        body.student_class = (document.getElementById("onbClass")?.value || "").trim();
        body.school_name = (document.getElementById("onbSchool")?.value || "").trim();
      }

      try {
        const res = await fetch("/api/student/profile", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        });
        const data = await res.json();
        if (res.ok && data.success && data.student) {
          const prevTier = stuAssignedTier;
          window.DODIA_STUDENT = { ...window.DODIA_STUDENT, ...data.student };
          if (!isAdmin && !isBizAccount && data.student.student_tier && data.student.student_tier !== prevTier) {
            window.location.href = `/assessment?tier=${encodeURIComponent(data.student.student_tier)}`;
            return;
          }
          restoreQuizScaffold();
          onComplete();
        } else {
          alert(data.detail || "Could not save profile. Please verify your fields.");
          btn.disabled = false;
          btn.innerHTML = `Save Profile &amp; Start Psychometric Exam <i class="fa-solid fa-arrow-right"></i>`;
        }
      } catch (_) {
        alert("Network error saving profile details.");
        btn.disabled = false;
        btn.innerHTML = `Save Profile &amp; Start Psychometric Exam <i class="fa-solid fa-arrow-right"></i>`;
      }
    });
  }

  window.startAssessment = (tier) => {
    const targetTier = ALL_TIERS.includes(tier) ? tier : (isBizAccount ? "business" : "senior");
    if (!window.DODIA_STUDENT && !window.DODIA_IS_ADMIN) {
      const loginBase = targetTier === "business" ? "/business/login" : "/student/login";
      window.location.href = `${loginBase}?next=${encodeURIComponent("/assessment?tier=" + targetTier)}`;
      return;
    }
    if (!isAdmin && !isBizAccount && !stuAssignedTier) {
      renderPreExamProfileForm(() => window.location.reload());
      quizContainer.scrollIntoView({ behavior: "smooth", block: "start" });
      return;
    }
    if (ALLOWED_TIERS.length && !ALLOWED_TIERS.includes(targetTier)) {
      alert(isBizAccount ? "Business accounts can only access Business & Executive assessments." : "You can only access the psychometric assessment matching your registered Class/Grade.");
      return;
    }
    if (needsOnboardingProfile()) {
      renderPreExamProfileForm(() => window.startAssessment(targetTier));
      quizContainer.scrollIntoView({ behavior: "smooth", block: "start" });
      return;
    }
    activeTier = targetTier;
    currentPage = (draftState.pages && draftState.pages[targetTier]) || 0;
    saveDraft();
    restoreQuizScaffold();
    if (bank[targetTier]?.questions?.length) {
      renderPage();
    } else if (bankLoadPromise) {
      const titleEl = document.getElementById("quizTitle");
      if (titleEl) titleEl.textContent = "Loading Psychometric Question Bank...";
      bankLoadPromise.then(() => {
        if (bank[activeTier]?.questions?.length) renderPage();
        else initQuestionBank(targetTier);
      });
    } else {
      initQuestionBank(targetTier);
    }
    quizContainer.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  ALL_TIERS.forEach((tKey) => {
    const btn = tierButtons[tKey];
    if (btn) btn.addEventListener("click", () => window.startAssessment(tKey));
  });

  function applyLoadedBankData(data) {
    if (!data || typeof data !== "object") return;
    if (data.tier && Array.isArray(data.questions)) {
      bank[data.tier] = data;
    } else {
      ALL_TIERS.forEach((tKey) => {
        if (data[tKey] && Array.isArray(data[tKey].questions)) {
          bank[tKey] = data[tKey];
        }
      });
    }
    if (!bank[activeTier]?.questions?.length) {
      activeTier = ALLOWED_TIERS.find((t) => Boolean(bank[t]?.questions?.length)) || activeTier;
    }
  }

  async function initQuestionBank(specificTier = null) {
    const signedIn = Boolean(window.DODIA_STUDENT || window.DODIA_IS_ADMIN);
    if (!signedIn) {
      quizContainer.innerHTML = `
        <div style="text-align:center; padding: 36px 24px;">
          <div style="width:56px; height:56px; margin:0 auto 14px; border-radius:50%; background:#eff6ff; color:#1e40af; display:flex; align-items:center; justify-content:center; font-size:1.35rem;">
            <i class="fa-solid fa-lock"></i>
          </div>
          <h3 style="font-size:1.35rem; font-weight:800; color:var(--royal-navy); margin-bottom:8px;">Sign In Required to Access Assessments</h3>
          <p style="font-size:0.92rem; color:var(--text-secondary); max-width:52ch; margin:0 auto 20px; line-height:1.55;">
            Sign in with your Google or Dodia Academy account to access your isolated Student or Business psychometric assessment.
          </p>
          <div style="display:flex; justify-content:center; gap:10px; flex-wrap:wrap;">
            <a href="/auth/google?next=/assessment" class="btn btn-primary" style="padding:11px 22px;"><i class="fa-brands fa-google" style="margin-right:6px;"></i> Continue with Google</a>
            <a href="/student/login?next=/assessment" class="btn btn-secondary" style="padding:11px 20px; border:1.5px solid var(--royal-blue); color:var(--royal-blue);">Student Login</a>
            <a href="/business/login?next=/assessment" class="btn btn-secondary" style="padding:11px 20px; border:1.5px solid #065f46; color:#065f46;">Business Login</a>
          </div>
        </div>
      `;
      return;
    }

    if (!specificTier && window.DODIA_QUESTION_BANK) {
      applyLoadedBankData(window.DODIA_QUESTION_BANK);
    }

    if (!isAdmin && !isBizAccount && !stuAssignedTier) {
      renderPreExamProfileForm(() => window.location.reload());
      return;
    }

    const neededTier = specificTier || activeTier;
    if (bank[neededTier]?.questions?.length) {
      currentPage = (draftState.pages && draftState.pages[activeTier]) || 0;
      if (needsOnboardingProfile()) {
        renderPreExamProfileForm(() => {
          restoreQuizScaffold();
          renderPage();
        });
        return;
      }
      renderPage();
      return;
    }

    isBankLoading = true;
    bankLoadPromise = (async () => {
      try {
        const url = !specificTier ? "/api/assessment/questions" : `/api/assessment/questions?tier=${specificTier}`;
        const tasks = [fetch(url)];
        if (window.DodiaI18n && window.DodiaI18n.getLang() !== "en") {
          tasks.push(window.DodiaI18n.ensureQbDict());
        }
        const [resp] = await Promise.all(tasks);
        if (resp.status === 401) {
          window.location.href = `/student/login?next=${encodeURIComponent("/assessment?tier=" + activeTier)}`;
          return;
        }
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        const data = await resp.json();
        applyLoadedBankData(data);
      } finally {
        isBankLoading = false;
      }
    })();

    try {
      await bankLoadPromise;
      currentPage = (draftState.pages && draftState.pages[activeTier]) || 0;
      if (needsOnboardingProfile()) {
        renderPreExamProfileForm(() => {
          restoreQuizScaffold();
          renderPage();
        });
        return;
      }
      renderPage();
    } catch (err) {
      const titleEl = document.getElementById("quizTitle");
      if (titleEl) {
        titleEl.textContent = "Could not load the psychometric battery (" + err.message + "). Please reload.";
      }
    }
  }

  if (window.DodiaI18n && window.DodiaI18n.getLang() !== "en") {
    window.DodiaI18n.ensureQbDict().then(() => {
      if (bank[activeTier]?.questions?.length && document.getElementById("quizOptions")) renderPage();
    });
  }

  window.addEventListener("dodia:langchange", async () => {
    if (window.DodiaI18n && window.DodiaI18n.getLang() !== "en") {
      await window.DodiaI18n.ensureQbDict();
    }
    if (document.getElementById("quizOptions") && bank[activeTier]?.questions?.length && !document.getElementById("preExamOnboardingForm")) {
      renderPage();
    }
  });

  initQuestionBank();
});
