const surveyForm = document.getElementById("evalSurveyForm");
const surveyStatus = document.getElementById("surveyStatus");
const surveyDescription = document.getElementById("surveyDescription");
const surveyStats = document.getElementById("surveyStats");
const categorySelect = document.getElementById("categorySelect");
const submitSurveyBtn = document.getElementById("submitSurveyBtn");
const historyHint = document.getElementById("historyHint");
const mustIncludeHint = document.getElementById("mustIncludeHint");
const mustNotIncludeHint = document.getElementById("mustNotIncludeHint");
const attachmentsHint = document.getElementById("attachmentsHint");
const imageRefsHint = document.getElementById("imageRefsHint");

function setStatus(type, text) {
  if (!surveyStatus) {
    return;
  }
  surveyStatus.hidden = false;
  surveyStatus.className = `survey-status ${type}`;
  surveyStatus.textContent = text;
}

function renderStats(stats) {
  if (!surveyStats || !stats) {
    return;
  }
  const total = Number(stats.total || 0);
  const byCategory = stats.by_category || {};
  surveyStats.innerHTML = "";

  const items = [
    `총 ${total}개 응답`,
    `정답형 ${byCategory.factual || 0}`,
    `문맥형 ${byCategory.context || 0}`,
    `링크형 ${byCategory.link || 0}`,
    `이미지형 ${byCategory.image || 0}`,
  ];

  items.forEach((text) => {
    const chip = document.createElement("span");
    chip.className = "survey-chip";
    chip.textContent = text;
    surveyStats.appendChild(chip);
  });
}

async function loadSurveyConfig() {
  const resp = await fetch("/api/eval-survey/config", { method: "GET" });
  if (!resp.ok) {
    throw new Error(`config load failed: HTTP ${resp.status}`);
  }
  const data = await resp.json();
  const schema = data.schema || {};

  if (surveyDescription && schema.description) {
    surveyDescription.textContent = schema.description;
  }
  if (historyHint) {
    historyHint.textContent = schema.history_hint || "";
  }
  if (mustIncludeHint) {
    mustIncludeHint.textContent = schema.must_include_hint || "";
  }
  if (mustNotIncludeHint) {
    mustNotIncludeHint.textContent = schema.must_not_include_hint || "";
  }
  if (attachmentsHint) {
    attachmentsHint.textContent = schema.attachments_hint || "";
  }
  if (imageRefsHint) {
    imageRefsHint.textContent = schema.image_refs_hint || "";
  }

  categorySelect.innerHTML = "";
  (schema.categories || []).forEach((category) => {
    const option = document.createElement("option");
    option.value = category.id;
    option.textContent = `${category.label} (${category.id})`;
    categorySelect.appendChild(option);
  });

  renderStats(data.stats || {});
}

function readFormPayload() {
  const formData = new FormData(surveyForm);
  return {
    respondent: String(formData.get("respondent") || "").trim(),
    category: String(formData.get("category") || "").trim(),
    intent: String(formData.get("intent") || "").trim(),
    history_text: String(formData.get("history_text") || "").trim(),
    prompt: String(formData.get("prompt") || "").trim(),
    expected_text: String(formData.get("expected_text") || "").trim(),
    must_include_text: String(formData.get("must_include_text") || "").trim(),
    must_not_include_text: String(formData.get("must_not_include_text") || "").trim(),
    attachments_text: String(formData.get("attachments_text") || "").trim(),
    image_refs_text: String(formData.get("image_refs_text") || "").trim(),
    consent: formData.get("consent") === "on",
  };
}

async function submitSurvey(event) {
  event.preventDefault();
  const payload = readFormPayload();

  submitSurveyBtn.disabled = true;
  setStatus("loading", "제출 중...");

  try {
    const resp = await fetch("/api/eval-survey/submit", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await resp.json();
    if (!resp.ok) {
      throw new Error(data.detail || "제출 실패");
    }
    setStatus("ok", `저장 완료: ${data.submission_id}`);
    renderStats(data.stats || {});
    surveyForm.reset();
  } catch (error) {
    setStatus("error", `오류: ${error.message}`);
  } finally {
    submitSurveyBtn.disabled = false;
  }
}

if (surveyForm) {
  surveyForm.addEventListener("submit", submitSurvey);
}

loadSurveyConfig().catch((error) => {
  setStatus("error", `설문 설정 불러오기 실패: ${error.message}`);
});
