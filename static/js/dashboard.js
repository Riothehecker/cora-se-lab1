/* CORA dashboard: vanilla JS for intake, analysis, results, and Chart.js visualisations. */
(function () {
  "use strict";

  const CHART_CDN_URL = document.body.dataset.chartCdn || "https://cdn.jsdelivr.net/npm/chart.js@4.4.7/dist/chart.umd.min.js";
  const CHART_FALLBACK_URL = document.body.dataset.chartFallback || "/static/js/vendor/chart.umd.min.js";
  const MAX_PASTE_REVIEWS = 200;
  const TOP_THEMES_LIMIT = 8;
  const STORAGE_PENDING_KEY = "cora.pending.v1";
  const SENTIMENTS = ["positive", "neutral", "negative"];
  const URGENCIES = ["low", "medium", "high"];

  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  const darkMode = window.matchMedia("(prefers-color-scheme: dark)");
  const numberFmt = new Intl.NumberFormat();
  const timeFmt = new Intl.DateTimeFormat(undefined, { hour: "numeric", minute: "2-digit", second: "2-digit" });

  class ApiError extends Error {
    constructor(message, status) {
      super(message);
      this.name = "ApiError";
      this.status = status;
    }
  }

  let els = {};
  let chartLibPromise = null;
  let announceTimer = 0;

  const state = {
    activeTab: "csv",
    selectedFile: null,
    results: null,
    lastUpdated: "",
    loadingResults: false,
    adding: false,
    analyzing: false,
    analyzeFailed: false,
    pending: 0,
    themeData: { top: [], totalDistinct: 0, max: 0 },
    charts: { sentiment: null, themes: null },
  };

  /* ---------- Small helpers ---------- */

  function byId(id) {
    return document.getElementById(id);
  }

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function plural(count, singular, pluralForm) {
    return count === 1 ? singular : (pluralForm || singular + "s");
  }

  function formatCount(value) {
    return numberFmt.format(Number(value) || 0);
  }

  function formatPercent(part, total) {
    if (!total || total <= 0) return "0%";
    const value = (part / total) * 100;
    const rounded = Math.round(value * 10) / 10;
    return (Number.isInteger(rounded) ? rounded.toFixed(0) : rounded.toFixed(1)) + "%";
  }

  function formatScore(value) {
    const number = Number(value);
    if (!Number.isFinite(number)) return "0.00";
    const clamped = Math.max(-1, Math.min(1, number));
    const magnitude = Math.abs(clamped).toFixed(2);
    if (Number(magnitude) === 0) return "0.00";
    return (clamped > 0 ? "+" : "-") + magnitude;
  }

  function scoreLean(value) {
    if (value >= 0.25) return "Leans positive";
    if (value <= -0.25) return "Leans negative";
    return "Mixed / neutral";
  }

  function formatBytes(bytes) {
    if (!Number.isFinite(bytes) || bytes < 0) return "";
    if (bytes < 1024) return bytes + " B";
    if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(bytes < 10240 ? 1 : 0) + " KB";
    return (bytes / (1024 * 1024)).toFixed(2) + " MB";
  }

  function truncateLabel(label, limit) {
    return label.length > limit ? label.slice(0, limit - 1).trimEnd() + "\u2026" : label;
  }

  function errorMessage(error) {
    if (error instanceof ApiError) return error.message;
    console.error("CORA: unexpected error:", error);
    return "Something unexpected went wrong. Please try again.";
  }

  function announce(message) {
    if (!els.srStatus) return;
    window.clearTimeout(announceTimer);
    els.srStatus.textContent = "";
    announceTimer = window.setTimeout(function () {
      els.srStatus.textContent = message;
    }, 60);
  }

  /* ---------- Feedback + pending queue ---------- */

  function setFeedback(node, type, message) {
    if (!node) return;
    const textNode = node.querySelector(".feedback-text");
    if (!message) {
      node.hidden = true;
      node.removeAttribute("data-type");
      node.setAttribute("role", "status");
      if (textNode) textNode.textContent = "";
      return;
    }
    node.dataset.type = type || "info";
    node.setAttribute("role", type === "error" ? "alert" : "status");
    if (textNode) textNode.textContent = message;
    node.hidden = false;
  }

  function readPending() {
    try {
      const stored = window.sessionStorage.getItem(STORAGE_PENDING_KEY);
      const parsed = Number.parseInt(stored || "0", 10);
      return Number.isFinite(parsed) && parsed > 0 ? parsed : 0;
    } catch (error) {
      return 0;
    }
  }

  function savePending() {
    try {
      if (state.pending > 0) window.sessionStorage.setItem(STORAGE_PENDING_KEY, String(state.pending));
      else window.sessionStorage.removeItem(STORAGE_PENDING_KEY);
    } catch (error) {
      /* Storage may be unavailable (private mode); the pending hint is best-effort. */
    }
  }

  function updateQueueStatus(force) {
    if (state.analyzing && !force) return;
    if (state.pending > 0) {
      els.queueStatus.textContent =
        formatCount(state.pending) + " " + plural(state.pending, "review") +
        " waiting for analysis. Choose Run analysis to send " +
        (state.pending === 1 ? "it" : "them") + " to Gemini.";
      els.queueStatus.dataset.state = "pending";
    } else {
      els.queueStatus.textContent =
        "No reviews waiting in this session. Add reviews above, or run analysis to process anything already stored on the server.";
      els.queueStatus.dataset.state = "idle";
    }
  }

  function updateEmptyState() {
    if (state.pending > 0) {
      els.emptyTitle.textContent = formatCount(state.pending) + " " + plural(state.pending, "review") + " waiting for analysis";
      els.emptyText.textContent =
        "Your reviews are saved. Run the analysis to let Gemini label sentiment, themes and urgency, then this dashboard will fill with results.";
      els.emptyPrimaryBtn.textContent = "Run analysis now";
    } else {
      els.emptyTitle.textContent = "Your dashboard will appear here";
      els.emptyText.textContent =
        "Add a batch of reviews in step 01, then run the analysis in step 02. Sentiment counts, average score, themes and urgency will fill this space.";
      els.emptyPrimaryBtn.textContent = "Add reviews";
    }
  }

  function syncControls() {
    const busy = state.adding || state.analyzing;
    els.addBtn.disabled = busy;
    els.addBtn.dataset.loading = state.adding ? "true" : "false";
    els.addBtn.setAttribute("aria-busy", state.adding ? "true" : "false");
    els.addBtnLabel.textContent = state.adding ? "Adding reviews..." : "Add reviews";

    els.analyzeBtn.disabled = busy;
    els.analyzeBtn.dataset.loading = state.analyzing ? "true" : "false";
    els.analyzeBtn.setAttribute("aria-busy", state.analyzing ? "true" : "false");
    els.analyzeBtnLabel.textContent = state.analyzing ? "Analyzing..." : (state.analyzeFailed ? "Retry analysis" : "Run analysis");

    els.refreshBtn.disabled = state.loadingResults || busy;
    els.refreshBtn.dataset.loading = state.loadingResults ? "true" : "false";
    els.refreshBtn.setAttribute("aria-busy", state.loadingResults ? "true" : "false");
    els.refreshBtnLabel.textContent = state.loadingResults ? "Refreshing..." : "Refresh";

    els.retryBtn.disabled = state.loadingResults || busy;
    els.emptyPrimaryBtn.disabled = state.loadingResults || busy;
    els.csvFile.disabled = busy;
    els.fileRemove.disabled = busy;
    els.pasteText.readOnly = busy;
    els.dropzone.dataset.disabled = busy ? "true" : "false";
  }

  /* ---------- API ---------- */

  async function apiRequest(path, options) {
    const requestOptions = Object.assign({ headers: { Accept: "application/json" } }, options || {});
    requestOptions.headers = Object.assign({ Accept: "application/json" }, (options && options.headers) || {});
    let response;
    try {
      response = await fetch(path, requestOptions);
    } catch (error) {
      throw new ApiError("Could not reach the CORA server. Check that the Flask app is running, then try again.", 0);
    }

    let payload = null;
    let parsed = false;
    try {
      payload = await response.json();
      parsed = true;
    } catch (error) {
      parsed = false;
    }

    if (!response.ok) {
      const serverMessage = parsed && payload && typeof payload.error === "string" ? payload.error.trim() : "";
      const fallback = response.status >= 500
        ? "The server hit an error (HTTP " + response.status + "). Please try again."
        : "The request was not accepted (HTTP " + response.status + "). Check the input and try again.";
      throw new ApiError(serverMessage || fallback, response.status);
    }
    if (!parsed || payload === null || typeof payload !== "object") {
      throw new ApiError("The server returned an unreadable response. Please try again.", response.status);
    }
    return payload;
  }

  function validateResults(payload) {
    if (!payload || typeof payload !== "object" || Array.isArray(payload)) return "payload is not an object";
    const summary = payload.summary;
    const reviews = payload.reviews;
    if (!summary || typeof summary !== "object" || Array.isArray(summary)) return "summary is missing";
    if (!Array.isArray(reviews)) return "reviews is not a list";
    for (let i = 0; i < SENTIMENTS.length; i += 1) {
      const key = SENTIMENTS[i];
      if (!Number.isInteger(summary[key]) || summary[key] < 0) return "summary." + key + " is invalid";
    }
    if (typeof summary.avg_score !== "number" || !Number.isFinite(summary.avg_score) || summary.avg_score < -1 || summary.avg_score > 1) {
      return "summary.avg_score is invalid";
    }
    for (let i = 0; i < reviews.length; i += 1) {
      const review = reviews[i];
      if (!review || typeof review !== "object" || Array.isArray(review)) return "review " + (i + 1) + " is not an object";
      if (typeof review.review_id !== "string" || typeof review.text !== "string") return "review " + (i + 1) + " has an invalid id or text";
      if (SENTIMENTS.indexOf(review.sentiment) === -1) return "review " + (i + 1) + " has an invalid sentiment";
      if (typeof review.score !== "number" || !Number.isFinite(review.score) || review.score < -1 || review.score > 1) return "review " + (i + 1) + " has an invalid score";
      if (!Array.isArray(review.themes) || review.themes.some(function (theme) { return typeof theme !== "string"; })) return "review " + (i + 1) + " has invalid themes";
      if (URGENCIES.indexOf(review.urgency) === -1) return "review " + (i + 1) + " has an invalid urgency";
    }
    return null;
  }

  /* ---------- Intake: tabs, file, paste ---------- */

  function setSelectedFile(file) {
    state.selectedFile = file || null;
    if (state.selectedFile) {
      const name = state.selectedFile.name || "Selected file";
      els.fileChip.hidden = false;
      els.fileName.textContent = name;
      els.fileMeta.textContent = formatBytes(state.selectedFile.size) + " - ready to upload";
      els.dropzoneTitle.textContent = "Choose a different CSV file";
      els.fileRemove.setAttribute("aria-label", "Remove " + name);
    } else {
      els.fileChip.hidden = true;
      els.fileName.textContent = "";
      els.fileMeta.textContent = "";
      els.dropzoneTitle.textContent = "Choose a CSV file";
      els.fileRemove.setAttribute("aria-label", "Remove chosen file");
      els.csvFile.value = "";
    }
  }

  function initTabs() {
    const tabs = [els.tabCsv, els.tabPaste];
    const panels = { csv: els.panelCsv, paste: els.panelPaste };

    function activate(mode, clearFeedback) {
      const changed = state.activeTab !== mode;
      state.activeTab = mode;
      tabs.forEach(function (tab) {
        const selected = tab.dataset.tab === mode;
        tab.setAttribute("aria-selected", selected ? "true" : "false");
        tab.tabIndex = selected ? 0 : -1;
        panels[tab.dataset.tab].hidden = !selected;
      });
      if (changed && clearFeedback) setFeedback(els.intakeFeedback, "", "");
    }

    tabs.forEach(function (tab, index) {
      tab.addEventListener("click", function () {
        activate(tab.dataset.tab, true);
      });
      tab.addEventListener("keydown", function (event) {
        let nextIndex = null;
        if (event.key === "ArrowRight" || event.key === "ArrowDown") nextIndex = (index + 1) % tabs.length;
        else if (event.key === "ArrowLeft" || event.key === "ArrowUp") nextIndex = (index - 1 + tabs.length) % tabs.length;
        else if (event.key === "Home") nextIndex = 0;
        else if (event.key === "End") nextIndex = tabs.length - 1;
        if (nextIndex === null) return;
        event.preventDefault();
        const next = tabs[nextIndex];
        activate(next.dataset.tab, true);
        next.focus();
      });
    });

    activate("csv", false);
  }

  function initFileIntake() {
    els.csvFile.addEventListener("change", function () {
      const files = els.csvFile.files;
      if (files && files.length > 1) {
        setFeedback(els.intakeFeedback, "error", "Choose one CSV file at a time.");
        els.csvFile.value = "";
        return;
      }
      setSelectedFile(files && files[0] ? files[0] : null);
      setFeedback(els.intakeFeedback, "", "");
    });

    els.fileRemove.addEventListener("click", function () {
      setSelectedFile(null);
      setFeedback(els.intakeFeedback, "", "");
      els.csvFile.focus();
    });

    els.dropzone.addEventListener("dragenter", function (event) {
      event.preventDefault();
      if (state.adding || state.analyzing) return;
      els.dropzone.dataset.dragging = "true";
    });
    els.dropzone.addEventListener("dragover", function (event) {
      event.preventDefault();
      if (event.dataTransfer) event.dataTransfer.dropEffect = "copy";
      if (!(state.adding || state.analyzing)) els.dropzone.dataset.dragging = "true";
    });
    els.dropzone.addEventListener("dragleave", function (event) {
      if (!els.dropzone.contains(event.relatedTarget)) els.dropzone.dataset.dragging = "false";
    });
    els.dropzone.addEventListener("drop", function (event) {
      event.preventDefault();
      els.dropzone.dataset.dragging = "false";
      if (state.adding || state.analyzing) return;
      const files = event.dataTransfer ? event.dataTransfer.files : null;
      if (!files || files.length === 0) return;
      if (files.length > 1) {
        setFeedback(els.intakeFeedback, "error", "Choose one CSV file at a time.");
        return;
      }
      setSelectedFile(files[0]);
      setFeedback(els.intakeFeedback, "", "");
    });

    /* Stop a CSV dropped outside the drop zone from navigating the page away. */
    window.addEventListener("dragover", function (event) {
      if (event.dataTransfer && Array.prototype.indexOf.call(event.dataTransfer.types || [], "Files") !== -1) event.preventDefault();
    });
    window.addEventListener("drop", function (event) {
      if (event.dataTransfer && Array.prototype.indexOf.call(event.dataTransfer.types || [], "Files") !== -1) event.preventDefault();
    });
  }

  function parsePasteLines(raw) {
    return String(raw || "")
      .split(/\r?\n/)
      .map(function (line) { return line.trim(); })
      .filter(function (line) { return line.length > 0; });
  }

  function updatePasteHint() {
    const raw = els.pasteText.value;
    const lines = parsePasteLines(raw);
    els.pasteCount.textContent =
      formatCount(lines.length) + " " + plural(lines.length, "review line") + " \u00b7 " +
      formatCount(raw.length) + " " + plural(raw.length, "character");
    els.pasteCount.dataset.over = lines.length > MAX_PASTE_REVIEWS ? "true" : "false";
  }

  function randomToken() {
    try {
      const values = new Uint32Array(2);
      window.crypto.getRandomValues(values);
      return Array.from(values, function (n) { return n.toString(36); }).join("").slice(0, 12);
    } catch (error) {
      return Math.random().toString(36).slice(2, 10) + Math.random().toString(36).slice(2, 6);
    }
  }

  function buildPastePayload(raw) {
    const prefix = "paste-" + Date.now().toString(36) + "-" + randomToken();
    return parsePasteLines(raw).map(function (line, index) {
      return { review_id: prefix + "-" + (index + 1), text: line };
    });
  }

  async function handleAddReviews(event) {
    if (event) event.preventDefault();
    if (state.adding || state.analyzing) return;
    const mode = state.activeTab;
    let requestPath = "/api/reviews";
    let requestOptions = null;
    let successCount = 0;

    if (mode === "csv") {
      const file = state.selectedFile;
      if (!file) {
        setFeedback(els.intakeFeedback, "error", "Choose a CSV file first, then select Add reviews.");
        els.csvFile.focus();
        return;
      }
      if (file.size === 0) {
        setFeedback(els.intakeFeedback, "error", "The selected CSV file is empty. Choose a CSV with the review_id,text header and at least one review.");
        els.csvFile.focus();
        return;
      }
      const formData = new FormData();
      formData.append("file", file, file.name || "reviews.csv");
      requestOptions = { method: "POST", body: formData };
    } else {
      const lines = parsePasteLines(els.pasteText.value);
      if (lines.length === 0) {
        setFeedback(els.intakeFeedback, "error", "Paste at least one review first - one review per non-empty line.");
        els.pasteText.focus();
        return;
      }
      if (lines.length > MAX_PASTE_REVIEWS) {
        setFeedback(els.intakeFeedback, "error", "Too many reviews: " + formatCount(lines.length) + ". The maximum is " + MAX_PASTE_REVIEWS + " per batch. Remove " + formatCount(lines.length - MAX_PASTE_REVIEWS) + " " + plural(lines.length - MAX_PASTE_REVIEWS, "line") + " and try again.");
        els.pasteText.focus();
        return;
      }
      requestOptions = {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(buildPastePayload(els.pasteText.value)),
      };
    }

    state.adding = true;
    setFeedback(els.intakeFeedback, "", "");
    syncControls();

    try {
      const payload = await apiRequest(requestPath, requestOptions);
      if (!payload || !Number.isInteger(payload.count) || payload.count < 0) {
        throw new ApiError("The server returned an unexpected response after adding reviews. Refresh the results before trying again.", 502);
      }
      successCount = payload.count;
      if (successCount > 0) {
        state.pending = (state.pending || 0) + successCount;
        state.analyzeFailed = false;
        savePending();
        updateQueueStatus();
        updateEmptyState();
        if (mode === "csv") setSelectedFile(null);
        else {
          els.pasteText.value = "";
          updatePasteHint();
        }
        setFeedback(els.intakeFeedback, "success",
          "Added " + formatCount(successCount) + " " + plural(successCount, "review") +
          " to the database. Run analysis in step 02 to label sentiment, themes and urgency" +
          (successCount === 1 ? " for it." : " for them."));
      } else {
        setFeedback(els.intakeFeedback, "info", "The server reported 0 reviews added. Nothing was stored; check the batch and try again.");
      }
    } catch (error) {
      setFeedback(els.intakeFeedback, "error", errorMessage(error));
    } finally {
      state.adding = false;
      syncControls();
    }
  }

  /* ---------- Analyze ---------- */

  async function handleRunAnalysis() {
    if (state.analyzing || state.adding) return;
    state.analyzing = true;
    state.analyzeFailed = false;
    setFeedback(els.analyzeFeedback, "", "");
    els.analyzeProgress.hidden = false;
    els.queueStatus.textContent = "Analyzing pending reviews with Gemini. This can take up to 30 seconds - please keep this tab open.";
    els.queueStatus.dataset.state = "loading";
    syncControls();

    try {
      const payload = await apiRequest("/api/analyze", { method: "POST" });
      if (!payload || !Number.isInteger(payload.processed) || payload.processed < 0) {
        throw new ApiError("The server returned an unexpected response from analysis. Please retry.", 502);
      }
      const processed = payload.processed;
      state.pending = processed === 0 ? 0 : Math.max(0, (state.pending || 0) - processed);
      savePending();
      updateQueueStatus(true);
      updateEmptyState();
      setFeedback(els.analyzeFeedback, "success", processed === 0
        ? "Nothing new to analyze - every uploaded review is already analyzed. Results were refreshed."
        : "Analysis complete: " + formatCount(processed) + " " + plural(processed, "review") + " analyzed. The results below are now up to date.");
      await loadResults("after-analyze");
    } catch (error) {
      state.analyzeFailed = true;
      const message = errorMessage(error);
      setFeedback(els.analyzeFeedback, "error", message + " No reviews were lost - any pending reviews are still waiting, so you can retry the analysis.");
      if (state.pending > 0) {
        els.queueStatus.textContent = formatCount(state.pending) + " " + plural(state.pending, "review") + " still waiting for analysis. Retry when you are ready.";
      } else {
        els.queueStatus.textContent = "Analysis did not finish. Any reviews still waiting on the server can be retried with Retry analysis.";
      }
      els.queueStatus.dataset.state = "error";
    } finally {
      state.analyzing = false;
      els.analyzeProgress.hidden = true;
      syncControls();
    }
  }

  /* ---------- Results: KPIs, table, chart metadata ---------- */

  function renderKpis(payload) {
    const summary = payload.summary;
    const reviews = payload.reviews;
    const total = summary.positive + summary.neutral + summary.negative;

    els.kpiTotal.textContent = formatCount(total);
    els.kpiPositive.textContent = formatCount(summary.positive);
    els.kpiPositiveSub.textContent = formatPercent(summary.positive, total) + " of analyzed";
    els.kpiNeutral.textContent = formatCount(summary.neutral);
    els.kpiNeutralSub.textContent = formatPercent(summary.neutral, total) + " of analyzed";
    els.kpiNegative.textContent = formatCount(summary.negative);
    els.kpiNegativeSub.textContent = formatPercent(summary.negative, total) + " of analyzed";

    const average = summary.avg_score;
    els.kpiAvgScore.textContent = formatScore(average);
    els.kpiAvgSub.textContent = scoreLean(average);
    const markerPosition = ((Math.max(-1, Math.min(1, average)) + 1) / 2) * 100;
    els.kpiAvgMarker.style.left = markerPosition.toFixed(1) + "%";
    els.kpiScoreCard.dataset.tone = average > 0.05 ? "positive" : (average < -0.05 ? "negative" : "neutral");

    const high = reviews.filter(function (review) { return review.urgency === "high"; }).length;
    els.kpiHighUrgency.textContent = formatCount(high);
    els.kpiHighUrgencySub.textContent = formatPercent(high, reviews.length) + " of analyzed";
  }

  function aggregateThemes(reviews) {
    const counts = new Map();
    reviews.forEach(function (review) {
      const seen = new Set();
      review.themes.forEach(function (raw) {
        if (typeof raw !== "string") return;
        const theme = raw.trim().replace(/\s+/g, " ");
        if (!theme) return;
        const key = theme.toLocaleLowerCase();
        if (seen.has(key)) return;
        seen.add(key);
        const entry = counts.get(key) || { label: theme, count: 0 };
        entry.count += 1;
        counts.set(key, entry);
      });
    });
    const all = Array.from(counts.values()).sort(function (a, b) {
      return b.count - a.count || a.label.localeCompare(b.label, undefined, { sensitivity: "base" });
    });
    return {
      top: all.slice(0, TOP_THEMES_LIMIT),
      totalDistinct: all.length,
      max: all.length ? all[0].count : 0,
    };
  }

  function buildSentimentBadge(sentiment) {
    const meta = {
      positive: { glyph: "\u25b2", label: "Positive" },
      neutral: { glyph: "\u25cf", label: "Neutral" },
      negative: { glyph: "\u25bc", label: "Negative" },
    }[sentiment];
    const badge = el("span", "badge badge--sentiment-" + sentiment);
    const glyph = el("span", "badge-glyph", meta.glyph);
    glyph.setAttribute("aria-hidden", "true");
    badge.append(glyph, el("span", "badge-text", meta.label));
    return badge;
  }

  function buildUrgencyBadge(urgency) {
    const label = { high: "High", medium: "Medium", low: "Low" }[urgency];
    const badge = el("span", "badge badge--urgency badge--urgency-" + urgency);
    const dot = el("span", "badge-dot");
    dot.setAttribute("aria-hidden", "true");
    badge.append(dot, el("span", "badge-text", label));
    return badge;
  }

  function renderTable(reviews) {
    const fragment = document.createDocumentFragment();

    reviews.forEach(function (review) {
      const row = document.createElement("tr");

      const reviewCell = el("td", "cell-review");
      reviewCell.append(el("span", "review-id", review.review_id));
      reviewCell.append(el("p", "review-text", review.text));

      const sentimentCell = el("td", "cell-sentiment");
      sentimentCell.append(buildSentimentBadge(review.sentiment));

      const scoreCell = el("td", "cell-score");
      scoreCell.append(el("span", "score-chip", formatScore(review.score)));

      const themesCell = el("td", "cell-themes");
      const themes = review.themes.map(function (theme) { return theme.trim(); }).filter(Boolean);
      if (themes.length) {
        const list = el("ul", "theme-chips");
        list.setAttribute("aria-label", "Themes for " + review.review_id);
        themes.forEach(function (theme) { list.append(el("li", "theme-chip", theme)); });
        themesCell.append(list);
      } else {
        themesCell.append(el("span", "empty-cell", "No themes"));
      }

      const urgencyCell = el("td", "cell-urgency");
      urgencyCell.append(buildUrgencyBadge(review.urgency));

      row.append(reviewCell, sentimentCell, scoreCell, themesCell, urgencyCell);
      fragment.append(row);
    });

    els.feedbackBody.replaceChildren(fragment);
    els.tableCount.textContent = formatCount(reviews.length) + " " + plural(reviews.length, "review");
  }

  function renderChartMeta(payload) {
    const summary = payload.summary;
    const reviews = payload.reviews;
    const total = summary.positive + summary.neutral + summary.negative;
    const labelFor = { positive: "Positive", neutral: "Neutral", negative: "Negative" };
    const tokenFor = { positive: "--pos", neutral: "--neu", negative: "--neg" };
    const percent = {
      positive: formatPercent(summary.positive, total),
      neutral: formatPercent(summary.neutral, total),
      negative: formatPercent(summary.negative, total),
    };

    if (total > 0) {
      let lead = "positive";
      SENTIMENTS.forEach(function (key) { if (summary[key] > summary[lead]) lead = key; });
      const tied = SENTIMENTS.filter(function (key) { return summary[key] === summary[lead]; }).length > 1;
      els.sentimentNote.textContent = formatCount(total) + " analyzed \u00b7 " +
        (tied ? labelFor[lead] + " is tied for the largest share at " + percent[lead] + "."
              : labelFor[lead] + " leads at " + percent[lead] + ".");
    } else {
      els.sentimentNote.textContent = "No analyzed reviews yet.";
    }

    const legendFragment = document.createDocumentFragment();
    SENTIMENTS.forEach(function (key) {
      const item = el("li", "legend-item");
      const swatch = el("span", "legend-swatch");
      swatch.setAttribute("aria-hidden", "true");
      swatch.style.background = "var(" + tokenFor[key] + ")";
      const figure = el("span", "legend-figure");
      figure.append(el("strong", null, formatCount(summary[key])), el("span", "legend-pct", percent[key]));
      item.append(swatch, el("span", "legend-label", labelFor[key]), figure);
      legendFragment.append(item);
    });
    els.sentimentLegend.replaceChildren(legendFragment);

    els.sentimentCanvas.setAttribute("aria-label",
      "Doughnut chart of sentiment across " + formatCount(total) + " analyzed reviews: " +
      formatCount(summary.positive) + " positive (" + percent.positive + "), " +
      formatCount(summary.neutral) + " neutral (" + percent.neutral + "), " +
      formatCount(summary.negative) + " negative (" + percent.negative + ").");

    const themes = aggregateThemes(reviews);
    state.themeData = themes;

    if (themes.top.length > 0) {
      const top = themes.top[0];
      const more = themes.totalDistinct > themes.top.length
        ? " Showing the top " + themes.top.length + " of " + formatCount(themes.totalDistinct) + " themes."
        : "";
      els.themesNote.textContent = top.label + " is mentioned most, in " + formatCount(top.count) + " " + plural(top.count, "review") + "." + more;
      els.themesCanvas.setAttribute("aria-label",
        "Horizontal bar chart of the most mentioned themes: " +
        themes.top.map(function (theme) { return theme.label + ", " + formatCount(theme.count) + " " + plural(theme.count, "review"); }).join("; ") + ".");
    } else {
      els.themesNote.textContent = "No themes were returned for these reviews.";
      els.themesCanvas.setAttribute("aria-label", "No themes were returned for these reviews.");
    }

    const desiredHeight = Math.max(226, Math.min(430, themes.top.length * 38 + 28));
    els.themesChartBox.style.height = desiredHeight + "px";
  }

  function renderResults(payload) {
    renderKpis(payload);
    renderTable(payload.reviews);
    renderChartMeta(payload);
    destroyCharts();

    if (typeof window.Chart === "function") {
      drawCharts(payload);
      return;
    }

    showLoadingOverlays(payload);
    const expectedResults = payload;
    ensureChartLibrary().then(function (loaded) {
      if (state.results !== expectedResults || els.resultsContent.hidden) return;
      if (loaded && typeof window.Chart === "function") drawCharts(expectedResults);
      else showChartFailure(expectedResults);
    });
  }

  /* ---------- Charts (Chart.js via pinned CDN, local fallback) ---------- */

  function readPalette() {
    const rootStyles = getComputedStyle(document.documentElement);
    const read = function (name) { return rootStyles.getPropertyValue(name).trim(); };
    return {
      ink: read("--ink"),
      inkSoft: read("--ink-soft"),
      muted: read("--muted"),
      line: read("--line"),
      surface: read("--surface"),
      accent: read("--accent"),
      accentStrong: read("--accent-strong"),
      grid: read("--chart-grid"),
      sentiment: { positive: read("--pos"), neutral: read("--neu"), negative: read("--neg") },
      font: getComputedStyle(document.body).fontFamily,
    };
  }

  function loadScript(src, timeoutMs) {
    return new Promise(function (resolve, reject) {
      const script = document.createElement("script");
      script.src = src;
      script.async = true;
      script.dataset.coraChartSrc = src;
      let settled = false;
      const timer = window.setTimeout(function () {
        finish(new Error("Timed out loading " + src));
      }, timeoutMs);
      function finish(error) {
        if (settled) return;
        settled = true;
        window.clearTimeout(timer);
        script.onload = null;
        script.onerror = null;
        if (error) {
          script.remove();
          reject(error);
        } else {
          resolve();
        }
      }
      script.onload = function () { finish(null); };
      script.onerror = function () { finish(new Error("Failed to load " + src)); };
      document.head.appendChild(script);
    });
  }

  function ensureChartLibrary() {
    if (typeof window.Chart === "function") return Promise.resolve(true);
    if (!chartLibPromise) {
      chartLibPromise = loadScript(CHART_CDN_URL, 4500)
        .catch(function () { return loadScript(CHART_FALLBACK_URL, 8000); })
        .then(function () {
          if (typeof window.Chart === "function") return true;
          throw new Error("Chart global was not defined");
        })
        .catch(function (error) {
          console.warn("CORA: chart library unavailable -", error && error.message ? error.message : error);
          chartLibPromise = null;
          return false;
        });
    }
    return chartLibPromise;
  }

  function showOverlay(overlay, message) {
    overlay.textContent = message;
    overlay.hidden = false;
  }

  function hideOverlay(overlay) {
    overlay.hidden = true;
    overlay.textContent = "";
  }

  function destroyCharts() {
    Object.keys(state.charts).forEach(function (key) {
      const chart = state.charts[key];
      if (chart) {
        try { chart.destroy(); } catch (error) { /* already gone */ }
        state.charts[key] = null;
      }
    });
  }

  function showLoadingOverlays(payload) {
    const summary = payload.summary;
    const total = summary.positive + summary.neutral + summary.negative;
    showOverlay(els.sentimentOverlay, total > 0 ? "Loading chart..." : "No sentiment data to chart yet.");
    showOverlay(els.themesOverlay, state.themeData.top.length > 0 ? "Loading chart..." : "No themes to chart yet.");
  }

  function showChartFailure(payload) {
    const summary = payload.summary;
    const total = summary.positive + summary.neutral + summary.negative;
    els.sentimentCanvas.hidden = true;
    showOverlay(els.sentimentOverlay, total > 0
      ? "Charts are unavailable right now. The sentiment counts are listed beside this chart."
      : "No sentiment data to chart yet.");
    els.themesCanvas.hidden = true;
    showOverlay(els.themesOverlay, state.themeData.top.length > 0
      ? "Charts are unavailable right now. Theme counts are listed in the feedback table below."
      : "No themes to chart yet.");
  }

  function tooltipConfig(palette, labelCallback) {
    return {
      backgroundColor: palette.ink,
      titleColor: palette.surface,
      bodyColor: palette.surface,
      borderWidth: 0,
      cornerRadius: 10,
      padding: 11,
      displayColors: false,
      titleFont: { family: palette.font, size: 12.5, weight: "700" },
      bodyFont: { family: palette.font, size: 12.5, weight: "600" },
      callbacks: { label: labelCallback },
    };
  }

  function centerLabelPlugin(palette, big, small) {
    return {
      id: "coraCenterLabel",
      afterDraw: function (chart) {
        const area = chart.chartArea;
        if (!area) return;
        const ctx = chart.ctx;
        const x = (area.left + area.right) / 2;
        const y = (area.top + area.bottom) / 2;
        ctx.save();
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillStyle = palette.ink;
        ctx.font = "700 26px " + palette.font;
        ctx.fillText(big, x, y - 7);
        ctx.fillStyle = palette.muted;
        ctx.font = "600 11.5px " + palette.font;
        ctx.fillText(small, x, y + 15);
        ctx.restore();
      },
    };
  }

  function barValueLabelsPlugin(palette) {
    return {
      id: "coraBarValueLabels",
      afterDatasetsDraw: function (chart) {
        const dataset = chart.data.datasets[0];
        const meta = chart.getDatasetMeta(0);
        if (!dataset || !meta) return;
        const ctx = chart.ctx;
        ctx.save();
        ctx.fillStyle = palette.ink;
        ctx.font = "700 12px " + palette.font;
        ctx.textAlign = "left";
        ctx.textBaseline = "middle";
        meta.data.forEach(function (bar, index) {
          const value = dataset.data[index];
          ctx.fillText(formatCount(value), bar.x + 7, bar.y);
        });
        ctx.restore();
      },
    };
  }

  function drawCharts(payload) {
    const ChartLib = window.Chart;
    if (typeof ChartLib !== "function") return;
    destroyCharts();

    const palette = readPalette();
    const animate = !reducedMotion.matches;
    ChartLib.defaults.font.family = palette.font;
    ChartLib.defaults.font.size = 12.5;
    ChartLib.defaults.color = palette.inkSoft;

    const summary = payload.summary;
    const total = summary.positive + summary.neutral + summary.negative;

    /* Sentiment doughnut */
    if (total > 0) {
      els.sentimentCanvas.hidden = false;
      hideOverlay(els.sentimentOverlay);
      try {
        state.charts.sentiment = new ChartLib(els.sentimentCanvas, {
          type: "doughnut",
          data: {
            labels: ["Positive", "Neutral", "Negative"],
            datasets: [{
              data: [summary.positive, summary.neutral, summary.negative],
              backgroundColor: [palette.sentiment.positive, palette.sentiment.neutral, palette.sentiment.negative],
              borderColor: palette.surface,
              hoverBorderColor: palette.surface,
              borderWidth: 3,
              hoverOffset: 5,
            }],
          },
          options: {
            responsive: true,
            maintainAspectRatio: false,
            cutout: "70%",
            layout: { padding: 6 },
            animation: animate ? { duration: 550, easing: "easeOutQuart" } : false,
            plugins: {
              legend: { display: false },
              tooltip: tooltipConfig(palette, function (context) {
                const value = context.parsed;
                return " " + context.label + ": " + formatCount(value) + " (" + formatPercent(value, total) + ")";
              }),
            },
          },
          plugins: [centerLabelPlugin(palette, formatCount(total), total === 1 ? "review" : "reviews")],
        });
      } catch (error) {
        console.error("CORA: could not draw the sentiment chart:", error);
        els.sentimentCanvas.hidden = true;
        showOverlay(els.sentimentOverlay, "This chart could not be drawn. Sentiment counts are listed beside it.");
      }
    } else {
      els.sentimentCanvas.hidden = true;
      showOverlay(els.sentimentOverlay, "No sentiment data to chart yet.");
    }

    /* Top themes horizontal bar */
    const themes = state.themeData;
    if (themes.top.length > 0) {
      els.themesCanvas.hidden = false;
      hideOverlay(els.themesOverlay);
      const labels = themes.top.map(function (theme) { return theme.label; });
      const counts = themes.top.map(function (theme) { return theme.count; });
      const maxCount = Math.max.apply(null, counts);
      const stepSize = maxCount <= 5 ? 1 : Math.ceil(maxCount / 5);
      const tip = tooltipConfig(palette, function (context) {
        const value = context.parsed.x;
        return " " + formatCount(value) + " " + plural(value, "review") + " (" + formatPercent(value, payload.reviews.length) + " of analyzed)";
      });
      tip.callbacks.title = function (items) { return items.length ? items[0].label : ""; };

      try {
        state.charts.themes = new ChartLib(els.themesCanvas, {
          type: "bar",
          data: {
            labels: labels,
            datasets: [{
              label: "Reviews mentioning theme",
              data: counts,
              backgroundColor: palette.accent,
              hoverBackgroundColor: palette.accentStrong,
              borderRadius: 6,
              borderSkipped: false,
              barPercentage: 0.74,
              categoryPercentage: 0.82,
              maxBarThickness: 24,
            }],
          },
          options: {
            indexAxis: "y",
            responsive: true,
            maintainAspectRatio: false,
            animation: animate ? { duration: 550, easing: "easeOutQuart" } : false,
            layout: { padding: { top: 2, right: 44, bottom: 0, left: 0 } },
            scales: {
              x: {
                beginAtZero: true,
                suggestedMax: maxCount,
                ticks: { precision: 0, stepSize: stepSize, color: palette.muted, padding: 6, font: { family: palette.font, size: 11.5 } },
                grid: { color: palette.grid, drawTicks: false },
                border: { display: false },
              },
              y: {
                grid: { display: false },
                border: { display: false },
                ticks: {
                  color: palette.inkSoft,
                  padding: 8,
                  font: { family: palette.font, size: 12.5 },
                  callback: function (value) { return truncateLabel(this.getLabelForValue(value), 20); },
                },
              },
            },
            plugins: { legend: { display: false }, tooltip: tip },
          },
          plugins: [barValueLabelsPlugin(palette)],
        });
      } catch (error) {
        console.error("CORA: could not draw the themes chart:", error);
        els.themesCanvas.hidden = true;
        showOverlay(els.themesOverlay, "This chart could not be drawn. Theme counts are listed in the feedback table.");
      }
    } else {
      els.themesCanvas.hidden = true;
      showOverlay(els.themesOverlay, "No themes to chart yet.");
    }
  }

  function handleSchemeChange() {
    if (state.results && !els.resultsContent.hidden && typeof window.Chart === "function") {
      drawCharts(state.results);
    }
  }

  /* ---------- Results loading, health and misc handlers ---------- */

  function showResultsState(name) {
    els.resultsLoading.hidden = name !== "loading";
    els.resultsError.hidden = name !== "error";
    els.resultsEmpty.hidden = name !== "empty";
    els.resultsContent.hidden = name !== "content";
    els.results.dataset.state = name;
  }

  function clearLoadedContent() {
    destroyCharts();
    els.feedbackBody.replaceChildren();
    els.sentimentLegend.replaceChildren();
    els.tableCount.textContent = "0 reviews";
    hideOverlay(els.sentimentOverlay);
    hideOverlay(els.themesOverlay);
  }

  async function loadResults(mode) {
    if (state.loadingResults) return;
    state.loadingResults = true;
    const keepVisible = Boolean(state.results) && !els.resultsContent.hidden;
    setFeedback(els.resultsFeedback, "", "");
    els.resultsUpdated.textContent = keepVisible ? "Refreshing..." : "Loading...";
    if (!keepVisible) {
      destroyCharts();
      showResultsState("loading");
    }
    syncControls();

    try {
      const payload = await apiRequest("/api/results", { method: "GET", cache: "no-store" });
      const problem = validateResults(payload);
      if (problem) {
        console.error("CORA: unexpected /api/results payload -", problem);
        throw new ApiError("The server returned results in an unexpected format. Refresh to try again.", 502);
      }
      state.results = payload;
      state.lastUpdated = timeFmt.format(new Date());
      els.resultsUpdated.textContent = "Updated " + state.lastUpdated;
      setFeedback(els.resultsFeedback, "", "");

      if (payload.reviews.length === 0) {
        clearLoadedContent();
        updateEmptyState();
        showResultsState("empty");
        announce("Results loaded. No analyzed reviews yet.");
      } else {
        showResultsState("content");
        renderResults(payload);
        announce("Results updated: " + formatCount(payload.reviews.length) + " " + plural(payload.reviews.length, "review") + " analyzed.");
      }
    } catch (error) {
      const message = errorMessage(error);
      if (state.results && !els.resultsContent.hidden) {
        setFeedback(els.resultsFeedback, "error", "Could not refresh results: " + message);
        els.resultsUpdated.textContent = state.lastUpdated ? "Last updated " + state.lastUpdated : "Update failed";
      } else {
        destroyCharts();
        state.results = null;
        els.resultsErrorMsg.textContent = message;
        els.resultsUpdated.textContent = "Not loaded";
        showResultsState("error");
        announce("Results could not be loaded.");
      }
    } finally {
      state.loadingResults = false;
      syncControls();
    }
  }

  async function checkHealth() {
    const controller = typeof AbortController === "function" ? new AbortController() : null;
    const timer = controller ? window.setTimeout(function () { controller.abort(); }, 8000) : 0;
    try {
      const response = await fetch("/api/health", {
        headers: { Accept: "application/json" },
        cache: "no-store",
        signal: controller ? controller.signal : undefined,
      });
      const payload = await response.json().catch(function () { return null; });
      if (!response.ok || !payload || payload.ok !== true) throw new Error("Health check failed");
      els.serviceStatus.textContent = "Server connected";
      els.serviceStatus.dataset.state = "ok";
    } catch (error) {
      els.serviceStatus.textContent = "Server unreachable";
      els.serviceStatus.dataset.state = "error";
    } finally {
      if (controller) window.clearTimeout(timer);
    }
  }

  function handleEmptyAction() {
    if (state.analyzing || state.adding) return;
    if (state.pending > 0) {
      handleRunAnalysis();
      return;
    }
    const target = state.activeTab === "csv" ? els.tabCsv : els.tabPaste;
    const section = byId("intake");
    if (section && typeof section.scrollIntoView === "function") {
      section.scrollIntoView({ behavior: reducedMotion.matches ? "auto" : "smooth", block: "start" });
    }
    window.setTimeout(function () {
      try { target.focus({ preventScroll: true }); } catch (error) { target.focus(); }
    }, reducedMotion.matches ? 0 : 240);
  }

  /* ---------- Boot ---------- */

  function collectElements() {
    const ids = [
      "sr-status", "service-status", "tab-csv", "tab-paste", "panel-csv", "panel-paste",
      "intake-form", "dropzone", "csv-file", "dropzone-title", "file-chip", "file-name", "file-meta",
      "file-remove", "paste-text", "paste-count", "intake-feedback", "add-reviews", "add-reviews-label",
      "run-analysis", "run-analysis-label", "queue-status", "analyze-progress", "analyze-feedback",
      "results", "results-updated", "refresh-results", "refresh-results-label", "results-feedback",
      "results-loading", "results-error", "results-error-message", "retry-results", "results-empty",
      "results-empty-title", "results-empty-text", "empty-primary-action", "results-content",
      "kpi-total", "kpi-positive", "kpi-positive-sub", "kpi-neutral", "kpi-neutral-sub",
      "kpi-negative", "kpi-negative-sub", "kpi-avg-score", "kpi-avg-marker", "kpi-avg-sub",
      "kpi-score-card", "kpi-high-urgency", "kpi-high-urgency-sub",
      "sentiment-note", "sentiment-chart", "sentiment-overlay", "sentiment-chart-box", "sentiment-legend",
      "themes-note", "themes-chart", "themes-overlay", "themes-chart-box",
      "feedback-body", "table-count", "feedback-table", "table-scroll",
    ];
    ids.forEach(function (id) {
      const key = id.replace(/-([a-z])/g, function (match, letter) { return letter.toUpperCase(); });
      els[key] = byId(id);
    });
    els.addBtn = els.addReviews;
    els.addBtnLabel = els.addReviewsLabel;
    els.analyzeBtn = els.runAnalysis;
    els.analyzeBtnLabel = els.runAnalysisLabel;
    els.refreshBtn = els.refreshResults;
    els.refreshBtnLabel = els.refreshResultsLabel;
    els.retryBtn = els.retryResults;
    els.emptyPrimaryBtn = els.emptyPrimaryAction;
    els.emptyTitle = els.resultsEmptyTitle;
    els.emptyText = els.resultsEmptyText;
    els.sentimentCanvas = els.sentimentChart;
    els.themesCanvas = els.themesChart;
    els.resultsErrorMsg = els.resultsErrorMessage;
  }

  function init() {
    collectElements();
    state.pending = readPending();
    initTabs();
    initFileIntake();
    els.pasteText.addEventListener("input", updatePasteHint);
    els.intakeForm.addEventListener("submit", handleAddReviews);
    els.analyzeBtn.addEventListener("click", handleRunAnalysis);
    els.refreshBtn.addEventListener("click", function () { loadResults("refresh"); });
    els.retryBtn.addEventListener("click", function () { loadResults("retry"); });
    els.emptyPrimaryBtn.addEventListener("click", handleEmptyAction);
    if (darkMode.addEventListener) darkMode.addEventListener("change", handleSchemeChange);
    else if (darkMode.addListener) darkMode.addListener(handleSchemeChange);

    setSelectedFile(null);
    updatePasteHint();
    updateQueueStatus();
    updateEmptyState();
    syncControls();
    checkHealth();
    loadResults("initial");
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
