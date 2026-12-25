const app = document.getElementById("app");
let csrfToken = null;
async function ensureCsrf() {
  if (csrfToken) return csrfToken;
  const response = await fetch("/api/v1/auth/csrf");
  const data = await response.json();
  if (!response.ok) throw new Error(data.detail || "Could not create a secure session.");
  csrfToken = data.csrf_token;
  return csrfToken;
}
let interviewHistory = [];

async function renderSessionSidebar() {
  try {
    const status = await api("/api/v1/auth/me");
    const sidebar = document.getElementById("studio-sidebar");
    sidebar.innerHTML = `
      <div class="sidebar-brand"><span class="brand-mark">IS</span><div><strong>Interview Studio</strong><small>${status.mode === "demo" ? "Demo workspace" : "Practice workspace"}</small></div></div>
      ${status.mode === "demo"
        ? `<button class="new-interview-button" type="button" id="new-interview" disabled>Demo interview</button>`
        : `<button class="new-interview-button" type="button" id="new-interview"><span aria-hidden="true">+</span> New Interview</button>
           <div class="history-heading"><span>Interview history</span><span id="history-count"></span></div>
           <div class="history-list" id="history-list"><div class="history-loading">Loading history...</div></div>`}
      <div class="sidebar-profile">
        ${status.mode === "demo"
        ? `<div class="profile-avatar">DE</div><div class="profile-copy"><strong>Demo mode</strong><small>Temporary session</small></div>`
        : `<div class="profile-avatar">${escapeHtml(status.user.full_name).split(/\s+/).map(part => part[0]).join("").slice(0, 2).toUpperCase()}</div><div class="profile-copy"><strong>${escapeHtml(status.user.full_name)}</strong><small>${escapeHtml(status.user.email)}</small></div>`}
        <button class="sidebar-logout" type="button" id="auth-logout" title="${status.mode === "demo" ? "Finish demo" : "Log out"}" aria-label="${status.mode === "demo" ? "Finish demo" : "Log out"}">
          <span aria-hidden="true">↗</span>
        </button>
      </div>`;
    document.getElementById("auth-logout").addEventListener("click", async () => {
      try {
        await api("/api/v1/auth/logout", { method: "POST" });
      } finally {
        sessionStorage.removeItem("interviewPointer");
        localStorage.removeItem("interviewState");
        location.href = "/";
      }
    });
    const newButton = document.getElementById("new-interview");
    if (newButton && status.mode !== "demo") newButton.addEventListener("click", startNewInterview);
    if (status.mode === "user") loadInterviewHistory();
  } catch (_) {
    location.href = "/login";
  }
}

async function loadInterviewHistory() {
  const list = document.getElementById("history-list");
  if (!list) return;
  try {
    interviewHistory = await api("/api/v1/interviews/history");
    document.getElementById("history-count").textContent = String(interviewHistory.length);
    if (!interviewHistory.length) {
      list.innerHTML = `<div class="history-empty"><strong>No interviews yet</strong><span>Start a new interview to build your history.</span></div>`;
      return;
    }
    list.innerHTML = interviewHistory.map(item => {
      const status = item.status === "completed" ? "Completed" : ["in_progress", "evaluating"].includes(item.status) ? "In progress" : "Not started";
      const date = new Date(item.updated_at).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
      const selected = state.sessionId === item.id ? " selected" : "";
      return `<button class="history-item${selected}" type="button" data-history-id="${escapeHtml(item.id)}">
        <span class="history-item-top"><strong>${escapeHtml(item.target_role || "Interview")}</strong><span class="history-delete" data-delete-id="${escapeHtml(item.id)}" role="button" tabindex="0" title="Delete interview" aria-label="Delete interview">×</span></span>
        <span class="history-meta">${escapeHtml(date)} · ${escapeHtml(status)}</span>
        ${item.overall_score != null ? `<span class="history-score">${Math.round(item.overall_score)} score</span>` : `<span class="history-mode">${item.mode === "video" ? "Video" : "Text"}</span>`}
      </button>`;
    }).join("");
    list.querySelectorAll("[data-history-id]").forEach(button => {
      button.addEventListener("click", event => {
        if (event.target.closest("[data-delete-id]")) return;
        openHistoryItem(button.dataset.historyId);
      });
    });
    list.querySelectorAll("[data-delete-id]").forEach(button => {
      const deleteItem = event => {
        event.preventDefault?.();
        event.stopPropagation();
        deleteHistoryItem(button.dataset.deleteId);
      };
      button.addEventListener("click", deleteItem);
      button.addEventListener("keydown", event => {
        if (event.key === "Enter" || event.key === " ") deleteItem(event);
      });
    });
  } catch (error) {
    list.innerHTML = `<div class="history-error">${escapeHtml(error.message)}</div>`;
  }
}

async function openHistoryItem(sessionId) {
  try {
    const detail = await api(`/api/v1/interviews/history/${sessionId}`);
    state = {
      candidateId: detail.candidate?.id,
      resumeId: detail.resume?.id,
      sessionId: detail.session.id,
      mode: detail.session.mode,
      answers: detail.questions.filter(item => item.answer).map(item => ({ number: item.question_number, text: item.answer }))
    };
    save();
    closeSidebar();
    if (detail.session.status === "completed") {
      await resultsScreen();
    } else {
      await interviewScreen();
    }
    loadInterviewHistory();
  } catch (error) {
    app.innerHTML = card(`<h2>Interview unavailable</h2><div class="status error">${escapeHtml(error.message)}</div>`);
  }
}

async function deleteHistoryItem(sessionId) {
  if (!window.confirm("Delete this interview permanently? Your other interviews will remain saved.")) return;
  try {
    await api(`/api/v1/sessions/${sessionId}`, { method: "DELETE" });
    if (state.sessionId === sessionId) {
      state = {};
      save();
      setWelcome();
    }
    await loadInterviewHistory();
  } catch (error) {
    alert(error.message);
  }
}

function startNewInterview() {
  state = {};
  save();
  closeSidebar();
  setWelcome();
  loadInterviewHistory();
}

function closeSidebar() {
  document.getElementById("studio-sidebar").classList.remove("open");
  document.getElementById("sidebar-backdrop").classList.remove("open");
}

renderSessionSidebar();

document.getElementById("sidebar-toggle").addEventListener("click", () => {
  document.getElementById("studio-sidebar").classList.add("open");
  document.getElementById("sidebar-backdrop").classList.add("open");
});
document.getElementById("sidebar-backdrop").addEventListener("click", closeSidebar);
function loadState() {
  const savedPointer = sessionStorage.getItem("interviewPointer");
  if (savedPointer) return JSON.parse(savedPointer);
  const previousState = localStorage.getItem("interviewState");
  if (!previousState) return {};
  const previous = JSON.parse(previousState);
  const pointer = {};
  ["candidateId", "resumeId", "sessionId", "mode"].forEach(key => {
    if (previous[key]) pointer[key] = previous[key];
  });
  sessionStorage.setItem("interviewPointer", JSON.stringify(pointer));
  localStorage.removeItem("interviewState");
  return pointer;
}
let state = loadState();
let busy = false;
const welcomeMessage = "Hi! Welcome to Interview Studio. Let's get started. What's your name?";
const onboarding = { step: "name", messages: [], typing: false, videoAvailabilityLoading: false, error: "", profile: null, warning: null };

function save() {
  const pointer = {};
  ["candidateId", "resumeId", "sessionId", "mode"].forEach(key => {
    if (state[key]) pointer[key] = state[key];
  });
  sessionStorage.setItem("interviewPointer", JSON.stringify(pointer));
}
function escapeHtml(value) {
  const node = document.createElement("div");
  node.textContent = value ?? "";
  return node.innerHTML;
}
function card(content) { return `<div class="card">${content}</div>`; }
async function api(url, options = {}) {
  const method = (options.method || "GET").toUpperCase();
  if (method !== "GET" && method !== "HEAD") {
    const token = await ensureCsrf();
    options.headers = { ...(options.headers || {}), "X-CSRF-Token": token };
  }
  const response = await fetch(url, options);
  let data = {};
  try { data = await response.json(); } catch (_) { }
  if (!response.ok) throw new Error(data.detail || "The request failed. Please try again.");
  return data;
}

function pushMessage(role, text) {
  onboarding.messages.push({ role, text });
}

function renderOnboarding() {
  const step = { name: 1, recover: 1, role: 2, resume: 3, mode: 4, done: 4 }[onboarding.step];
  const messages = onboarding.messages.map(message => `
    <div class="chat-message ${message.role === "user" ? "user-message" : "ai-message"}">
      <span class="chat-avatar">${message.role === "user" ? "YOU" : "IS"}</span>
      <p>${escapeHtml(message.text)}</p>
    </div>
  `).join("");
  const modeOptions = onboarding.videoAvailabilityLoading ? "" : `
    <div class="chat-mode-options">
      <button class="mode-card" type="button" data-mode="text" ${busy ? "disabled" : ""}>
        <span class="mode-icon" aria-hidden="true">Aa</span><h3>Text Interview</h3><p>Answer questions by typing. Ready on any device.</p><span class="mode-cta">Choose text practice →</span>
      </button>
      <button class="mode-card ${onboarding.avatarStatus?.available ? "" : "unavailable"}" type="button" data-mode="video" ${busy || !onboarding.avatarStatus?.available ? "disabled" : ""}>
        <span class="mode-icon" aria-hidden="true">◉</span><h3>Video Interview</h3><p>${escapeHtml(onboarding.avatarStatus?.message || "Checking video availability...")}</p><span class="mode-cta">${onboarding.avatarStatus?.available ? "Choose video practice →" : "Text mode remains available"}</span>
      </button>
    </div>
    ${onboarding.profile ? `<div class="profile resume-preview"><strong>Resume profile</strong><p>${escapeHtml(onboarding.profile.summary || "Your resume has been analyzed.")}</p><div class="tag-list">${(onboarding.profile.skills || []).slice(0, 8).map(skill => `<span class="tag">${escapeHtml(skill)}</span>`).join("")}</div></div>` : ""}
    <button class="replace-resume" id="replace-resume" type="button" ${busy ? "disabled" : ""}>Upload a different resume</button>
  `;
  const composer = onboarding.step === "name" ? `
    <form class="chat-composer" id="name-form">
      <label class="sr-only" for="candidate-name">Your name</label>
      <input id="candidate-name" name="name" maxlength="100" autocomplete="name" placeholder="Type your name..." ${busy ? "disabled" : ""} required>
      <button class="button send-button" type="submit" ${busy ? "disabled" : ""}>${busy ? "Saving..." : "Send"}</button>
    </form>
  ` : onboarding.step === "recover" ? `
    <div class="chat-composer"><button class="button" id="retry-onboarding" type="button">Retry loading your saved progress</button></div>
  ` : onboarding.step === "role" ? `
    <form class="chat-composer" id="role-form">
      <label class="sr-only" for="target-role">Target role</label>
      <input id="target-role" name="target_role" maxlength="150" placeholder="e.g. Software Engineer" ${busy ? "disabled" : ""} required>
      <button class="button send-button" type="submit" ${busy ? "disabled" : ""}>${busy ? "Saving..." : "Send"}</button>
    </form>
  ` : onboarding.step === "resume" ? `
    <form class="chat-composer resume-composer" id="resume-form">
      <label class="file-picker" for="resume-file">
        <span class="file-icon" aria-hidden="true">+</span>
        <span><strong>${onboarding.filename ? escapeHtml(onboarding.filename) : "Choose a resume"}</strong><small>PDF or DOCX, up to 5 MB</small></span>
      </label>
      <input class="sr-only" id="resume-file" name="file" type="file" accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document" required>
      <label class="consent-check"><input type="checkbox" name="consent" required ${busy ? "disabled" : ""}><span>I consent to my resume being analyzed for interview practice.</span></label>
      <button class="button send-button" type="submit" ${busy ? "disabled" : ""}>${busy ? "Analyzing..." : "Upload resume"}</button>
    </form>
  ` : onboarding.step === "mode" ? modeOptions
    : `<div class="chat-composer"><div class="status">Preparing your interview...</div></div>`;

  app.innerHTML = `
    <section class="onboarding-card" aria-label="Interview onboarding">
      <header class="chat-header">
        <div class="chat-assistant-mark" aria-hidden="true">IS</div>
        <div class="chat-heading"><strong>Interview Studio</strong><span>Your interview coach</span></div>
        <div class="chat-progress" aria-hidden="true"><span>✦</span></div>
        <!--
        <div class="chat-progress"><span>Step ${step} of 4</span><div class="progress"><div class="progress-bar" style="width:${step * 25}%"></div></div></div>
        -->
      </header>
      <div class="chat-history" id="chat-history" aria-live="polite">
        ${messages}
        ${onboarding.videoAvailabilityLoading ? `<div class="chat-message ai-message"><span class="chat-avatar">IS</span><p>Checking which interview modes are available...</p></div>` : ""}
        ${onboarding.typing && !onboarding.videoAvailabilityLoading ? `<div class="chat-message ai-message typing-message"><span class="chat-avatar">IS</span><p aria-label="IS is typing"><i></i><i></i><i></i></p></div>` : ""}
        ${onboarding.uploadStatus ? `<div class="status chat-notice">${escapeHtml(onboarding.uploadStatus)}</div>` : ""}
        ${onboarding.warning ? `<div class="status chat-notice">${escapeHtml(onboarding.warning)}</div>` : ""}
      </div>
      ${onboarding.error ? `<div class="status error chat-error" role="alert">${escapeHtml(onboarding.error)}</div>` : ""}
      ${composer}
    </section>
  `;
  const history = document.getElementById("chat-history");
  history.scrollTop = history.scrollHeight;

  const nameForm = document.getElementById("name-form");
  if (nameForm) nameForm.addEventListener("submit", submitName);
  const retryOnboarding = document.getElementById("retry-onboarding");
  if (retryOnboarding) retryOnboarding.addEventListener("click", resumeOnboarding);
  const roleForm = document.getElementById("role-form");
  if (roleForm) roleForm.addEventListener("submit", submitRole);
  const resumeForm = document.getElementById("resume-form");
  if (resumeForm) {
    document.getElementById("resume-file").addEventListener("change", event => {
      onboarding.filename = event.target.files[0]?.name || "";
      const filename = document.querySelector(".file-picker strong");
      if (filename) filename.textContent = onboarding.filename || "Choose a resume";
    });
    resumeForm.addEventListener("submit", submitResume);
  }
  const replaceResume = document.getElementById("replace-resume");
  if (replaceResume) replaceResume.addEventListener("click", () => {
    state.resumeId = null;
    save();
    onboarding.messages = onboarding.messages.slice(0, 5);
    onboarding.profile = null;
    onboarding.warning = null;
    onboarding.filename = "";
    onboarding.step = "resume";
    renderOnboarding();
  });
  document.querySelectorAll("[data-mode]").forEach(button => {
    button.addEventListener("click", () => selectInterviewMode(button.dataset.mode));
  });
}

async function submitName(event) {
  event.preventDefault();
  if (busy) return;
  const name = new FormData(event.currentTarget).get("name").trim();
  if (!name) {
    onboarding.error = "Please enter your name.";
    renderOnboarding();
    return;
  }
  busy = true;
  onboarding.typing = true;
  onboarding.error = "";
  renderOnboarding();
  try {
    const candidate = await api("/api/v1/candidates/draft", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name })
    });
    state.candidateId = candidate.id;
    save();
    pushMessage("user", candidate.name);
    pushMessage("ai", `Nice to meet you, ${candidate.name}! Which job role are you preparing for?`);
    onboarding.step = "role";
  } catch (error) {
    onboarding.error = error.message;
  } finally {
    busy = false;
    onboarding.typing = false;
    renderOnboarding();
  }
}

async function submitRole(event) {
  event.preventDefault();
  if (busy) return;
  const targetRole = new FormData(event.currentTarget).get("target_role").trim();
  if (!targetRole) {
    onboarding.error = "Please enter the job role you're preparing for.";
    renderOnboarding();
    return;
  }
  busy = true;
  onboarding.typing = true;
  onboarding.error = "";
  renderOnboarding();
  try {
    const candidate = await api(`/api/v1/candidates/${state.candidateId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ target_role: targetRole })
    });
    pushMessage("user", candidate.target_role);
    pushMessage("ai", "Great! Now please upload your resume so I can personalize your interview questions.");
    onboarding.step = "resume";
  } catch (error) {
    onboarding.error = error.message;
  } finally {
    busy = false;
    onboarding.typing = false;
    renderOnboarding();
  }
}

async function submitResume(event) {
  event.preventDefault();
  if (busy) return;
  const formData = new FormData(event.currentTarget);
  const file = formData.get("file");
  if (!file || !file.name) {
    onboarding.error = "Choose a PDF or DOCX resume to continue.";
    renderOnboarding();
    return;
  }
  if (!formData.get("consent")) {
    onboarding.error = "Please consent to resume analysis before uploading.";
    renderOnboarding();
    return;
  }
  formData.set("consent", "true");
  formData.set("candidate_id", state.candidateId);
  busy = true;
  onboarding.typing = true;
  onboarding.error = "";
  onboarding.uploadStatus = "Uploading and analyzing your resume...";
  renderOnboarding();
  try {
    const resume = await api("/api/v1/resumes/upload", { method: "POST", body: formData });
    state.resumeId = resume.id;
    save();
    onboarding.profile = resume.profile;
    onboarding.warning = resume.warning;
    pushMessage("user", `Uploaded ${resume.original_filename}`);
    pushMessage("ai", "Your resume has been uploaded successfully!");
    pushMessage("ai", "How would you like to practice your interview?");
    onboarding.step = "mode";
    onboarding.avatarStatus = null;
  } catch (error) {
    onboarding.error = error.message;
  } finally {
    busy = false;
    onboarding.typing = false;
    onboarding.uploadStatus = "";
    if (onboarding.step === "mode") await checkVideoAvailability();
    else renderOnboarding();
  }
}

async function checkVideoAvailability() {
  onboarding.videoAvailabilityLoading = true;
  onboarding.typing = true;
  if (onboarding.step === "mode") renderOnboarding();
  try {
    onboarding.avatarStatus = await api("/api/v1/interviews/avatar-status");
  } catch (_) {
    onboarding.avatarStatus = {
      available: false,
      message: "Video availability couldn't be verified. Text mode remains available."
    };
  } finally {
    onboarding.videoAvailabilityLoading = false;
    onboarding.typing = false;
    if (onboarding.step === "mode") renderOnboarding();
  }
}

async function selectInterviewMode(mode) {
  if (busy || (mode === "video" && !onboarding.avatarStatus?.available)) return;
  busy = true;
  onboarding.typing = true;
  onboarding.error = "";
  pushMessage("user", mode === "text" ? "Text Interview" : "Video Interview");
  renderOnboarding();
  try {
    const session = await api("/api/v1/interviews", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ candidate_id: state.candidateId, resume_id: state.resumeId, mode })
    });
    state.sessionId = session.id;
    state.mode = mode;
    save();
    await api(`/api/v1/interviews/${session.id}/start`, { method: "POST" });
    loadInterviewHistory();
    pushMessage("ai", "Perfect! Let's begin your interview.");
    onboarding.step = "done";
    renderOnboarding();
    window.setTimeout(interviewScreen, 650);
  } catch (error) {
    if (state.sessionId) {
      pushMessage("ai", "Your interview is ready. Let's continue.");
      onboarding.step = "done";
      onboarding.error = "";
      renderOnboarding();
      window.setTimeout(interviewScreen, 650);
    } else {
      onboarding.messages.pop();
      onboarding.error = error.message;
      onboarding.step = "mode";
      onboarding.avatarStatus = onboarding.avatarStatus || { available: false, message: "Video availability has not been verified." };
      renderOnboarding();
    }
  } finally {
    busy = false;
    onboarding.typing = false;
  }
}

function setWelcome() {
  onboarding.messages = [{ role: "ai", text: welcomeMessage }];
  onboarding.step = "name";
  renderOnboarding();
}

async function resumeOnboarding() {
  onboarding.error = "";
  let candidate;
  try {
    candidate = await api(`/api/v1/candidates/${state.candidateId}`);
  } catch (error) {
    onboarding.error = error.message;
    onboarding.messages = [{ role: "ai", text: welcomeMessage }];
    onboarding.step = "recover";
    renderOnboarding();
    return;
  }
  onboarding.messages = [{ role: "ai", text: welcomeMessage }, { role: "user", text: candidate.name }];
  if (!candidate.target_role) {
    onboarding.messages.push({ role: "ai", text: `Nice to meet you, ${candidate.name}! Which job role are you preparing for?` });
    onboarding.step = "role";
    renderOnboarding();
    return;
  }
  onboarding.messages.push(
    { role: "ai", text: `Nice to meet you, ${candidate.name}! Which job role are you preparing for?` },
    { role: "user", text: candidate.target_role },
    { role: "ai", text: "Great! Now please upload your resume so I can personalize your interview questions." }
  );
  if (!state.resumeId) {
    onboarding.step = "resume";
    renderOnboarding();
    return;
  }
  try {
    const resume = await api(`/api/v1/resumes/${state.resumeId}`);
    onboarding.profile = resume.profile;
    onboarding.warning = resume.warning;
    onboarding.messages.push(
      { role: "user", text: `Uploaded ${resume.original_filename}` },
      { role: "ai", text: "Your resume has been uploaded successfully!" },
      { role: "ai", text: "How would you like to practice your interview?" }
    );
    onboarding.step = "mode";
    await checkVideoAvailability();
  } catch (error) {
    onboarding.error = error.message;
    state.resumeId = null;
    save();
    onboarding.step = "resume";
    renderOnboarding();
  }
}

async function interviewScreen() {
  if (!state.sessionId) return setWelcome();
  let session, question;
  try {
    session = await api(`/api/v1/interviews/${state.sessionId}`);
    state.mode = session.mode;
    if (session.status === "completed") return resultsScreen();
    if (session.mode === "video") return videoInterviewScreen();
    question = await api(`/api/v1/interviews/${state.sessionId}/current-question`);
  } catch (error) {
    app.innerHTML = card(`<h2>Interview unavailable</h2><div class="status error">${escapeHtml(error.message)}</div><div class="actions"><button class="button" onclick="location.reload()">Retry</button></div>`);
    return;
  }
  const answers = state.answers || [];
  const progress = Math.round((session.answered_count / session.question_count) * 100);
  app.innerHTML = card(`
    <span class="step">Question ${question.question_number} of ${session.question_count}</span>
    <div class="progress"><div class="progress-bar" style="width:${progress}%"></div></div>
    <div class="question"><h3>${escapeHtml(question.category)} • ${escapeHtml(question.competency)}</h3><p>${escapeHtml(question.question_text)}</p></div>
    <form id="answer-form" style="margin-top:16px">
      <div class="field"><label for="answer">Your answer</label><textarea id="answer" name="answer" maxlength="10000" required placeholder="Describe your answer with a clear example when possible..."></textarea></div>
      <div class="actions"><button class="button danger" type="button" id="end">End interview</button><button class="button" type="submit" id="submit-answer">Submit answer</button></div>
      <div id="message"></div>
    </form>
  `);
  document.getElementById("answer-form").addEventListener("submit", async event => {
    event.preventDefault();
    if (busy) return;
    busy = true;
    const text = new FormData(event.currentTarget).get("answer").trim();
    if (!text) {
      document.getElementById("message").innerHTML = `<div class="status error">Please enter an answer.</div>`;
      busy = false; return;
    }
    const button = document.getElementById("submit-answer");
    button.disabled = true;
    try {
      await api(`/api/v1/interviews/${state.sessionId}/answers`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question_id: question.id, answer_text: text })
      });
      answers.push({ number: question.question_number, text });
      state.answers = answers; save();
      const updated = await api(`/api/v1/interviews/${state.sessionId}`);
      if (updated.answered_count >= updated.question_count) completeScreen();
      else interviewScreen();
    } catch (error) {
      document.getElementById("message").innerHTML = `<div class="status error">${escapeHtml(error.message)}</div>`;
      button.disabled = false;
    } finally { busy = false; }
  });
  document.getElementById("end").onclick = async () => {
    if (!window.confirm("End this interview now and evaluate the answers submitted so far?")) return;
    completeScreen();
  };
}

async function videoInterviewScreen() {
  app.innerHTML = card(`
    <div class="video-interview-card">
      <div class="video-interview-heading">
        <div><span class="step">Video interview</span><h2>Interview in progress</h2></div>
        <span class="video-live-label"><span></span>Live</span>
      </div>
      <div class="avatar-panel video-avatar-panel">
        <div class="avatar-loading" id="avatar-status" role="status">Connecting to your Beyond Presence interviewer...</div>
        <iframe id="avatar-frame" title="Beyond Presence interview avatar" allow="camera; microphone; fullscreen" allowfullscreen></iframe>
      </div>
      <div class="video-interview-footer">
        <span>Enable your microphone and camera in the video when prompted.</span>
        <button class="button video-end-button" type="button" id="end-video">End interview</button>
      </div>
    </div>
  `);
  document.getElementById("end-video").onclick = endVideoInterview;
  try {
    const data = await api(`/api/v1/interviews/${state.sessionId}/avatar-session`, { method: "POST" });
    const status = document.getElementById("avatar-status");
    const frame = document.getElementById("avatar-frame");
    if (data.available && frame) {
      frame.src = data.url;
      if (status) status.textContent = data.message;
    } else if (status) {
      status.textContent = data.message || "The video interviewer is unavailable.";
    }
  } catch (error) {
    const status = document.getElementById("avatar-status");
    if (status) status.textContent = `Video interview unavailable: ${error.message}`;
  }
}

async function endVideoInterview() {
  if (busy) return;
  busy = true;
  app.innerHTML = card(`<span class="step">Finishing</span><h2>Ending your interview</h2><p class="lead">Please wait while we save the session.</p>`);
  try {
    await api(`/api/v1/interviews/${state.sessionId}/complete`, { method: "POST" });
    await resultsScreen();
  } catch (error) {
    app.innerHTML = card(`<h2>Could not end the interview</h2><div class="status error">${escapeHtml(error.message)}</div><div class="actions"><button class="button" id="retry-end">Try again</button></div>`);
    document.getElementById("retry-end").onclick = endVideoInterview;
  } finally {
    busy = false;
  }
}

async function completeScreen() {
  app.innerHTML = card(`<span class="step">Finalizing</span><h2>Evaluating your answers</h2><p class="lead">Please wait while we calculate rubric-based practice feedback.</p><div class="status" id="complete-status">Saving evaluation...</div>`);
  try {
    await api(`/api/v1/interviews/${state.sessionId}/complete`, { method: "POST" });
    resultsScreen();
  } catch (error) {
    app.innerHTML = card(`<h2>Evaluation needs a retry</h2><p class="lead">${escapeHtml(error.message)} Your submitted answers are saved.</p><div class="actions"><button class="button" id="retry">Retry evaluation</button></div>`);
    document.getElementById("retry").onclick = completeScreen;
  }
}

async function resultsScreen() {
  try {
    const session = await api(`/api/v1/interviews/${state.sessionId}`);
    state.mode = session.mode;
    if (session.mode === "video") {
      app.innerHTML = card(`
        <span class="step">Video interview complete</span>
        <h2>Thanks for practicing</h2>
        <div class="status" role="status">Results are not available in the free version.</div>
        <div class="actions"><button class="button" id="another">Start another practice</button><button class="button secondary" id="delete">Delete this session</button></div>
      `);
      document.getElementById("another").onclick = () => { state = {}; save(); setWelcome(); };
      document.getElementById("delete").onclick = async () => {
        if (!confirm("Delete this session and associated personal data?")) return;
        try { await api(`/api/v1/sessions/${state.sessionId}`, { method: "DELETE" }); state = {}; save(); setWelcome(); loadInterviewHistory(); } catch (error) { alert(error.message); }
      };
      return;
    }
    const result = await api(`/api/v1/interviews/${state.sessionId}/results`);
    const categoryHtml = Object.entries(result.categories).map(([name, score]) => `<div class="category"><strong>${escapeHtml(score.toFixed(1))}</strong><div>${escapeHtml(name)}</div></div>`).join("");
    const questions = result.question_feedback.map(item => `
      <div class="question-result"><strong>Q${item.question_number}: ${escapeHtml(item.question)}</strong>
      <p>Practice score: ${item.score}/100</p><p>${escapeHtml(item.feedback)}</p></div>`).join("");
    app.innerHTML = card(`
      <span class="step">${result.is_partial ? "Partial practice report" : "Practice report"}</span>
      <div class="score-hero"><div class="score-ring" style="--score:${Math.min(100, result.overall_score) * 3.6}deg"><span>${Math.round(result.overall_score)}</span></div>
      <div><h2 style="margin-bottom:6px">${result.score_label}</h2><p class="lead">${escapeHtml(result.disclaimer)}</p></div></div>
      <h3>Category scores</h3><div class="category-grid">${categoryHtml}</div>
      <div class="feedback-grid">
        <div class="feedback-list"><strong>Strengths</strong><ul>${result.strengths.map(x => `<li>${escapeHtml(x)}</li>`).join("")}</ul></div>
        <div class="feedback-list"><strong>Areas to improve</strong><ul>${result.improvements.map(x => `<li>${escapeHtml(x)}</li>`).join("")}</ul></div>
      </div>
      <h3>Question feedback</h3>${questions}
      <div class="feedback-list"><strong>Suggested topics to practise</strong><ul>${result.suggested_topics.map(x => `<li>${escapeHtml(x)}</li>`).join("")}</ul></div>
      <div class="actions"><button class="button" id="another">Start another practice</button><button class="button secondary" id="delete">Delete this session</button></div>
    `);
    document.getElementById("another").onclick = () => { state = {}; save(); setWelcome(); };
    document.getElementById("delete").onclick = async () => {
      if (!confirm("Delete this session and associated personal data?")) return;
      try { await api(`/api/v1/sessions/${state.sessionId}`, { method: "DELETE" }); state = {}; save(); setWelcome(); loadInterviewHistory(); } catch (error) { alert(error.message); }
    };
  } catch (error) {
    app.innerHTML = card(`<h2>Results unavailable</h2><div class="status error">${escapeHtml(error.message)}</div><div class="actions"><button class="button" onclick="location.reload()">Retry</button></div>`);
  }
}

if (state.sessionId) {
  api(`/api/v1/interviews/${state.sessionId}`).then(session => {
    if (session.status === "completed") resultsScreen();
    else interviewScreen();
  }).catch(error => {
    app.innerHTML = card(`<h2>Interview unavailable</h2><div class="status error">${escapeHtml(error.message)}</div><div class="actions"><button class="button" onclick="location.reload()">Retry</button></div>`);
  });
} else if (state.candidateId) resumeOnboarding();
else setWelcome();
