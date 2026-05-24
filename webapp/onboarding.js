/**
 * AIRU 온보딩 플로우
 * 첫 로그인 사용자에게 표시 — 나이대/성별/유입경로 수집
 */

const ONBOARDING_STEPS = 3;

let currentStep = 1;
let onboardingData = {
  age_range: "",
  gender: "",
  referral_note: "",
};

function showOnboarding() {
  const overlay = document.getElementById("onboardingOverlay");
  if (!overlay) return;
  overlay.hidden = false;
  requestAnimationFrame(() => renderStep(1));
}

function hideOnboarding() {
  const overlay = document.getElementById("onboardingOverlay");
  if (overlay) overlay.hidden = true;
}

function renderStep(step) {
  currentStep = step;
  updateDots(step);

  const body = document.getElementById("onboardingBody");
  if (!body) return;

  body.innerHTML = "";

  if (step === 1) renderStepWelcome(body);
  else if (step === 2) renderStepProfile(body);
  else if (step === 3) renderStepReferral(body);

  updateNavButtons(step);
}

function updateDots(step) {
  const dots = document.querySelectorAll(".ob-dot");
  dots.forEach((d, i) => {
    d.classList.toggle("ob-dot--active", i + 1 === step);
    d.classList.toggle("ob-dot--done", i + 1 < step);
  });
}

function updateNavButtons(step) {
  const prevBtn = document.getElementById("obPrevBtn");
  const skipBtn = document.getElementById("obSkipBtn");
  const nextBtn = document.getElementById("obNextBtn");

  if (prevBtn) prevBtn.hidden = step === 1;
  if (skipBtn) skipBtn.hidden = step !== ONBOARDING_STEPS;
  if (nextBtn) {
    nextBtn.textContent = step === ONBOARDING_STEPS ? "시작하기" : "다음";
  }
}

/* ── Step 1: Welcome ─────────────────────────────────── */
function renderStepWelcome(container) {
  container.innerHTML = `
    <div class="ob-welcome">
      <h2 class="ob-title">안녕하세요,<br><em>AIRU</em>에 오신 걸 환영해요</h2>
      <ul class="ob-feature-list">
        <li>
          <span class="ob-feature-icon">💬</span>
          <span>대화 맥락을 기억하고 자연스럽게 이어가요</span>
        </li>
        <li>
          <span class="ob-feature-icon">🔍</span>
          <span>실시간 정보 검색과 링크 분석을 지원해요</span>
        </li>
        <li>
          <span class="ob-feature-icon">📁</span>
          <span>대화를 폴더로 정리하고 언제든 돌아올 수 있어요</span>
        </li>
      </ul>
      <p class="ob-notice">잠깐, 시작 전에 간단한 정보만 설정하면 돼요.</p>
    </div>
  `;
}

/* ── Step 2: Profile ─────────────────────────────────── */
const AGE_OPTIONS    = ["10대", "20대", "30대", "40대 이상", "공개 안함"];
const GENDER_OPTIONS = ["남성", "여성", "기타", "선택 안 함"];

function renderStepProfile(container) {
  container.innerHTML = `
    <h2 class="ob-title">간단한 정보를 알려주세요</h2>
    <p class="ob-subtitle">모두 선택 사항이에요. 건너뛰어도 괜찮아요.</p>
    <div class="ob-profile-section">
      <label class="ob-label">나이대</label>
      <div class="ob-chip-group" id="ageGroup">
        ${AGE_OPTIONS.map(a => `
          <button type="button"
            class="ob-chip${onboardingData.age_range === a ? " ob-chip--selected" : ""}"
            data-value="${a}">${a}</button>
        `).join("")}
      </div>
    </div>
    <div class="ob-profile-section">
      <label class="ob-label">성별</label>
      <div class="ob-chip-group" id="genderGroup">
        ${GENDER_OPTIONS.map(g => `
          <button type="button"
            class="ob-chip${onboardingData.gender === g ? " ob-chip--selected" : ""}"
            data-value="${g}">${g}</button>
        `).join("")}
      </div>
    </div>
  `;

  container.querySelectorAll("#ageGroup .ob-chip").forEach(btn => {
    btn.addEventListener("click", () => {
      onboardingData.age_range = onboardingData.age_range === btn.dataset.value ? "" : btn.dataset.value;
      container.querySelectorAll("#ageGroup .ob-chip").forEach(b => b.classList.remove("ob-chip--selected"));
      if (onboardingData.age_range) btn.classList.add("ob-chip--selected");
    });
  });

  container.querySelectorAll("#genderGroup .ob-chip").forEach(btn => {
    btn.addEventListener("click", () => {
      onboardingData.gender = onboardingData.gender === btn.dataset.value ? "" : btn.dataset.value;
      container.querySelectorAll("#genderGroup .ob-chip").forEach(b => b.classList.remove("ob-chip--selected"));
      if (onboardingData.gender) btn.classList.add("ob-chip--selected");
    });
  });
}

/* ── Step 3: Referral ────────────────────────────────── */
function renderStepReferral(container) {
  container.innerHTML = `
    <h2 class="ob-title">어떻게 알고 오셨어요?</h2>
    <p class="ob-subtitle">선택 사항이에요. 건너뛰어도 괜찮아요.</p>
    <textarea
      id="referralInput"
      class="ob-textarea"
      placeholder="간단하게 적어 주셔도 됩니다"
      maxlength="200"
      rows="4"
    >${onboardingData.referral_note}</textarea>
  `;

  container.querySelector("#referralInput").addEventListener("input", e => {
    onboardingData.referral_note = e.target.value;
  });
}

/* ── Navigation ──────────────────────────────────────── */
function onboardingNext() {
  if (currentStep === 2 && !onboardingData.age_range && !onboardingData.gender) {
    const body = document.getElementById("onboardingBody");
    let hint = body.querySelector(".ob-validation-hint");
    if (!hint) {
      hint = document.createElement("p");
      hint.className = "ob-validation-hint";
      hint.textContent = "나이대 또는 성별 중 하나를 선택해 주세요.";
      body.appendChild(hint);
    }
    return;
  }
  if (currentStep === ONBOARDING_STEPS) {
    submitOnboarding();
    return;
  }
  renderStep(currentStep + 1);
}

function onboardingPrev() {
  if (currentStep > 1) renderStep(currentStep - 1);
}

function onboardingSkip() {
  onboardingData.referral_note = "";
  submitOnboarding();
}

async function submitOnboarding() {
  const nextBtn = document.getElementById("obNextBtn");
  const skipBtn = document.getElementById("obSkipBtn");
  if (nextBtn) { nextBtn.disabled = true; nextBtn.textContent = "저장 중..."; }
  if (skipBtn) skipBtn.disabled = true;

  try {
    const res = await fetch("/api/auth/onboarding", {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(onboardingData),
    });
    if (res.status === 401) {
      // 세션 없음 — 그냥 닫기 (로그아웃 상태에서 뜨는 경우)
      hideOnboarding();
      return;
    }
    if (!res.ok) throw new Error(`server_${res.status}`);
    hideOnboarding();
  } catch (err) {
    if (nextBtn) { nextBtn.disabled = false; nextBtn.textContent = "시작하기"; }
    if (skipBtn) skipBtn.disabled = false;
    if (typeof err === "object" && err?.message?.startsWith("server_")) {
      alert("저장 중 오류가 발생했어요. 다시 시도해주세요.");
    }
  }
}
