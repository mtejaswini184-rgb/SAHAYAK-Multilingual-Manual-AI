const LANG_CODES = {
    English: "en-IN",
    Hindi: "hi-IN",
    Telugu: "te-IN",
    Tamil: "ta-IN",
    Kannada: "kn-IN",
    Malayalam: "ml-IN"
};

let lastAnswer = "";
let lastQuestion = "";
let lastResult = null;
let activeController = null;
let activeRecognition = null;
let mediaRecorder = null;
let recordingStream = null;
let recordingChunks = [];
let isStopping = false;
let toastTimer = null;

const API_BASE = "";
const $ = (id) => document.getElementById(id);

function token() {
    return localStorage.getItem("sahayak_token") || "";
}

async function api(url, options = {}) {
    const headers = new Headers(options.headers || {});
    const authToken = token();
    if (authToken) headers.set("Authorization", `Bearer ${authToken}`);

    const targetUrl = url.startsWith("http://") || url.startsWith("https://")
        ? url
        : `${API_BASE}${url}`;
    const response = await fetch(targetUrl, { ...options, headers });

    if (response.status === 401) {
        localStorage.removeItem("sahayak_token");
        localStorage.removeItem("sahayak_user");
        window.location.href = "./login.html";
        throw new Error("Your session has expired. Please sign in again.");
    }

    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.detail || data.error || "Server request failed.");
    return data;
}

function escapeHtml(value) {
    return String(value ?? "").replace(/[&<>"']/g, (character) => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#039;"
    }[character]));
}

function showToast(message) {
    const toast = $("toast");
    toast.textContent = message;
    toast.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toast.classList.remove("show"), 2800);
}

function setStatus(message) {
    $("status").textContent = message || "";
}

function setSystemStatus(state) {
    const labels = {
        ready: "● Ready",
        process: "● Processing",
        done: "● Done",
        error: "● Error"
    };
    const status = $("ledStatus");
    status.textContent = labels[state] || labels.ready;
    status.className = `led-status ${state}`;

    ["ledReady", "ledProcess", "ledDone", "ledError"].forEach((id) => {
        $(id).className = "led-chip";
    });
    const map = { ready: "ledReady", process: "ledProcess", done: "ledDone", error: "ledError" };
    const active = $(map[state] || "ledReady");
    active.classList.add(state === "process" ? "process-active" : `${state}-active`);
}

function currentUser() {
    try { return JSON.parse(localStorage.getItem("sahayak_user") || "{}"); }
    catch { return {}; }
}

function setupUser() {
    const user = currentUser();
    const name = user.name || user.email?.split("@")[0] || "Operator";
    $("userName").textContent = name;
    $("userRole").textContent = user.role || "Operator";
    $("userAvatar").textContent = name.charAt(0).toUpperCase();

    const hour = new Date().getHours();
    $("greeting").textContent = hour < 12 ? `Good morning, ${name}` : hour < 18 ? `Good afternoon, ${name}` : `Good evening, ${name}`;
}

function switchView(view) {
    document.querySelectorAll(".view").forEach((element) => element.classList.remove("active-view"));
    const target = $(`${view}View`);
    if (target) target.classList.add("active-view");

    document.querySelectorAll(".nav-item[data-view]").forEach((button) => {
        button.classList.toggle("active", button.dataset.view === view);
    });

    if (view === "history") loadHistory();
    if (view === "manuals") renderManualPage();
    if (view === "saved") renderSavedAnswers();
}

function bindNavigation() {
    document.querySelectorAll(".nav-item[data-view]").forEach((button) => {
        button.addEventListener("click", () => switchView(button.dataset.view));
    });
    document.querySelectorAll("[data-view-target]").forEach((element) => {
        element.addEventListener("click", () => switchView(element.dataset.viewTarget));
    });
}

async function loadSystemStatus() {
    try {
        const data = await api("/api/system/status");
        $("systemBadge").textContent = "● Software mode";
        $("systemPanel").textContent = data.message || "SAHAYAK software services are online.";
    } catch {
        $("systemBadge").textContent = "● Software mode";
        $("systemPanel").textContent = "SAHAYAK is running as a software-only application.";
    }
}

async function loadManuals() {
    try {
        const manuals = await api("/api/manuals");
        const select = $("manual");
        const previous = select.value;
        select.innerHTML = "";

        if (!manuals.length) {
            const option = document.createElement("option");
            option.value = "";
            option.textContent = "No manual uploaded yet";
            select.appendChild(option);
        } else {
            manuals.forEach((manual) => {
                const option = document.createElement("option");
                option.value = manual.id;
                option.textContent = manual.filename;
                select.appendChild(option);
            });
            if (manuals.some((item) => String(item.id) === previous)) select.value = previous;
        }

        $("manualCount").textContent = manuals.length;
        $("manualSummary").textContent = `${manuals.length} approved manual${manuals.length === 1 ? "" : "s"}`;
        renderManualList(manuals);
        renderManualPage(manuals);
        updateConnectedManual();
    } catch (error) {
        showToast(error.message);
    }
}

function renderManualList(manuals) {
    const box = $("manualList");
    if (!manuals.length) {
        box.innerHTML = '<div class="empty-state">No manuals uploaded yet.</div>';
        return;
    }
    box.innerHTML = manuals.slice(0, 3).map((manual) => `
        <div class="manual-item">
            <div class="item-icon">▣</div>
            <div class="item-copy">
                <strong>${escapeHtml(manual.filename)}</strong>
                <span>Approved manual · ${formatDate(manual.uploaded_at)}</span>
            </div>
            <span class="plain-icon">•••</span>
        </div>
    `).join("");
}

function renderManualPage(manuals) {
    if (!manuals) {
        api("/api/manuals").then(renderManualPage).catch(() => {});
        return;
    }
    const box = $("manualsPageList");
    if (!manuals.length) {
        box.innerHTML = '<div class="empty-state">Upload your first approved PDF manual to begin.</div>';
        return;
    }
    box.innerHTML = manuals.map((manual) => `
        <article class="manual-page-card">
            <strong>${escapeHtml(manual.filename)}</strong>
            <span>${escapeHtml(manual.title || "Manual")} · Uploaded ${formatDate(manual.uploaded_at)}</span>
        </article>
    `).join("");
}

function formatDate(value) {
    if (!value) return "recently";
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return "recently";
    return date.toLocaleDateString(undefined, { day: "2-digit", month: "short", year: "numeric" });
}

async function uploadManual() {
    const file = $("pdf").files[0];
    if (!file) {
        showToast("Select a manual file first.");
        return;
    }
    const allowedExtensions = [".pdf", ".doc", ".docx", ".txt"];
    const extension = file.name.toLowerCase().slice(file.name.lastIndexOf("."));
    if (!allowedExtensions.includes(extension)) {
        showToast("Supported files: PDF, DOC, DOCX, TXT.");
        return;
    }

    const formData = new FormData();
    formData.append("file", file);
    $("uploadMsg").textContent = "Processing and indexing manual...";
    setSystemStatus("process");

    try {
        const result = await api("/api/manuals/upload", { method: "POST", body: formData });
        if (!result.ok) throw new Error(result.error || "Upload failed.");
        $("uploadMsg").textContent = `Uploaded and indexed: ${result.pages} section${result.pages === 1 ? "" : "s"}.`;
        showToast("Manual uploaded successfully.");
        setSystemStatus("done");
        await loadManuals();
    } catch (error) {
        $("uploadMsg").textContent = error.message;
        setSystemStatus("error");
    } finally {
        $("pdf").value = "";
    }
}

function updateConnectedManual() {
    const selected = $("manual").selectedOptions[0];
    $("connectedManualName").textContent = selected?.textContent || "No manual selected";
}

function clearAnswerBox() {
    $("answerBox").classList.add("hidden");
    $("answerText").textContent = "";
    $("sourceInfo").textContent = "";
}

async function ask(questionOverride = null) {
    if (activeController) return;

    const manual = $("manual").value;
    const question = (questionOverride ?? $("question").value).trim();
    const language = $("language").value;

    if (!manual) {
        showToast("Upload or select a manual first.");
        return;
    }
    if (!question) {
        showToast("Type a question or use Speak.");
        return;
    }

    $("question").value = question;
    lastQuestion = question;
    clearAnswerBox();
    setStatus("Reading the manual and finding the most relevant guidance...");
    setSystemStatus("process");
    $("askButton").disabled = true;
    $("stopButton").disabled = false;
    activeController = new AbortController();

    const formData = new FormData();
    formData.append("manual_id", manual);
    formData.append("question", question);
    formData.append("language", language);

    try {
        const result = await api("/api/chat", { method: "POST", body: formData, signal: activeController.signal });
        if (!result.ok) throw new Error(result.error || "Could not generate an answer.");

        lastAnswer = result.answer || "";
        lastResult = result;
        $("answerText").textContent = lastAnswer;
        $("confidenceBadge").textContent = result.confidence != null ? `Confidence ${result.confidence}` : "Manual grounded";
        $("sourceInfo").textContent = `Source: ${$("manual").selectedOptions[0]?.textContent || "manual"} · Page ${result.source_page ?? "not available"}`;
        $("answerBox").classList.remove("hidden");
        $("safetyNote").classList.toggle("hidden", !looksSafetyCritical(question, lastAnswer));
        if (!$("safetyNote").classList.contains("hidden")) $("safetyNote").textContent = "⚠ Follow the approved procedure and stop if a safety condition is unclear.";
        setStatus(`Answer generated in ${language}.`);
        setSystemStatus("done");
        appendMiniChat(question, lastAnswer, language);
        await loadHistory();
    } catch (error) {
        if (error.name === "AbortError") {
            setStatus("Operation stopped.");
            setSystemStatus("ready");
        } else {
            setStatus(error.message);
            setSystemStatus("error");
        }
    } finally {
        activeController = null;
        $("askButton").disabled = false;
    }
}

function looksSafetyCritical(question, answer) {
    const text = `${question} ${answer}`.toLowerCase();
    return /(lockout|safety|hazard|emergency|isolat|warning|danger|ppe|energ|stop)/.test(text);
}

function appendMiniChat(question, answer, language) {
    const box = $("miniChat");
    if (!box) return;
    const time = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    box.innerHTML += `
        <div class="chat-message user">${escapeHtml(question)}<span class="chat-time">${time} · ${escapeHtml(language)}</span></div>
        <div class="chat-message assistant">${escapeHtml(answer)}<span class="chat-time">Manual grounded</span></div>
    `;
    box.scrollTop = box.scrollHeight;
}

function startVoice() {
    const language = $("language").value;
    const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;

    if (activeRecognition) {
        activeRecognition.stop();
        activeRecognition = null;
        $("voiceButton").textContent = "🎙 Speak";
        setStatus("Voice input stopped.");
        setSystemStatus("ready");
        return;
    }

    if (Recognition) {
        const recognition = new Recognition();
        activeRecognition = recognition;
        recognition.lang = LANG_CODES[language] || "en-IN";
        recognition.continuous = false;
        recognition.interimResults = true;
        recognition.maxAlternatives = 1;

        $("voiceButton").textContent = "■ Stop";
        $("inputHint").textContent = `Listening in ${language}...`;
        setStatus(`🎙 Listening in ${language}. Speak now.`);
        setSystemStatus("process");

        recognition.onresult = (event) => {
            let text = "";
            for (let i = event.resultIndex; i < event.results.length; i += 1) text += event.results[i][0].transcript;
            $("question").value = text.trim();
            $("inputHint").textContent = `Voice input · ${language}`;
        };

        recognition.onerror = (event) => {
            activeRecognition = null;
            $("voiceButton").textContent = "🎙 Speak";
            $("inputHint").textContent = "Voice input ready";
            setSystemStatus("error");
            setStatus(event.error === "not-allowed" ? "Microphone permission was denied." : `Speech recognition failed: ${event.error}`);
        };

        recognition.onend = () => {
            activeRecognition = null;
            $("voiceButton").textContent = "🎙 Speak";
            $("inputHint").textContent = "Voice input ready";
            if ($("question").value.trim()) {
                setSystemStatus("ready");
                setStatus("Voice question captured. Press Ask to submit it.");
            }
        };

        try { recognition.start(); }
        catch (error) { fallbackRecorder(language); }
        return;
    }

    fallbackRecorder(language);
}

async function fallbackRecorder(language) {
    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
        setSystemStatus("error");
        setStatus("Voice input is not supported in this browser. Use text input or Chrome/Edge.");
        return;
    }

    try {
        recordingStream = await navigator.mediaDevices.getUserMedia({ audio: true });
        recordingChunks = [];
        mediaRecorder = new MediaRecorder(recordingStream);
        mediaRecorder.ondataavailable = (event) => { if (event.data.size) recordingChunks.push(event.data); };
        mediaRecorder.onstop = () => processRecordedVoice(language);
        mediaRecorder.start();
        $("voiceButton").textContent = "■ Stop & process";
        $("inputHint").textContent = `Recording ${language}...`;
        setStatus(`🎙 Recording in ${language}. Press Stop & process when finished.`);
        setSystemStatus("process");
    } catch (error) {
        setSystemStatus("error");
        setStatus(`Microphone error: ${error.message}`);
    }
}

function stopVoice() {
    if (activeRecognition) {
        activeRecognition.stop();
        activeRecognition = null;
        $("voiceButton").textContent = "🎙 Speak";
        setStatus("Voice input stopped.");
        setSystemStatus("ready");
    }
    if (mediaRecorder && mediaRecorder.state !== "inactive") mediaRecorder.stop();
}

async function processRecordedVoice(language) {
    recordingStream?.getTracks().forEach((track) => track.stop());
    recordingStream = null;
    const blob = new Blob(recordingChunks, { type: mediaRecorder?.mimeType || "audio/webm" });
    mediaRecorder = null;
    recordingChunks = [];

    if (blob.size < 1000) {
        setSystemStatus("error");
        setStatus("The recording was too short. Speak for at least 2 seconds.");
        return;
    }

    const formData = new FormData();
    formData.append("audio", blob, "voice.webm");
    formData.append("language", language);
    setStatus(`Transcribing ${language} speech locally...`);

    try {
        const result = await api("/api/transcribe", { method: "POST", body: formData });
        if (!result.ok) throw new Error(result.error || "Voice transcription failed.");
        $("question").value = result.text;
        $("inputHint").textContent = `Voice input · ${language}`;
        setStatus(`Heard (${language}). Review the question and press Ask.`);
        setSystemStatus("ready");
    } catch (error) {
        setSystemStatus("error");
        setStatus(error.message);
    }
}

function stopEverything() {
    isStopping = true;
    if (activeController) activeController.abort();
    if (activeRecognition) {
        try { activeRecognition.stop(); } catch {}
        activeRecognition = null;
    }
    if (mediaRecorder && mediaRecorder.state !== "inactive") mediaRecorder.stop();
    recordingStream?.getTracks().forEach((track) => track.stop());
    recordingStream = null;
    mediaRecorder = null;
    if ("speechSynthesis" in window) speechSynthesis.cancel();
    $("voiceButton").textContent = "🎙 Speak";
    $("inputHint").textContent = "Input ready";
    setStatus("Operation stopped.");
    setSystemStatus("ready");
    setTimeout(() => { isStopping = false; }, 50);
}

function readAnswer() {
    if (!lastAnswer) {
        showToast("Generate an answer first.");
        return;
    }
    if (!("speechSynthesis" in window)) {
        showToast("Text-to-speech is not available in this browser.");
        return;
    }
    speechSynthesis.cancel();
    const language = $("language").value;
    const wanted = LANG_CODES[language] || "en-IN";
    const voices = speechSynthesis.getVoices();
    const voice = voices.find((item) => item.lang.toLowerCase() === wanted.toLowerCase()) || voices.find((item) => item.lang.toLowerCase().startsWith(wanted.slice(0, 2)));
    const utterance = new SpeechSynthesisUtterance(lastAnswer);
    utterance.lang = wanted;
    if (voice) utterance.voice = voice;
    utterance.onstart = () => setStatus(`🔊 Reading the answer in ${language}.`);
    utterance.onend = () => setStatus("Answer reading complete.");
    speechSynthesis.speak(utterance);
}

async function loadHistory() {
    try {
        const history = await api("/api/history");
        renderHistory(history);
        renderRecentQuestions(history);
        return history;
    } catch (error) {
        console.error(error);
        return [];
    }
}

function renderHistory(history) {
    const box = $("history");
    if (!history.length) {
        box.innerHTML = '<div class="empty-state">No questions yet. Your manual-backed conversations will appear here.</div>';
        return;
    }
    box.innerHTML = history.map((item) => `
        <article class="history-card">
            <div class="history-question">Q · ${escapeHtml(item.question)}</div>
            <div class="history-answer">A · ${escapeHtml(item.answer)}</div>
            <div class="history-meta">${escapeHtml(item.filename || "Manual")} · ${escapeHtml(item.language || "English")} · Page ${item.source_page || "-"} · ${formatDate(item.created_at)}</div>
        </article>
    `).join("");
}

function renderRecentQuestions(history) {
    const box = $("recentQuestions");
    if (!history.length) {
        box.innerHTML = '<div class="empty-state">No recent questions.</div>';
        return;
    }
    box.innerHTML = history.slice(0, 3).map((item) => `
        <button class="recent-item" type="button" data-question-id="${item.id}">
            <span class="item-icon">?</span>
            <span class="item-copy">
                <strong>${escapeHtml(item.question)}</strong>
                <span>${escapeHtml(item.filename || "Manual")} · ${escapeHtml(item.language || "English")}</span>
            </span>
        </button>
    `).join("");

    box.querySelectorAll("[data-question-id]").forEach((button) => {
        button.addEventListener("click", async () => {
            const item = history.find((entry) => String(entry.id) === button.dataset.questionId);
            if (!item) return;
            switchView("home");
            $("question").value = item.question;
            $("language").value = item.language || "English";
            const manualOptions = [...$("manual").options];
            const match = manualOptions.find((option) => option.textContent === item.filename);
            if (match) $("manual").value = match.value;
            updateConnectedManual();
        });
    });
}

async function clearHistory() {
    if (!confirm("Clear your conversation history? This cannot be undone.")) return;
    try {
        await api("/api/history", { method: "DELETE" });
        showToast("Conversation history cleared.");
        await loadHistory();
    } catch (error) {
        showToast(error.message);
    }
}

function savedAnswers() {
    try { return JSON.parse(localStorage.getItem("sahayak_saved_answers") || "[]"); }
    catch { return []; }
}

function saveAnswer() {
    if (!lastAnswer) {
        showToast("Generate an answer first.");
        return;
    }
    const saved = savedAnswers();
    saved.unshift({ question: lastQuestion, answer: lastAnswer, language: $("language").value, source: $("sourceInfo").textContent, savedAt: new Date().toISOString() });
    localStorage.setItem("sahayak_saved_answers", JSON.stringify(saved.slice(0, 30)));
    showToast("Answer saved.");
}

function renderSavedAnswers() {
    const box = $("savedAnswers");
    const saved = savedAnswers();
    if (!saved.length) {
        box.innerHTML = '<div class="empty-state">No saved answers yet. Use “Save answer” after generating useful guidance.</div>';
        return;
    }
    box.innerHTML = saved.map((item) => `
        <article class="saved-card">
            <strong>Q · ${escapeHtml(item.question)}</strong>
            <span>${escapeHtml(item.language)} · ${escapeHtml(item.source || "Manual source")}</span>
            <div class="saved-answer-text">${escapeHtml(item.answer)}</div>
        </article>
    `).join("");
}

function copyAnswer() {
    if (!lastAnswer) return showToast("Generate an answer first.");
    navigator.clipboard.writeText(lastAnswer).then(() => showToast("Answer copied to clipboard.")).catch(() => showToast("Could not copy the answer."));
}

function openModal(title, html) {
    $("modalTitle").textContent = title;
    $("modalContent").innerHTML = html;
    $("modal").classList.remove("hidden");
}

function closeModal() { $("modal").classList.add("hidden"); }

function bindUI() {
    bindNavigation();

    $("askButton").addEventListener("click", () => ask());
    $("voiceButton").addEventListener("click", startVoice);
    $("stopButton").addEventListener("click", stopEverything);
    $("readButton").addEventListener("click", readAnswer);
    $("saveAnswerButton").addEventListener("click", saveAnswer);
    $("copyButton").addEventListener("click", copyAnswer);
    $("clearHistoryButton").addEventListener("click", clearHistory);
    $("refreshHistoryButton").addEventListener("click", loadHistory);
    $("manual").addEventListener("change", updateConnectedManual);
    $("uploadTrigger").addEventListener("click", () => $("pdf").click());
    $("manualUploadPageButton").addEventListener("click", () => $("pdf").click());
    $("pdf").addEventListener("change", uploadManual);

    document.querySelectorAll(".suggestion").forEach((button) => {
        button.addEventListener("click", () => {
            $("question").value = button.dataset.question;
            ask(button.dataset.question);
        });
    });

    $("followupButton").addEventListener("click", () => {
        const value = $("followupInput").value.trim();
        if (!value) return;
        $("followupInput").value = "";
        switchView("home");
        $("question").value = value;
        ask(value);
    });
    $("followupInput").addEventListener("keydown", (event) => {
        if (event.key === "Enter") $("followupButton").click();
    });

    $("logoutButton").addEventListener("click", logout);
    $("signoutLink").addEventListener("click", logout);
    $("helpButton").addEventListener("click", () => openModal("Help & training", `<p><strong>1. Select a manual.</strong><br>Choose an approved manual or upload a PDF.</p><p><strong>2. Ask a question.</strong><br>Type it or use Speak. Choose the language you want for the answer.</p><p><strong>3. Review the answer.</strong><br>Sahayak retrieves relevant manual content before responding. Use Listen or Save answer when needed.</p>`));
    $("safetyButton").addEventListener("click", () => openModal("Safety contacts", `<p>For real workplace incidents, always follow your plant's emergency procedure and contact the responsible supervisor or safety officer.</p><p>Sahayak is a manual-grounded assistant and should not replace emergency instructions or professional safety judgment.</p>`));
    $("modalClose").addEventListener("click", closeModal);
    $("modal").addEventListener("click", (event) => { if (event.target === $("modal")) closeModal(); });
    $("notificationButton").addEventListener("click", () => showToast("No new notifications."));
    $("miniMenuButton").addEventListener("click", () => showToast("Assistant is connected to the selected manual."));

    $("question").addEventListener("keydown", (event) => {
        if ((event.ctrlKey || event.metaKey) && event.key === "Enter") ask();
    });
}

async function logout() {
    try { await api("/api/auth/logout", { method: "POST" }); } catch {}
    localStorage.removeItem("sahayak_token");
    localStorage.removeItem("sahayak_user");
    window.location.href = "./login.html";
}

async function init() {
    if (!token()) {
        window.location.href = "./login.html";
        return; 
    }

    setupUser();
    bindUI();
    setSystemStatus("ready");
    await Promise.all([loadSystemStatus(), loadManuals(), loadHistory()]);
    $("inputHint").textContent = "Text input ready · Ctrl/Cmd + Enter to ask";
}

init();
