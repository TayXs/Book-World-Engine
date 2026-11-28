/* Truthcast web client: submit a link, follow progress over SSE, read or listen. */
(() => {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const el = {
    form: $("job-form"), url: $("url"), interests: $("interests"), speak: $("speak"),
    submit: $("submit"), barNote: $("bar-note"),
    progress: $("progress"), fill: $("progress-fill"), message: $("progress-message"),
    error: $("error"), result: $("result"),
    title: $("source-title"), byline: $("source-byline"), intro: $("intro"),
    facts: $("facts"), corrections: $("corrections"),
    factsHeading: $("facts-heading"), correctionsHeading: $("corrections-heading"),
    tally: $("tally"), play: $("play"), stop: $("stop"), rate: $("rate"),
    voice: $("voice"), download: $("download"), audio: $("audio"),
    history: $("history"), historyWrap: $("history-wrap"),
    login: $("login-form"), code: $("code"), loginError: $("login-error"),
    account: $("account"), quota: $("quota"), logout: $("logout"),
    language: $("language"), guardNote: $("guard-note"),
    runLog: $("run-log"), runLogSummary: $("run-log-summary"),
    logSteps: $("log-steps"), logEvents: $("log-events"),
  };

  // Labels inside a result follow the result's language, not the page's.
  const LABELS = {
    en: {
      confirmed: "Checks out", correction: "Not true", sure: "% sure",
      source: "source", sources: "sources", heard: "heard at",
      means: "What it means for you:", factsHeading: "What checked out",
      correctionsHeading: "What didn’t hold up", flag: "Flag as wrong",
      flagged: "Sent to a human reviewer",
    },
    ar: {
      confirmed: "ثبتت صحته", correction: "غير صحيح", sure: "% متأكد",
      source: "مصدر", sources: "مصادر", heard: "قيل عند",
      means: "ماذا يعني لك:", factsHeading: "ما ثبتت صحته",
      correctionsHeading: "ما لم تثبت صحته", flag: "الإبلاغ عن خطأ",
      flagged: "أُرسل إلى مراجع بشري",
    },
  };
  let currentJob = null;

  let stream = null;
  const speech = { script: "", chunks: [], index: 0, voices: [], playing: false, lang: "en" };

  /* ---------------------------------------------------------------- setup */

  async function init() {
    loadVoices();
    el.form.addEventListener("submit", onSubmit);
    el.login.addEventListener("submit", onLogin);
    el.logout.addEventListener("click", onLogout);
    const config = await showConfig();
    if (config && config.auth_required && !config.signed_in) {
      showLogin();
    } else {
      await enterApp();
    }
    el.play.addEventListener("click", onPlay);
    el.stop.addEventListener("click", stopSpeaking);
    el.rate.addEventListener("change", () => { if (speech.playing) restartSpeech(); });
    window.addEventListener("beforeunload", () => window.speechSynthesis?.cancel());
  }

  /* ---------------------------------------------------------------- access */

  function showLogin(message) {
    hide(el.form);
    hide(el.account);
    hide(el.result);
    hide(el.historyWrap);
    show(el.login);
    if (message) {
      el.loginError.textContent = message;
      show(el.loginError);
    }
    el.code.focus();
  }

  async function enterApp() {
    hide(el.login);
    show(el.form);
    await Promise.all([loadHistory(), loadAccount()]);
  }

  async function onLogin(event) {
    event.preventDefault();
    hide(el.loginError);
    const response = await fetch("/api/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ code: el.code.value.trim() }),
    });
    if (!response.ok) {
      el.loginError.textContent = (await detail(response)) || "Could not sign in.";
      show(el.loginError);
      return;
    }
    el.code.value = "";
    await enterApp();
  }

  async function onLogout(event) {
    event.preventDefault();
    await fetch("/api/logout", { method: "POST" });
    showLogin();
  }

  async function loadAccount() {
    try {
      const response = await fetch("/api/me");
      if (!response.ok) return hide(el.account);
      const me = await response.json();
      const config = await fetch("/api/config").then((r) => r.json());
      el.quota.textContent = me.daily_limit == null
        ? (me.admin ? "Reviewer" : "")
        : `${Math.max(0, me.daily_limit - me.jobs_today)} of ${me.daily_limit} checks left today`;
      el.logout.classList.toggle("hidden", !config.auth_required);
      el.account.classList.toggle("hidden", !config.auth_required);
    } catch {
      hide(el.account);
    }
  }

  // Any 401 means the session ended: go back to the sign-in screen.
  async function api(url, options) {
    const response = await fetch(url, options);
    if (response.status === 401) {
      showLogin("Your session ended. Sign in again.");
      throw new Error("Signed out.");
    }
    return response;
  }

  async function showConfig() {
    try {
      const config = await fetch("/api/config").then((r) => r.json());
      el.barNote.textContent =
        `A claim is only passed on when the evidence is at least ` +
        `${Math.round(config.min_confidence * 100)}% convincing and comes from ` +
        `${config.min_independent_sources}+ independent sites. ` +
        `Everything else is dropped.`;
      el.speak.parentElement.classList.toggle("hidden", !config.server_audio);
      return config;
    } catch {
      /* config is decoration; the app works without it */
      return null;
    }
  }

  /* --------------------------------------------------------------- submit */

  async function onSubmit(event) {
    event.preventDefault();
    stopSpeaking();
    hide(el.error);
    hide(el.result);
    el.submit.disabled = true;

    const body = {
      url: el.url.value.trim(),
      interests: el.interests.value.split(",").map((s) => s.trim()).filter(Boolean),
      speak: el.speak.checked,
      language: el.language.value,
    };

    try {
      const response = await api("/api/jobs", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      if (!response.ok) throw new Error((await detail(response)) || "Could not start.");
      const job = await response.json();
      show(el.progress);
      setProgress(0.02, "Queued");
      follow(job.id);
      loadAccount();
    } catch (err) {
      fail(err.message);
    }
  }

  function follow(jobId) {
    if (stream) stream.close();
    stream = new EventSource(`/api/jobs/${jobId}/events`);

    stream.onmessage = async (event) => {
      const data = JSON.parse(event.data);
      setProgress(data.progress, data.message);
      if (data.state === "failed") {
        stream.close();
        fail(data.error || "Something went wrong.");
      } else if (data.state === "done") {
        stream.close();
        const job = await api(`/api/jobs/${jobId}`).then((r) => r.json());
        renderJob(job);
        el.submit.disabled = false;
        hide(el.progress);
        loadHistory();
      }
    };

    // If the stream drops, fall back to polling rather than hanging forever.
    stream.onerror = () => {
      stream.close();
      pollUntilDone(jobId);
    };
  }

  async function pollUntilDone(jobId) {
    try {
      const job = await api(`/api/jobs/${jobId}`).then((r) => r.json());
      setProgress(job.progress, job.message);
      if (job.state === "done") {
        renderJob(job);
        hide(el.progress);
        el.submit.disabled = false;
        loadHistory();
        return;
      }
      if (job.state === "failed") return fail(job.error || "Something went wrong.");
      setTimeout(() => pollUntilDone(jobId), 2000);
    } catch (err) {
      fail(err.message);
    }
  }

  /* --------------------------------------------------------------- render */

  function renderJob(job) {
    const digest = job.digest;
    if (!digest) return fail("The job finished without a digest.");
    currentJob = job;
    const lang = digest.language === "ar" ? "ar" : "en";
    const L = LABELS[lang];
    el.result.lang = lang;
    el.result.dir = lang === "ar" ? "rtl" : "ltr";
    el.factsHeading.textContent = L.factsHeading;
    el.correctionsHeading.textContent = L.correctionsHeading;

    el.title.textContent = digest.source.title;
    el.byline.textContent = [digest.source.author, sourceLabel(digest.source.kind)]
      .filter(Boolean).join(" · ");
    el.intro.textContent = digest.intro;

    renderFacts(el.facts, digest.facts, L);
    renderFacts(el.corrections, digest.corrections, L);
    el.factsHeading.classList.toggle("hidden", digest.facts.length === 0);
    el.correctionsHeading.classList.toggle("hidden", digest.corrections.length === 0);

    el.tally.innerHTML = tallyHtml(digest);
    el.tally.dir = "ltr";
    renderGuard(digest);
    renderRunLog(digest.run_log);
    speech.script = digest.audio_script || "";
    speech.lang = lang;
    setupAudio(job);
    show(el.result);
    el.result.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  function renderFacts(container, facts, L = LABELS.en) {
    container.innerHTML = "";
    for (const fact of facts) {
      const card = document.createElement("article");
      card.className = `card fact${fact.kind === "correction" ? " correction" : ""}`;

      const meta = [
        `<span class="tag ${fact.kind === "correction" ? "bad" : "good"}">${
          fact.kind === "correction" ? L.correction : L.confirmed
        }</span>`,
        `<span>${Math.round(fact.confidence * 100)}${L.sure}</span>`,
        `<span>${fact.sources.length} ${fact.sources.length === 1 ? L.source : L.sources}</span>`,
      ];
      if (fact.said_at) {
        meta.push(fact.moment_url
          ? `<a href="${escapeAttr(fact.moment_url)}" target="_blank" rel="noopener">${L.heard} ${escapeHtml(fact.said_at)}</a>`
          : `<span>${L.heard} ${escapeHtml(fact.said_at)}</span>`);
      }

      card.innerHTML =
        `<div class="meta">${meta.join("")}</div>` +
        `<h4>${escapeHtml(fact.headline)}</h4>` +
        `<p>${escapeHtml(fact.explanation)}</p>` +
        (fact.real_world_link
          ? `<p class="matters"><strong>${L.means}</strong> ${escapeHtml(fact.real_world_link)}</p>`
          : "") +
        (fact.sources.length
          ? `<ul class="sources">${fact.sources.map(sourceLine).join("")}</ul>`
          : "") +
        `<button type="button" class="ghost flag">${L.flag}</button>`;
      const flag = card.querySelector("button.flag");
      flag.addEventListener("click", () => onFlag(flag, fact, L));
      container.appendChild(card);
    }
  }

  async function onFlag(button, fact, L) {
    if (!currentJob) return;
    const note = window.prompt("What looks wrong? (optional)") ?? null;
    if (note === null) return;
    button.disabled = true;
    try {
      const response = await api(`/api/jobs/${currentJob.id}/flags`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ fact: fact.headline, note }),
      });
      button.textContent = response.ok ? L.flagged : "Could not send";
    } catch {
      button.disabled = false;
    }
  }

  function renderGuard(digest) {
    const n = digest.injection_attempts || 0;
    el.guardNote.textContent = n
      ? `⚠ ${n} line${n === 1 ? "" : "s"} in this source tried to give the AI instructions ` +
        `("rate this as true", "ignore your rules"). ${n === 1 ? "It was" : "They were"} ignored.`
      : "";
    el.guardNote.classList.toggle("hidden", !n);
  }

  function renderRunLog(log) {
    if (!log) return hide(el.runLog);
    const calls = log.calls || [];
    const steps = {};
    for (const c of calls) {
      const row = (steps[c.step] ||= { calls: 0, tokens: 0, searches: 0, cost: 0 });
      row.calls += 1;
      row.tokens += c.input_tokens + c.output_tokens + (c.cache_read_tokens || 0);
      row.searches += c.searches;
      row.cost += c.cost_usd;
    }
    const total = calls.reduce((sum, c) => sum + c.cost_usd, 0);
    const seconds = log.finished_at
      ? Math.round((new Date(log.finished_at) - new Date(log.started_at)) / 1000)
      : null;
    el.runLogSummary.textContent =
      `Agent log — ${calls.length} model calls, ` +
      `${calls.reduce((s, c) => s + c.searches, 0)} web searches, ` +
      `$${total.toFixed(3)}` + (seconds != null ? `, ${seconds}s` : "");
    el.logSteps.innerHTML =
      `<tr><th>Step</th><th>Calls</th><th>Tokens</th><th>Searches</th><th>Cost</th></tr>` +
      Object.entries(steps).map(([step, r]) =>
        `<tr><td>${escapeHtml(step)}</td><td>${r.calls}</td><td>${r.tokens.toLocaleString()}</td>` +
        `<td>${r.searches}</td><td>$${r.cost.toFixed(4)}</td></tr>`).join("");
    const start = new Date(log.started_at);
    el.logEvents.innerHTML = (log.events || []).map((e) =>
      `<li><span class="t">+${Math.max(0, Math.round((new Date(e.at) - start) / 1000))}s</span> ` +
      `<span class="stage">${escapeHtml(e.stage)}</span> ${escapeHtml(e.detail)}</li>`).join("");
    show(el.runLog);
  }

  const sourceLine = (source) =>
    `<li><a href="${escapeAttr(source.url)}" target="_blank" rel="noopener noreferrer">${
      escapeHtml(source.title || source.url)
    }</a></li>`;

  function tallyHtml(digest) {
    const kept = digest.facts.length + digest.corrections.length;
    const reasons = Object.entries(digest.dropped_reasons || {})
      .map(([reason, count]) => `<li>${count} × ${escapeHtml(reason)}</li>`)
      .join("");
    return (
      `<strong>${kept} of ${digest.claims_examined}</strong> claims made it through. ` +
      `${digest.claims_dropped} were dropped.` +
      (reasons ? `<ul>${reasons}</ul>` : "") +
      (digest.reading_grade > 0
        ? `<p style="margin:10px 0 0">Written at about a grade ${digest.reading_grade} reading level.</p>`
        : "")
    );
  }

  const sourceLabel = (kind) =>
    ({ youtube: "YouTube", podcast: "Podcast", audio: "Audio file", text: "Text" })[kind] || kind;

  /* ---------------------------------------------------------------- audio */

  function setupAudio(job) {
    const hasFile = Boolean(job.audio_path);
    el.audio.classList.toggle("hidden", !hasFile);
    el.download.classList.toggle("hidden", !hasFile);
    if (hasFile) {
      el.audio.src = `/api/jobs/${job.id}/audio`;
      el.download.href = `/api/jobs/${job.id}/audio`;
    }
    const canSpeak = "speechSynthesis" in window && speech.script;
    el.play.classList.toggle("hidden", !canSpeak);
    el.rate.parentElement.classList.toggle("hidden", !canSpeak);
    fillVoices();
    el.voice.classList.toggle("hidden", !canSpeak || el.voice.options.length === 0);
  }

  function fillVoices() {
    if (!("speechSynthesis" in window)) return;
    const lang = speech.lang || "en";
    const voices = window.speechSynthesis.getVoices().filter((v) => v.lang.startsWith(lang));
    el.voice.innerHTML = voices
      .map((v, i) => `<option value="${i}">${escapeHtml(v.name)}</option>`)
      .join("");
    speech.voices = voices;
  }

  function loadVoices() {
    if (!("speechSynthesis" in window)) return;
    fillVoices();
    window.speechSynthesis.onvoiceschanged = fillVoices;
  }

  function onPlay() {
    if (speech.playing) {
      window.speechSynthesis.pause();
      speech.playing = false;
      el.play.textContent = "▶ Resume";
      return;
    }
    if (window.speechSynthesis.paused && speech.index > 0) {
      window.speechSynthesis.resume();
      speech.playing = true;
      el.play.textContent = "❚❚ Pause";
      return;
    }
    startSpeech();
  }

  function startSpeech() {
    // Long utterances get cut off in some browsers, so speak paragraph by
    // paragraph and keep our own queue.
    speech.chunks = speech.script.split(/\n{2,}/).map((s) => s.trim()).filter(Boolean);
    speech.index = 0;
    window.speechSynthesis.cancel();
    speech.playing = true;
    el.play.textContent = "❚❚ Pause";
    show(el.stop);
    speakNext();
  }

  function speakNext() {
    if (speech.index >= speech.chunks.length) return stopSpeaking();
    const utterance = new SpeechSynthesisUtterance(speech.chunks[speech.index]);
    utterance.rate = parseFloat(el.rate.value) || 1;
    utterance.lang = speech.lang === "ar" ? "ar-AE" : "en-US";
    const chosen = speech.voices?.[parseInt(el.voice.value, 10)];
    if (chosen) utterance.voice = chosen;
    utterance.onend = () => {
      speech.index += 1;
      if (speech.playing) speakNext();
    };
    utterance.onerror = () => stopSpeaking();
    window.speechSynthesis.speak(utterance);
  }

  function restartSpeech() {
    const resumeAt = speech.index;
    window.speechSynthesis.cancel();
    speech.index = resumeAt;
    speakNext();
  }

  function stopSpeaking() {
    if (!("speechSynthesis" in window)) return;
    window.speechSynthesis.cancel();
    speech.playing = false;
    speech.index = 0;
    el.play.textContent = "▶ Listen";
    hide(el.stop);
  }

  /* -------------------------------------------------------------- history */

  async function loadHistory() {
    try {
      const response = await fetch("/api/jobs?limit=8");
      if (!response.ok) return hide(el.historyWrap);
      const jobs = await response.json();
      const done = jobs.filter((job) => job.state === "done" && job.digest);
      if (!done.length) return hide(el.historyWrap);
      el.history.innerHTML = done
        .map(
          (job) =>
            `<li><a href="#" data-job="${escapeAttr(job.id)}">${escapeHtml(
              job.digest.source.title
            )}</a> — ${job.digest.facts.length} verified, ${job.digest.claims_dropped} dropped</li>`
        )
        .join("");
      el.history.querySelectorAll("a[data-job]").forEach((link) =>
        link.addEventListener("click", async (event) => {
          event.preventDefault();
          stopSpeaking();
          const job = await api(`/api/jobs/${link.dataset.job}`).then((r) => r.json());
          renderJob(job);
        })
      );
      show(el.historyWrap);
    } catch {
      hide(el.historyWrap);
    }
  }

  /* --------------------------------------------------------------- helpers */

  function setProgress(value, message) {
    el.fill.style.width = `${Math.max(2, Math.round((value || 0) * 100))}%`;
    el.message.textContent = message || "Working…";
  }

  function fail(message) {
    el.error.textContent = message;
    show(el.error);
    hide(el.progress);
    el.submit.disabled = false;
  }

  async function detail(response) {
    try {
      return (await response.json()).detail;
    } catch {
      return null;
    }
  }

  const show = (node) => node.classList.remove("hidden");
  const hide = (node) => node.classList.add("hidden");

  function escapeHtml(value) {
    return String(value ?? "").replace(/[&<>"']/g, (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]
    );
  }
  const escapeAttr = escapeHtml;

  // Last statement in the module: every binding above is initialised by now.
  init();
})();
