/**
 * Dodia Academy — Full 75 (Senior) & 79 (Junior) Psychometric Assessment Engine
 * Loads complete multi-section diagnostic batteries from /api/assessment/questions,
 * supports One-by-One Focus and Full Section View, auto-saves progress locally,
 * validates completion, and submits to the real multi-dimensional scoring engine.
 */

document.addEventListener("DOMContentLoaded", () => {
  const quizContainer = document.getElementById("quizSimulator");
  if (!quizContainer) return;

  const DRAFT_KEY = "dodia_assessment_draft_v2";
  const DEFAULT_TIERS = { senior: null, junior: null };

  let bank = { ...DEFAULT_TIERS };
  let activeTier = "senior";
  let viewMode = "section"; // "single" | "section" — section view lets users answer all 75/79 Qs smoothly
  let currentStep = 0; // active question index in currentQuestions
  let activeSectionIndex = 0;

  let draftState = loadDraft();
  if (draftState.activeTier === "junior" || draftState.activeTier === "senior") {
    activeTier = draftState.activeTier;
  }

  const params = new URLSearchParams(window.location.search);
  const queryTier = params.get("tier");
  if (queryTier === "junior" || queryTier === "senior") {
    activeTier = queryTier;
  }

  const seniorBtn = document.getElementById("seniorTierBtn");
  const juniorBtn = document.getElementById("juniorTierBtn");

  function loadDraft() {
    try {
      const raw = localStorage.getItem(DRAFT_KEY);
      if (raw) {
        const parsed = JSON.parse(raw);
        return {
          activeTier: parsed.activeTier || "senior",
          viewMode: parsed.viewMode || "section",
          answers: {
            senior: (parsed.answers && parsed.answers.senior) || {},
            junior: (parsed.answers && parsed.answers.junior) || {},
          },
          steps: {
            senior: (parsed.steps && parsed.steps.senior) || 0,
            junior: (parsed.steps && parsed.steps.junior) || 0,
          },
        };
      }
    } catch (_) {}
    return {
      activeTier: "senior",
      viewMode: "section",
      answers: { senior: {}, junior: {} },
      steps: { senior: 0, junior: 0 },
    };
  }

  function saveDraft() {
    try {
      draftState.activeTier = activeTier;
      draftState.viewMode = viewMode;
      draftState.steps[activeTier] = currentStep;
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

  function getTierData() {
    return bank[activeTier] || { sections: [], questions: [], total_questions: 0 };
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
    if (seniorBtn && juniorBtn) {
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
      Object.assign(seniorBtn.style, activeTier === "senior" ? activeStyle : idleStyle);
      Object.assign(juniorBtn.style, activeTier === "junior" ? activeStyle : idleStyle);
    }
  }

  function findFirstSectionIndexById(sectionId) {
    const qs = getTierData().questions || [];
    return qs.findIndex((q) => q.section_id === sectionId);
  }

  function renderToolbar(totalQs, answeredCount) {
    const toolbar = document.getElementById("quizToolbar");
    if (!toolbar) return;
    const tierBadge = activeTier === "junior" ? "Junior VARK & Foundation (79 Qs)" : "Senior Behavioral & Career (75 Qs)";
    const pct = totalQs > 0 ? Math.round((answeredCount / totalQs) * 100) : 0;

    toolbar.innerHTML = `
      <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
        <span style="font-size:0.78rem; font-weight:800; color:var(--royal-navy); background:#eff6ff; padding:4px 10px; border-radius:999px; border:1px solid #bfdbfe;">
          ${esc(tierBadge)}
        </span>
        <span style="font-size:0.78rem; font-weight:700; color:${answeredCount === totalQs && totalQs > 0 ? "#059669" : "#475569"};">
          <i class="fa-solid fa-check-double"></i> ${answeredCount}/${totalQs} Answered (${pct}%)
        </span>
      </div>
      <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
        <div class="quiz-mode-toggle" role="group" aria-label="Assessment Display Mode">
          <button type="button" class="quiz-mode-btn ${viewMode === "section" ? "active" : ""}" data-mode="section">
            <i class="fa-solid fa-layer-group"></i> Section View
          </button>
          <button type="button" class="quiz-mode-btn ${viewMode === "single" ? "active" : ""}" data-mode="single">
            <i class="fa-solid fa-crosshairs"></i> One-by-One
          </button>
        </div>
        <button type="button" id="quizResetDraftBtn" title="Clear saved answers for this level"
          style="border:1px solid #fecaca; background:#fff5f5; color:#b91c1c; font-size:0.75rem; font-weight:700; padding:5px 10px; border-radius:999px; cursor:pointer;">
          <i class="fa-solid fa-rotate-left"></i> Reset
        </button>
      </div>
    `;

    toolbar.querySelectorAll(".quiz-mode-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const nextMode = btn.getAttribute("data-mode");
        if (nextMode && nextMode !== viewMode) {
          viewMode = nextMode;
          saveDraft();
          renderQuestion();
        }
      });
    });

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
        currentStep = 0;
        activeSectionIndex = 0;
        saveDraft();
        renderQuestion();
      });
    }
  }

  function renderSectionNav() {
    const nav = document.getElementById("quizSectionNav");
    if (!nav) return;
    const { sections = [], questions = [] } = getTierData();
    const ans = getAnswers();
    if (!sections.length) {
      nav.innerHTML = "";
      return;
    }

    const currentQ = questions[currentStep];
    const currentSecId = currentQ ? currentQ.section_id : sections[activeSectionIndex]?.id;

    nav.innerHTML = sections
      .map((sec, idx) => {
        const secQs = questions.filter((q) => q.section_id === sec.id);
        const done = secQs.filter((q) => isAnswered(ans[q.id])).length;
        const isComplete = secQs.length > 0 && done === secQs.length;
        const isActive = sec.id === currentSecId || idx === activeSectionIndex;
        const shortName = sec.title.replace(/^Section\s*\d+:\s*/i, "");
        return `
          <button type="button" class="quiz-section-pill ${isActive ? "active" : ""} ${isComplete ? "complete" : ""}" data-sec-idx="${idx}">
            <span>S${idx + 1}: ${esc(shortName)}</span>
            <span style="opacity:0.85;">(${done}/${secQs.length})</span>
          </button>
        `;
      })
      .join("");

    nav.querySelectorAll(".quiz-section-pill").forEach((pill) => {
      pill.addEventListener("click", () => {
        const idx = parseInt(pill.getAttribute("data-sec-idx"), 10);
        if (Number.isNaN(idx) || !sections[idx]) return;
        activeSectionIndex = idx;
        const firstIdx = findFirstSectionIndexById(sections[idx].id);
        if (firstIdx >= 0) currentStep = firstIdx;
        saveDraft();
        renderQuestion();
      });
    });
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

  function renderQuestion() {
    syncTierButtons();
    const { sections = [], questions = [] } = getTierData();
    const categoryEl = document.getElementById("quizCategory");
    const stepEl = document.getElementById("quizStepLabel");
    const fillEl = document.getElementById("quizProgressFill");
    const titleEl = document.getElementById("quizTitle");
    const subEl = document.getElementById("quizSubLabel");
    const optionsGroup = document.getElementById("quizOptions");
    const prevBtn = document.getElementById("quizPrevBtn");
    const nextBtn = document.getElementById("quizNextBtn");

    if (!questions.length) {
      if (titleEl) titleEl.textContent = "Unable to load question bank. Please refresh the page.";
      return;
    }

    if (currentStep < 0) currentStep = 0;
    if (currentStep >= questions.length) currentStep = questions.length - 1;

    const currentQ = questions[currentStep];
    const secIdx = sections.findIndex((s) => s.id === currentQ.section_id);
    if (secIdx >= 0) activeSectionIndex = secIdx;

    const answeredCount = countAnswered();
    const pct = Math.max(4, Math.round((answeredCount / questions.length) * 100));

    renderToolbar(questions.length, answeredCount);
    renderSectionNav();
    renderValidationNotice("");

    const activeSection = sections[activeSectionIndex] || { id: currentQ.section_id, title: currentQ.section };
    if (fillEl) fillEl.style.width = `${pct}%`;

    const ans = getAnswers();

    if (viewMode === "section") {
      const secQs = questions.filter((q) => q.section_id === activeSection.id);
      const secDone = secQs.filter((q) => isAnswered(ans[q.id])).length;

      if (categoryEl) categoryEl.textContent = activeSection.title;
      if (stepEl) {
        stepEl.textContent = `Section ${activeSectionIndex + 1} of ${sections.length} · ${secDone}/${secQs.length} Answered`;
      }
      if (titleEl) {
        titleEl.textContent = `${activeSection.title} (${secQs.length} Questions)`;
      }
      if (subEl) {
        subEl.textContent =
          "Select one option per statement below. Answers auto-save immediately. Use Section pills above or Next Section below.";
      }

      if (optionsGroup) {
        optionsGroup.innerHTML = `<div class="quiz-section-batch"></div>`;
        const batch = optionsGroup.querySelector(".quiz-section-batch");
        secQs.forEach((q) => {
          const picked = ans[q.id];
          const card = document.createElement("div");
          card.className = `quiz-batch-card ${isAnswered(picked) ? "answered" : ""}`;
          card.id = `q-card-${q.id}`;
          card.innerHTML = `
            <div class="quiz-batch-qtitle">
              <span style="display:inline-block; background:#dbeafe; color:#1d4ed8; font-size:0.74rem; padding:2px 8px; border-radius:999px; margin-right:6px;">
                Q${q.number}/${questions.length}
              </span>
              ${esc(q.question)}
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
              <span>${esc(opt.label)}</span>
            `;
            btn.addEventListener("click", () => {
              setAnswer(q.id, opt.index);
              const qIdx = questions.findIndex((item) => item.id === q.id);
              if (qIdx >= 0) currentStep = qIdx;
              card.classList.add("answered");
              optGrid.querySelectorAll(".quiz-batch-opt").forEach((el) => el.classList.remove("selected"));
              btn.classList.add("selected");
              const updatedCount = countAnswered();
              renderToolbar(questions.length, updatedCount);
              renderSectionNav();
              if (fillEl) fillEl.style.width = `${Math.max(4, Math.round((updatedCount / questions.length) * 100))}%`;
              const freshSecDone = secQs.filter((item) => isAnswered(getAnswers()[item.id])).length;
              if (stepEl) {
                stepEl.textContent = `Section ${activeSectionIndex + 1} of ${sections.length} · ${freshSecDone}/${secQs.length} Answered`;
              }
              renderValidationNotice("");
            });
            optGrid.appendChild(btn);
          });
          batch.appendChild(card);
        });
      }

      if (prevBtn) {
        prevBtn.style.visibility = activeSectionIndex === 0 ? "hidden" : "visible";
        prevBtn.innerHTML = `<i class="fa-solid fa-chevron-left"></i> Previous Section`;
        prevBtn.onclick = () => {
          if (activeSectionIndex > 0) {
            activeSectionIndex -= 1;
            const firstIdx = findFirstSectionIndexById(sections[activeSectionIndex].id);
            if (firstIdx >= 0) currentStep = firstIdx;
            saveDraft();
            renderQuestion();
            quizContainer.scrollIntoView({ behavior: "smooth", block: "start" });
          }
        };
      }

      if (nextBtn) {
        const isLastSection = activeSectionIndex >= sections.length - 1;
        nextBtn.innerHTML = isLastSection
          ? `Complete &amp; Enter Student Details <i class="fa-solid fa-arrow-right"></i>`
          : `Next Section (${activeSectionIndex + 2}/${sections.length}) <i class="fa-solid fa-chevron-right"></i>`;
        nextBtn.onclick = () => {
          if (!isLastSection) {
            activeSectionIndex += 1;
            const firstIdx = findFirstSectionIndexById(sections[activeSectionIndex].id);
            if (firstIdx >= 0) currentStep = firstIdx;
            saveDraft();
            renderQuestion();
            quizContainer.scrollIntoView({ behavior: "smooth", block: "start" });
          } else {
            validateAndProceed();
          }
        };
      }
      return;
    }

    // One-by-One Focus Mode
    if (categoryEl) categoryEl.textContent = activeSection.title;
    if (stepEl) stepEl.textContent = `Question ${currentQ.number} of ${questions.length}`;
    if (titleEl) titleEl.textContent = `Q${currentQ.number}. ${currentQ.question}`;
    if (subEl) {
      subEl.textContent = "Choose the option that honestly describes the student's natural behaviour.";
    }

    if (optionsGroup) {
      optionsGroup.innerHTML = "";
      const picked = ans[currentQ.id];
      currentQ.options.forEach((opt) => {
        const label = document.createElement("label");
        label.className = `quiz-option-label ${picked === opt.index ? "selected" : ""}`;
        label.innerHTML = `
          <input type="radio" name="quiz_opt_${esc(currentQ.id)}" value="${opt.index}" class="quiz-option-radio" ${picked === opt.index ? "checked" : ""}>
          <span class="quiz-option-text"><strong>${esc(opt.letter)}.</strong> ${esc(opt.label)}</span>
        `;
        label.addEventListener("click", () => {
          setAnswer(currentQ.id, opt.index);
          optionsGroup.querySelectorAll(".quiz-option-label").forEach((el) => el.classList.remove("selected"));
          label.classList.add("selected");
          const updatedCount = countAnswered();
          renderToolbar(questions.length, updatedCount);
          renderSectionNav();
          if (fillEl) fillEl.style.width = `${Math.max(4, Math.round((updatedCount / questions.length) * 100))}%`;
          renderValidationNotice("");
        });
        optionsGroup.appendChild(label);
      });
    }

    if (prevBtn) {
      prevBtn.style.visibility = currentStep === 0 ? "hidden" : "visible";
      prevBtn.innerHTML = `<i class="fa-solid fa-chevron-left"></i> Previous`;
      prevBtn.onclick = () => {
        if (currentStep > 0) {
          currentStep -= 1;
          saveDraft();
          renderQuestion();
        }
      };
    }

    if (nextBtn) {
      const isLastQ = currentStep >= questions.length - 1;
      nextBtn.innerHTML = isLastQ
        ? `Complete &amp; Enter Student Details <i class="fa-solid fa-arrow-right"></i>`
        : `Next Question <i class="fa-solid fa-chevron-right"></i>`;
      nextBtn.onclick = () => {
        if (!isAnswered(ans[currentQ.id])) {
          renderValidationNotice(`Please choose an option for Question ${currentQ.number} before continuing.`);
          return;
        }
        if (!isLastQ) {
          currentStep += 1;
          saveDraft();
          renderQuestion();
        } else {
          validateAndProceed();
        }
      };
    }
  }

  function validateAndProceed() {
    const { questions = [], sections = [] } = getTierData();
    const ans = getAnswers();
    const missingIdx = questions.findIndex((q) => !isAnswered(ans[q.id]));
    if (missingIdx >= 0) {
      const missingCount = questions.filter((q) => !isAnswered(ans[q.id])).length;
      const missingQ = questions[missingIdx];
      currentStep = missingIdx;
      const secIdx = sections.findIndex((s) => s.id === missingQ.section_id);
      if (secIdx >= 0) activeSectionIndex = secIdx;
      saveDraft();
      renderQuestion();
      renderValidationNotice(
        `${missingCount} question(s) still need an answer before report generation. Jumped to Q${missingQ.number} (${missingQ.section}).`
      );
      const cardEl = document.getElementById(`q-card-${missingQ.id}`);
      if (cardEl) cardEl.scrollIntoView({ behavior: "smooth", block: "center" });
      return;
    }
    promptCandidateDetails();
  }

  function promptCandidateDetails() {
    const { questions = [] } = getTierData();
    const answeredCount = countAnswered();
    const badgeText = activeTier === "junior"
      ? `Junior Assessment Complete (${answeredCount}/${questions.length} Qs)`
      : `Senior Assessment Complete (${answeredCount}/${questions.length} Qs)`;

    quizContainer.innerHTML = `
      <div style="text-align:center; padding-bottom: 18px;">
        <span style="display:inline-block; background:#eff6ff; color:#2563eb; padding:5px 14px; border-radius:30px; font-weight:800; font-size:0.8rem; margin-bottom:10px;">
          <i class="fa-solid fa-shield-halved"></i> STEP 2 · ${esc(badgeText)}
        </span>
        <h3 style="font-size:1.45rem; font-weight:800; color:var(--royal-navy); margin-bottom:6px;">Student &amp; Family Details</h3>
        <p style="font-size:0.9rem; color:var(--text-secondary);">All ${answeredCount} responses are recorded. Enter student and guardian details to generate the 8-page psychometric dossier.</p>
      </div>

      <form id="candidateSubmissionForm" style="display:grid; gap:12px;">
        <div style="display:grid; grid-template-columns:1fr 1fr; gap:12px;">
          <div>
            <label style="display:block; font-size:0.8rem; font-weight:700; color:#334155; margin-bottom:4px;">Student Full Name *</label>
            <input type="text" id="candName" required placeholder="e.g. Aarav Patel" style="width:100%; padding:10px 12px; border:2px solid #e2e8f0; border-radius:8px; font-size:0.92rem;">
          </div>
          <div>
            <label style="display:block; font-size:0.8rem; font-weight:700; color:#334155; margin-bottom:4px;">Current Class / Grade *</label>
            <input type="text" id="candClass" required placeholder="${activeTier === "junior" ? "e.g. Class 4th" : "e.g. Class 10th"}" style="width:100%; padding:10px 12px; border:2px solid #e2e8f0; border-radius:8px; font-size:0.92rem;">
          </div>
        </div>

        <div style="display:grid; grid-template-columns:1.3fr 0.7fr; gap:12px;">
          <div>
            <label style="display:block; font-size:0.8rem; font-weight:700; color:#334155; margin-bottom:4px;">School Name *</label>
            <input type="text" id="candSchool" required placeholder="e.g. Delhi Public School" style="width:100%; padding:10px 12px; border:2px solid #e2e8f0; border-radius:8px; font-size:0.92rem;">
          </div>
          <div>
            <label style="display:block; font-size:0.8rem; font-weight:700; color:#334155; margin-bottom:4px;">Last Year % / Grade</label>
            <input type="text" id="candLastScore" placeholder="e.g. 88%" style="width:100%; padding:10px 12px; border:2px solid #e2e8f0; border-radius:8px; font-size:0.92rem;">
          </div>
        </div>

        <div style="display:grid; grid-template-columns:1fr 1fr; gap:12px;">
          <div>
            <label style="display:block; font-size:0.8rem; font-weight:700; color:#334155; margin-bottom:4px;">Father's Name</label>
            <input type="text" id="candFatherName" placeholder="e.g. Rajesh Patel" style="width:100%; padding:10px 12px; border:2px solid #e2e8f0; border-radius:8px; font-size:0.92rem;">
          </div>
          <div>
            <label style="display:block; font-size:0.8rem; font-weight:700; color:#334155; margin-bottom:4px;">Father's Occupation</label>
            <input type="text" id="candFatherOcc" placeholder="e.g. Business / Engineer" style="width:100%; padding:10px 12px; border:2px solid #e2e8f0; border-radius:8px; font-size:0.92rem;">
          </div>
        </div>

        <div style="display:grid; grid-template-columns:1fr 1fr; gap:12px;">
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
            <label style="display:block; font-size:0.8rem; font-weight:700; color:#334155; margin-bottom:4px;">Parent WhatsApp Number *</label>
            <input type="tel" id="candPhone" required placeholder="+91 98XXXXXXXX" style="width:100%; padding:10px 12px; border:2px solid #e2e8f0; border-radius:8px; font-size:0.92rem;">
          </div>
          <div>
            <label style="display:block; font-size:0.8rem; font-weight:700; color:#334155; margin-bottom:4px;">Parent Email</label>
            <input type="email" id="candEmail" placeholder="parent@example.com" style="width:100%; padding:10px 12px; border:2px solid #e2e8f0; border-radius:8px; font-size:0.92rem;">
          </div>
        </div>

        <div style="display:flex; gap:10px; margin-top:6px; flex-wrap:wrap;">
          <button type="button" id="backToQuizBtn" class="btn btn-secondary" style="padding:12px 18px; border:none; background:#e2e8f0; color:#334155;">
            <i class="fa-solid fa-chevron-left"></i> Review Answers
          </button>
          <button type="submit" id="submitAssessBtn" class="btn btn-primary" style="flex:1; padding:13px; font-size:0.98rem; justify-content:center;">
            Generate ${answeredCount}-Question Psychometric Evaluation <i class="fa-solid fa-file-shield"></i>
          </button>
        </div>
      </form>
    `;

    document.getElementById("backToQuizBtn").addEventListener("click", () => {
      restoreQuizScaffold();
      renderQuestion();
    });

    document.getElementById("candidateSubmissionForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      const submitBtn = document.getElementById("submitAssessBtn");
      submitBtn.disabled = true;
      submitBtn.innerHTML = `<i class="fa-solid fa-spinner fa-spin"></i> Evaluating ${answeredCount} Responses & Generating 8-Page Dossier...`;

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
        const resData = await res.json();
        if (res.ok && resData.success) {
          draftState.answers[activeTier] = {};
          draftState.steps[activeTier] = 0;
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
        <span id="quizCategory">Loading Section...</span>
        <span id="quizStepLabel">Question 1</span>
      </div>
      <div class="quiz-progress-bar-bg">
        <div id="quizProgressFill" class="quiz-progress-bar-fill"></div>
      </div>
      <div id="quizSectionNav" class="quiz-section-nav"></div>
      <h3 id="quizTitle" class="quiz-question-title">Loading...</h3>
      <p id="quizSubLabel" class="quiz-question-sub"></p>
      <div id="quizOptions" class="quiz-options-group"></div>
      <div class="quiz-action-row">
        <button id="quizPrevBtn" class="btn btn-secondary" style="background:#e2e8f0; color:#334155; border:none; padding:10px 20px;">
          <i class="fa-solid fa-chevron-left"></i> Previous
        </button>
        <button id="quizNextBtn" class="btn btn-primary" style="padding:10px 24px;">
          Next Question <i class="fa-solid fa-chevron-right"></i>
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

    const waText = encodeURIComponent(
      `Namaste Tushar Sir, I have completed the full ${resData.answered_count || ""}-Question Psychometric Assessment (${activeTier.toUpperCase()}) for ${studentData.student_name} (${studentData.student_class}). Reference ID: ${resData.report_id}. Please share our 8-page report & debrief slot.`
    );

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
          <div style="font-size:0.7rem; font-weight:700; color:#64748b; text-transform:uppercase;">Analytical / Learning</div>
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
          ? `<div style="background:#f0fdf4; border:1px solid #bbf7d0; border-radius:10px; padding:12px 14px; margin-bottom:14px;">
              <div style="font-size:0.78rem; font-weight:800; color:#065f46; margin-bottom:6px; text-transform:uppercase;">Top Natural Career Alignment</div>
              <div style="display:flex; flex-wrap:wrap; gap:6px;">
                ${careerList
                  .slice(0, 3)
                  .map(
                    (c) =>
                      `<span style="background:#ffffff; border:1px solid #86efac; color:#065f46; font-size:0.78rem; font-weight:700; padding:4px 10px; border-radius:999px;">${esc(c.title)} · ${esc(c.fit_level)}</span>`
                  )
                  .join("")}
              </div>
            </div>`
          : ""
      }

      <div style="background:#fffbeb; border:1px solid #fde68a; border-radius:10px; padding:12px 14px; margin-bottom:16px; display:flex; align-items:flex-start; gap:10px;">
        <i class="fa-solid fa-lock" style="color:#d97706; margin-top:2px;"></i>
        <div style="font-size:0.84rem; color:#78350f; line-height:1.45;">
          <strong>8-Page Confidential Dossier Filed (${esc(resData.report_id)}):</strong> Your full Hindi + English clinical report, VARK/career graphs &amp; 30-day action plan are stored securely with <strong>Mr. Tushar Dodia</strong> for your debrief session.
        </div>
      </div>

      <div style="display:flex; gap:10px; flex-wrap:wrap;">
        <a href="https://wa.me/919374011131?text=${waText}" target="_blank" rel="noopener noreferrer"
           class="btn btn-primary" style="flex:1; background:#16a34a; border-color:#16a34a; padding:13px; justify-content:center; font-size:0.95rem;">
          <i class="fa-brands fa-whatsapp"></i> Request Full 8-Page Report on WhatsApp
        </a>
        <button type="button" id="quizRestartFullBtn" class="btn btn-secondary" style="padding:12px 18px; border:2px solid var(--border-light);">
          <i class="fa-solid fa-rotate"></i> Take Another Assessment
        </button>
      </div>
    `;

    document.getElementById("quizRestartFullBtn").addEventListener("click", () => {
      currentStep = 0;
      activeSectionIndex = 0;
      restoreQuizScaffold();
      renderQuestion();
    });
  }

  window.startAssessment = (tier) => {
    const targetTier = tier === "junior" ? "junior" : "senior";
    activeTier = targetTier;
    currentStep = draftState.steps[targetTier] || 0;
    const { questions = [], sections = [] } = getTierData();
    const curQ = questions[currentStep];
    activeSectionIndex = curQ ? Math.max(0, sections.findIndex((s) => s.id === curQ.section_id)) : 0;
    saveDraft();
    restoreQuizScaffold();
    renderQuestion();
    quizContainer.scrollIntoView({ behavior: "smooth", block: "center" });
  };

  if (seniorBtn) seniorBtn.addEventListener("click", () => window.startAssessment("senior"));
  if (juniorBtn) juniorBtn.addEventListener("click", () => window.startAssessment("junior"));

  async function initQuestionBank() {
    try {
      const resp = await fetch("/api/assessment/questions");
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const data = await resp.json();
      if (data && data.junior && data.senior) {
        bank.junior = data.junior;
        bank.senior = data.senior;
        currentStep = draftState.steps[activeTier] || 0;
        renderQuestion();
        return;
      }
    } catch (err) {
      const titleEl = document.getElementById("quizTitle");
      if (titleEl) {
        titleEl.textContent = "Could not load the psychometric battery (" + err.message + "). Please reload.";
      }
    }
  }

  initQuestionBank();
});
