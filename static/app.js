(() => {
  const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

  const yearInput = document.getElementById("yearInput");
  const countInput = document.getElementById("countInput");
  const randomControls = document.getElementById("randomControls");
  const textControls = document.getElementById("textControls");
  const fontSelect = document.getElementById("fontSelect");
  const textInput = document.getElementById("textInput");
  const clearTextBtn = document.getElementById("clearTextBtn");
  const roomHint = document.getElementById("roomHint");
  const textWidthMeter = document.getElementById("textWidthMeter");
  const clearGraphBtn = document.getElementById("clearGraphBtn");
  const repoInput = document.getElementById("repoInput");
  const clearRepoBtn = document.getElementById("clearRepoBtn");
  const repoModeHint = document.getElementById("repoModeHint");
  const seedInput = document.getElementById("seedInput");
  const seedBadge = document.getElementById("seedBadge");
  const pushToggle = document.getElementById("pushToggle");
  const pushToggleRow = document.getElementById("pushToggleRow");
  const userNameInput = document.getElementById("userNameInput");
  const userEmailInput = document.getElementById("userEmailInput");
  const identityDetails = document.getElementById("identityDetails");
  const commitForm = document.getElementById("commitForm");
  const submitBtn = document.getElementById("submitBtn");
  const btnSpinner = document.getElementById("btnSpinner");
  const btnLabel = document.getElementById("btnLabel");
  const inspectBtn = document.getElementById("inspectBtn");
  const rerollBtn = document.getElementById("rerollBtn");
  const formError = document.getElementById("formError");
  const planSummaryText = document.getElementById("planSummaryText");

  const identityDot = document.getElementById("identityDot");
  const identityText = document.getElementById("identityText");
  const detectedUserCard = document.getElementById("detectedUserCard");
  const detectedUserTitle = document.getElementById("detectedUserTitle");
  const detectedUserMeta = document.getElementById("detectedUserMeta");
  const applyDetectedUserBtn = document.getElementById("applyDetectedUserBtn");
  const detectedWarnings = document.getElementById("detectedWarnings");
  const detectedRepos = document.getElementById("detectedRepos");
  const previewTitle = document.getElementById("previewTitle");
  const previewSub = document.getElementById("previewSub");
  const matrixShell = document.getElementById("matrixShell");
  const monthRow = document.getElementById("monthRow");
  const heatmapGrid = document.getElementById("heatmapGrid");
  const tooltip = document.getElementById("matrixTooltip");

  const statActiveDays = document.getElementById("statActiveDays");
  const statStreak = document.getElementById("statStreak");
  const statSplit = document.getElementById("statSplit");
  const statMaxDay = document.getElementById("statMaxDay");
  const statSpan = document.getElementById("statSpan");

  const inspectBody = document.getElementById("inspectBody");
  const jobStatusBadge = document.getElementById("jobStatusBadge");
  const progressFill = document.getElementById("progressFill");
  const progressText = document.getElementById("progressText");
  const successBanner = document.getElementById("successBanner");
  const successMessage = document.getElementById("successMessage");
  const repoExternalLink = document.getElementById("repoExternalLink");
  const consoleLog = document.getElementById("consoleLog");

  let previewTimer = null;
  let detectUserTimer = null;
  let activeJobTimer = null;
  let lastInspectedData = null;
  let lastDetectedUserInfo = null;
  let lastLocalRepos = [];
  let userEditedName = false;
  let userEditedEmail = false;
  let currentMode = "random";
  let currentAlign = "left";
  let currentFont = "classic";
  let currentIntensity = 4;
  let lastPreviewPayload = null;
  let hasCustomEdits = false;
  let customDayCounts = {};
  let isPainting = false;
  let paintValue = 4;

  function looksLikeRemote(val) {
    return /^(https?|ssh|git|file):\/\//i.test(val) || /^[^@\s]+@[^:\s]+:.+/.test(val);
  }

  function toWebRepoUrl(remoteUrl) {
    if (!remoteUrl) return "";
    const httpsMatch = remoteUrl.match(/^https?:\/\/(github\.com\/[^/]+\/[^/]+?)(?:\.git)?\/?$/i);
    if (httpsMatch) return `https://${httpsMatch[1]}`;
    const sshMatch = remoteUrl.match(/^git@github\.com:([^/]+\/[^/]+?)(?:\.git)?$/i);
    if (sshMatch) return `https://github.com/${sshMatch[1]}`;
    return "";
  }

  function formatHumanDate(isoDate) {
    const [y, m, d] = isoDate.split("-").map(Number);
    const dt = new Date(Date.UTC(y, m - 1, d));
    return dt.toLocaleDateString(undefined, {
      weekday: "short",
      month: "short",
      day: "numeric",
      year: "numeric",
      timeZone: "UTC",
    });
  }

  function updateRepoAffordances() {
    const repoVal = repoInput.value.trim();
    clearRepoBtn.hidden = !repoVal;
    const isRemote = looksLikeRemote(repoVal);

    if (!repoVal) {
      repoModeHint.textContent = "Paste a GitHub repo URL or a local directory path.";
      repoModeHint.classList.remove("remote");
      pushToggleRow.classList.remove("dimmed");
    } else if (isRemote) {
      repoModeHint.textContent = "Remote URL detected — clones into ./repos/ and pushes branch.";
      repoModeHint.classList.add("remote");
      pushToggleRow.classList.remove("dimmed");
    } else {
      repoModeHint.textContent = "Local path — commits locally (and pushes only if origin exists).";
      repoModeHint.classList.remove("remote");
      pushToggleRow.classList.toggle("dimmed", !lastInspectedData?.remote);
    }

    updatePlanSummary();
  }

  function updatePlanSummary() {
    const year = yearInput.value || "?";
    const repoVal = repoInput.value.trim();
    const targetName = repoVal
      ? repoVal.split(/[\\/]/).filter(Boolean).slice(-1)[0].replace(/\.git$/i, "")
      : "awaiting repository";

    const pushNote = looksLikeRemote(repoVal) || lastInspectedData?.remote
      ? pushToggle.checked ? "push enabled" : "local only (push off)"
      : "local commit";

    if (currentMode === "text") {
      if (hasCustomEdits) {
        const total = Object.values(customDayCounts).reduce((a, b) => a + b, 0);
        planSummaryText.textContent = `Custom drawing (${total} commits) in ${year} · ${targetName} · ${pushNote}`;
        return;
      }
      const label = (textInput.value || "").trim().toUpperCase() || "...";
      const total = lastPreviewPayload?.mode === "text" ? lastPreviewPayload.count : "?";
      planSummaryText.textContent = `"${label}" (${total} commits) in ${year} · ${targetName} · ${pushNote}`;
      return;
    }

    const count = countInput.value || "?";
    planSummaryText.textContent = `${count} commits in ${year} · ${targetName} · ${pushNote}`;
  }

  function showFormError(msg) {
    if (!msg) {
      formError.hidden = true;
      formError.textContent = "";
      return;
    }
    formError.textContent = msg;
    formError.hidden = false;
  }

  function syncPresetChips(selector, attr, activeValue) {
    document.querySelectorAll(selector).forEach((btn) => {
      btn.classList.toggle("active", btn.getAttribute(attr) === String(activeValue));
    });
  }

  function formatIsoUtc(dateObj) {
    const y = dateObj.getUTCFullYear();
    const m = String(dateObj.getUTCMonth() + 1).padStart(2, "0");
    const d = String(dateObj.getUTCDate()).padStart(2, "0");
    return `${y}-${m}-${d}`;
  }

  function levelForCount(count, maxPerDay) {
    if (!count) return "lv-0";
    if (maxPerDay <= 4) {
      return `lv-${Math.min(4, count)}`;
    }
    const ratio = count / maxPerDay;
    if (ratio <= 0.25) return "lv-1";
    if (ratio <= 0.5) return "lv-2";
    if (ratio <= 0.75) return "lv-3";
    return "lv-4";
  }

  function updatePreviewSub() {
    const yr = String(yearInput.value);
    const existingCount = lastInspectedData?.by_year?.[yr];
    const addingCount = currentMode === "text"
      ? (hasCustomEdits ? Object.values(customDayCounts).reduce((a, b) => a + b, 0) : (lastPreviewPayload?.count || 0))
      : (countInput.value || 0);
    if (existingCount) {
      previewSub.textContent = `Existing in ${yr}: ${existingCount} commits · Adding +${addingCount} new commits`;
    } else if (currentMode === "text" && hasCustomEdits) {
      previewSub.textContent = "Custom pixel art · Click or drag squares to draw/erase";
    } else if (currentMode === "text" && lastPreviewPayload?.text_layout) {
      const tl = lastPreviewPayload.text_layout;
      previewSub.textContent = `Banner "${tl.text}" (${tl.font}) · ${tl.lit_days} lit days × ${tl.commits_per_pixel}/pixel · click squares to customize`;
    } else {
      previewSub.textContent = "Weekday-weighted random distribution across 53 weeks";
    }
  }

  function computeCustomStats(year, dayCounts) {
    const entries = Object.entries(dayCounts).filter(([, c]) => c > 0).sort(([a], [b]) => a.localeCompare(b));
    let total = 0;
    let weekdayCommits = 0;
    let weekendCommits = 0;
    let maxPerDay = 0;
    const activeSet = new Set();

    entries.forEach(([iso, cnt]) => {
      total += cnt;
      activeSet.add(iso);
      if (cnt > maxPerDay) maxPerDay = cnt;
      const [y, m, d] = iso.split("-").map(Number);
      const dayOfWeek = new Date(Date.UTC(y, m - 1, d)).getUTCDay();
      if (dayOfWeek === 0 || dayOfWeek === 6) {
        weekendCommits += cnt;
      } else {
        weekdayCommits += cnt;
      }
    });

    let bestStreak = 0;
    let streak = 0;
    const cursor = new Date(Date.UTC(year, 0, 1));
    const end = new Date(Date.UTC(year, 11, 31));
    while (cursor <= end) {
      if (activeSet.has(formatIsoUtc(cursor))) {
        streak += 1;
        if (streak > bestStreak) bestStreak = streak;
      } else {
        streak = 0;
      }
      cursor.setUTCDate(cursor.getUTCDate() + 1);
    }

    return {
      total_commits: total,
      active_days: entries.length,
      weekday_commits: weekdayCommits,
      weekend_commits: weekendCommits,
      max_per_day: maxPerDay,
      longest_streak: bestStreak,
      first_date: entries.length ? entries[0][0] : null,
      last_date: entries.length ? entries[entries.length - 1][0] : null,
    };
  }

  function renderHeatmap(payload) {
    lastPreviewPayload = payload;
    const { year, day_counts: dayCounts, stats } = payload;
    if (payload.mode === "custom") {
      previewTitle.textContent = `Custom drawing -> ${stats.total_commits} commits in ${year}`;
    } else if (payload.mode === "text" && payload.text_layout) {
      previewTitle.textContent = `"${payload.text_layout.text}" -> ${stats.total_commits} commits in ${year}`;
    } else {
      previewTitle.textContent = `${stats.total_commits} commits projected in ${year}`;
    }
    updatePreviewSub();
    updatePlanSummary();

    statActiveDays.textContent = `${stats.active_days} days`;
    statStreak.textContent = `${stats.longest_streak} days`;
    statSplit.textContent = `${stats.weekday_commits} / ${stats.weekend_commits}`;
    statMaxDay.textContent = `${stats.max_per_day} commits`;
    statSpan.textContent =
      stats.first_date && stats.last_date ? `${stats.first_date.slice(5)} .. ${stats.last_date.slice(5)}` : "—";

    const jan1 = new Date(Date.UTC(year, 0, 1));
    const dec31 = new Date(Date.UTC(year, 11, 31));
    const gridStart = new Date(jan1);
    gridStart.setUTCDate(jan1.getUTCDate() - jan1.getUTCDay());

    const gridEnd = new Date(dec31);
    gridEnd.setUTCDate(dec31.getUTCDate() + (6 - dec31.getUTCDay()));

    heatmapGrid.innerHTML = "";
    monthRow.innerHTML = "";

    const monthStartCols = new Map();
    const cursor = new Date(gridStart);
    let colIdx = 0;

    while (cursor <= gridEnd) {
      const weekCol = document.createElement("div");
      weekCol.className = "week-col";

      for (let row = 0; row < 7; row += 1) {
        const cell = document.createElement("span");
        cell.className = "cell";

        if (cursor.getUTCFullYear() === year) {
          const iso = formatIsoUtc(cursor);
          const count = dayCounts[iso] || 0;
          cell.classList.add(levelForCount(count, stats.max_per_day));
          cell.dataset.date = iso;
          cell.dataset.count = String(count);

          const m = cursor.getUTCMonth();
          if (!monthStartCols.has(m)) {
            monthStartCols.set(m, colIdx);
          }
        } else {
          cell.classList.add("outside");
        }

        weekCol.appendChild(cell);
        cursor.setUTCDate(cursor.getUTCDate() + 1);
      }

      heatmapGrid.appendChild(weekCol);
      colIdx += 1;
    }

    matrixShell.style.setProperty("--week-cols", String(colIdx));

    const colToMonth = new Map();
    monthStartCols.forEach((weekIndex, monthIndex) => {
      colToMonth.set(weekIndex, MONTHS[monthIndex]);
    });

    for (let i = 0; i < colIdx; i += 1) {
      const slot = document.createElement("span");
      if (colToMonth.has(i)) {
        slot.className = "month-label";
        slot.textContent = colToMonth.get(i);
      }
      monthRow.appendChild(slot);
    }
  }

  function renderCustomHeatmap() {
    const year = Number(yearInput.value) || 2025;
    const stats = computeCustomStats(year, customDayCounts);
    renderHeatmap({
      mode: "custom",
      year,
      count: stats.total_commits,
      day_counts: customDayCounts,
      stats,
    });
  }

  async function refreshPreview(forceNewSeed = false) {
    const year = Number(yearInput.value);
    if (!Number.isInteger(year) || year < 1970 || year > 2100) return;

    if (currentMode === "text" && hasCustomEdits) {
      renderCustomHeatmap();
      return;
    }

    let payloadBody;
    if (currentMode === "text") {
      const text = textInput.value;
      clearTextBtn.hidden = !text;
      if (!text.trim()) {
        hasCustomEdits = true;
        customDayCounts = {};
        textWidthMeter.textContent = "0 / 51 cols";
        textWidthMeter.classList.remove("over");
        roomHint.textContent = "Blank canvas — type a word or click squares to draw.";
        roomHint.classList.remove("over");
        showFormError("");
        renderCustomHeatmap();
        return;
      }
      payloadBody = {
        mode: "text",
        year,
        text,
        font: currentFont,
        intensity: currentIntensity,
        align: currentAlign,
        seed: seedInput.value ? Number(seedInput.value) : null,
      };
    } else {
      const count = Number(countInput.value);
      if (!Number.isInteger(count) || count < 1 || count > 10000) return;
      const seed = forceNewSeed ? null : seedInput.value ? Number(seedInput.value) : null;
      payloadBody = { mode: "random", year, count, seed };
    }

    try {
      const res = await fetch("/api/preview", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payloadBody),
      });
      const data = await res.json();
      if (!res.ok) {
        if (currentMode === "text") {
          textWidthMeter.classList.add("over");
          roomHint.textContent = data.error || "Text exceeds graph width.";
          roomHint.classList.add("over");
        }
        showFormError(data.error || "Unable to preview distribution.");
        return;
      }
      showFormError("");
      if (data.text_layout) {
        const tl = data.text_layout;
        textWidthMeter.textContent = `${tl.columns_used} / ${tl.columns_available} cols`;
        textWidthMeter.classList.toggle("over", !tl.fits);
        if (!tl.fits) {
          roomHint.textContent = `Too wide by ${tl.columns_used - tl.columns_available} cols.`;
          roomHint.classList.add("over");
        } else if (tl.approx_more_letters > 0) {
          roomHint.textContent = `Room for ${tl.approx_more_letters} more letter${tl.approx_more_letters === 1 ? "" : "s"}.`;
          roomHint.classList.remove("over");
        } else {
          roomHint.textContent = "Full width used.";
          roomHint.classList.remove("over");
        }
      }
      if (currentMode === "text") {
        customDayCounts = { ...(data.day_counts || {}) };
      }
      seedInput.value = String(data.seed);
      seedBadge.textContent = `#${data.seed}`;
      renderHeatmap(data);
    } catch (err) {
      showFormError(`Preview error: ${err.message}`);
    }
  }

  function schedulePreview() {
    clearTimeout(previewTimer);
    previewTimer = setTimeout(() => refreshPreview(false), 180);
  }

  function createKvRow(key, value) {
    const row = document.createElement("div");
    row.className = "kv-row";
    const kEl = document.createElement("span");
    kEl.className = "kv-key";
    kEl.textContent = key;
    const vEl = document.createElement("span");
    vEl.className = "kv-val";
    vEl.textContent = value;
    row.append(kEl, vEl);
    return row;
  }

  function renderInspectResult(data) {
    lastInspectedData = data;
    inspectBody.innerHTML = "";
    const kv = document.createElement("div");
    kv.className = "kv-list";

    if (data.exists_locally) {
      kv.append(
        createKvRow("Status", "Existing local Git repository"),
        createKvRow("Path", data.repo_dir),
        createKvRow("Branch", data.branch || "main"),
        createKvRow("Remote", data.remote || "None (local only)"),
        createKvRow("Total commits", String(data.total_commits))
      );
      inspectBody.appendChild(kv);

      const years = Object.entries(data.by_year || {});
      if (years.length > 0) {
        const maxYrCount = Math.max(...years.map(([, cnt]) => cnt), 1);
        const bars = document.createElement("div");
        bars.className = "year-bars";
        const selectedYear = String(yearInput.value);

        years.forEach(([yr, cnt]) => {
          const row = document.createElement("div");
          row.className = `year-bar-row${yr === selectedYear ? " highlight" : ""}`;

          const yrLbl = document.createElement("span");
          yrLbl.textContent = yr;

          const track = document.createElement("div");
          track.className = "year-bar-track";
          const fill = document.createElement("div");
          fill.className = "year-bar-fill";
          fill.style.width = `${Math.max(6, Math.round((cnt / maxYrCount) * 100))}%`;
          track.appendChild(fill);

          const cntLbl = document.createElement("span");
          cntLbl.className = "year-bar-count";
          cntLbl.textContent = String(cnt);

          row.append(yrLbl, track, cntLbl);
          bars.appendChild(row);
        });
        inspectBody.appendChild(bars);
      }
    } else if (data.is_remote) {
      kv.append(
        createKvRow("Status", data.empty_remote ? "Reachable empty remote" : "Reachable remote repository"),
        createKvRow("Remote URL", data.remote),
        createKvRow("Refs detected", String(data.refs_count))
      );
      inspectBody.appendChild(kv);
    } else {
      kv.append(
        createKvRow("Status", "New local repository (will initialize)"),
        createKvRow("Target path", data.repo_dir)
      );
      inspectBody.appendChild(kv);
    }

    updateRepoAffordances();
    updatePreviewSub();
  }

  async function inspectRepo() {
    const repo = repoInput.value.trim();
    if (!repo) {
      showFormError("Enter a repository URL or local path to inspect.");
      return;
    }
    showFormError("");
    inspectBody.innerHTML = "";
    const loading = document.createElement("p");
    loading.className = "muted";
    loading.textContent = "Inspecting repository...";
    inspectBody.appendChild(loading);

    try {
      const res = await fetch("/api/inspect", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ repo }),
      });
      const data = await res.json();
      if (!res.ok) {
        lastInspectedData = null;
        inspectBody.innerHTML = "";
        const errP = document.createElement("p");
        errP.className = "muted";
        errP.style.color = "#ffa198";
        errP.textContent = data.error || "Inspection failed.";
        inspectBody.appendChild(errP);
        return;
      }
      renderInspectResult(data);
    } catch (err) {
      lastInspectedData = null;
      inspectBody.innerHTML = "";
      const errP = document.createElement("p");
      errP.className = "muted";
      errP.style.color = "#ffa198";
      errP.textContent = `Inspection failed: ${err.message}`;
      inspectBody.appendChild(errP);
    }
  }

  function renderRepoChips(localRepos, systemRepos) {
    detectedRepos.innerHTML = "";
    const seenValues = new Set();

    const addChip = (label, value, title) => {
      if (!value || seenValues.has(value.toLowerCase())) return;
      seenValues.add(value.toLowerCase());
      const chip = document.createElement("button");
      chip.type = "button";
      chip.className = "chip";
      chip.textContent = label;
      chip.title = title || value;
      chip.addEventListener("click", () => {
        repoInput.value = value;
        updateRepoAffordances();
        inspectRepo();
        refreshUserDetection();
      });
      detectedRepos.appendChild(chip);
    };

    (localRepos || []).forEach((repo) => {
      addChip(repo.remote ? `${repo.label} (local)` : repo.label, repo.label, repo.repo_dir);
      if (repo.remote) {
        addChip(repo.remote.split("/").slice(-1)[0], repo.remote, repo.remote);
      }
    });

    (systemRepos || []).slice(0, 6).forEach((repo) => {
      addChip(repo.name, repo.clone_url, repo.clone_url);
    });
  }

  function updateIdentityPill() {
    const sys = lastDetectedUserInfo?.system_user || {};
    const baseCfg = lastDetectedUserInfo?.git_config || {};
    const effectiveName = userNameInput.value.trim() || sys.name || baseCfg["user.name"] || "";
    const effectiveEmail = userEmailInput.value.trim() || sys.email || baseCfg["user.email"] || "";
    if (effectiveName && effectiveEmail) {
      identityText.textContent = `${effectiveName} <${effectiveEmail}>`;
      identityDot.classList.remove("warn");
    } else if (effectiveName) {
      identityText.textContent = `${effectiveName} (add GitHub email)`;
      identityDot.classList.add("warn");
    } else {
      identityText.textContent = "Git identity missing — set below";
      identityDot.classList.add("warn");
    }
  }

  function renderDetectedUserInfo(info) {
    lastDetectedUserInfo = info;
    const sys = info?.system_user || {};
    const ghOwner = info?.github_owner;
    const ghCli = info?.gh_cli;
    const rec = info?.recommended;
    const warnings = info?.warnings || [];
    const baseCfg = info?.git_config || {};

    if (!userEditedName && sys.name) {
      userNameInput.value = sys.name;
    }
    if (!userEditedEmail && sys.email) {
      userEmailInput.value = sys.email;
    }

    updateIdentityPill();
    renderRepoChips(lastLocalRepos, sys.repos || []);

    if (!userNameInput.value.trim() || !userEmailInput.value.trim()) {
      if (identityDetails) {
        identityDetails.open = true;
      }
    }

    const activeName = userNameInput.value.trim() || baseCfg["user.name"] || "";
    const activeEmail = userEmailInput.value.trim() || baseCfg["user.email"] || "";
    const profile = ghOwner || ghCli || (sys.login ? { login: sys.login, name: sys.name, created_year: sys.created_year } : null);

    const needsApply = Boolean(
      rec &&
        rec.email &&
        (activeEmail.toLowerCase() !== rec.email.toLowerCase() || activeName !== rec.name)
    );

    const activeWarnings = warnings.filter((w) => {
      if (
        w.includes("Local Git email belongs to") &&
        rec?.email &&
        userEmailInput.value.trim().toLowerCase() === rec.email.toLowerCase()
      ) {
        return false;
      }
      if (
        w.includes("Local Git user.name or user.email is not configured") &&
        userNameInput.value.trim() &&
        userEmailInput.value.trim()
      ) {
        return false;
      }
      return true;
    });

    if (!profile && activeWarnings.length === 0) {
      detectedUserCard.hidden = true;
      return;
    }

    detectedUserCard.hidden = false;
    detectedUserCard.classList.toggle("has-warning", activeWarnings.length > 0);

    if (profile) {
      const createdNote = profile.created_year ? ` · joined ${profile.created_year}` : "";
      const originTag = ghOwner ? "" : sys.source ? ` (${sys.source})` : "";
      detectedUserTitle.textContent = `System User: @${profile.login}${originTag}${createdNote}`;
      const displayName = (ghOwner ? rec?.name : activeName) || profile.name || profile.login;
      const displayEmail = (ghOwner ? rec?.email : activeEmail) || sys.email || "";
      detectedUserMeta.textContent = displayEmail ? `${displayName} <${displayEmail}>` : displayName;
    } else {
      detectedUserTitle.textContent = "Git Identity Notice";
      detectedUserMeta.textContent = "Configure git user.name and verified GitHub user.email.";
    }

    if (needsApply) {
      applyDetectedUserBtn.hidden = false;
      applyDetectedUserBtn.textContent = rec.login ? `Use @${rec.login}` : "Use Detected";
    } else {
      applyDetectedUserBtn.hidden = true;
    }

    detectedWarnings.innerHTML = "";
    if (activeWarnings.length > 0) {
      detectedWarnings.hidden = false;
      activeWarnings.forEach((msg) => {
        const li = document.createElement("li");
        li.textContent = msg;
        detectedWarnings.appendChild(li);
      });
    } else {
      detectedWarnings.hidden = true;
    }
  }

  async function refreshUserDetection() {
    try {
      const res = await fetch("/api/detect-user", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          repo: repoInput.value.trim(),
          year: yearInput.value ? Number(yearInput.value) : null,
        }),
      });
      if (!res.ok) return;
      const info = await res.json();
      renderDetectedUserInfo(info);
    } catch {
      // Non-fatal if offline or server busy
    }
  }

  function scheduleUserDetection() {
    clearTimeout(detectUserTimer);
    detectUserTimer = setTimeout(refreshUserDetection, 320);
  }

  async function loadDefaults() {
    try {
      const res = await fetch("/api/defaults");
      const data = await res.json();
      const repos = data.local_repos || [];
      lastLocalRepos = repos;

      if (data.user_info) {
        renderDetectedUserInfo(data.user_info);
      } else {
        lastDetectedUserInfo = { git_config: data.identity || {} };
        updateIdentityPill();
        renderRepoChips(repos, []);
      }

      if (!repoInput.value && repos.length > 0) {
        repoInput.value = repos[0].label;
        renderInspectResult({ exists_locally: true, ...repos[0] });
      }
      updateRepoAffordances();
      refreshUserDetection();
    } catch {
      identityText.textContent = "Unable to inspect local git defaults";
    }
  }

  function setRunningState(isRunning) {
    submitBtn.disabled = isRunning;
    btnSpinner.hidden = !isRunning;
    btnLabel.textContent = isRunning ? "Generating Commits..." : "Generate & Commit";
  }

  function setJobBadge(status) {
    jobStatusBadge.className = `status-badge ${status}`;
    jobStatusBadge.textContent = status.toUpperCase();
  }

  async function pollJob(jobId) {
    try {
      const res = await fetch(`/api/jobs/${jobId}`);
      const job = await res.json();
      if (!res.ok) {
        clearInterval(activeJobTimer);
        setRunningState(false);
        setJobBadge("failed");
        return;
      }

      const pct = job.total > 0 ? Math.round((job.progress / job.total) * 100) : 0;
      progressFill.style.width = `${pct}%`;
      progressText.textContent = `${job.progress} / ${job.total} (${pct}%)`;
      consoleLog.textContent = (job.logs || []).join("\n") || "Starting...";
      consoleLog.scrollTop = consoleLog.scrollHeight;
      setJobBadge(job.status);

      if (job.status === "completed" || job.status === "failed") {
        clearInterval(activeJobTimer);
        activeJobTimer = null;
        setRunningState(false);

        if (job.status === "failed" && job.error) {
          showFormError(job.error);
        } else if (job.result) {
          const resData = job.result;
          successBanner.hidden = false;
          let prefix = `Added ${resData.generated_count} commits (${resData.target_year})`;
          if (resData.mode === "text" && resData.text) {
            prefix = `Rendered "${resData.text}" (${resData.generated_count} commits, ${resData.target_year})`;
          } else if (resData.mode === "custom") {
            prefix = `Rendered custom drawing (${resData.generated_count} commits, ${resData.target_year})`;
          }
          successMessage.textContent = resData.pushed
            ? `${prefix} and pushed to ${resData.branch}.`
            : `${prefix} locally on ${resData.branch}.`;

          const webUrl = toWebRepoUrl(resData.remote);
          if (webUrl && resData.pushed) {
            repoExternalLink.href = webUrl;
            repoExternalLink.hidden = false;
          } else {
            repoExternalLink.hidden = true;
          }

          await loadDefaults();
          await inspectRepo();
        }
      }
    } catch (err) {
      clearInterval(activeJobTimer);
      activeJobTimer = null;
      setRunningState(false);
      setJobBadge("failed");
      showFormError(`Polling error: ${err.message}`);
    }
  }

  function makeIdempotencyKey() {
    if (window.crypto && typeof window.crypto.randomUUID === "function") {
      return window.crypto.randomUUID();
    }
    return `run-${Date.now()}-${Math.random().toString(16).slice(2)}`;
  }

  commitForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    showFormError("");
    successBanner.hidden = true;

    const year = Number(yearInput.value);
    const count = Number(countInput.value);
    const repo = repoInput.value.trim();
    const seed = seedInput.value ? Number(seedInput.value) : null;

    const isCustomSubmission = currentMode === "text" && (hasCustomEdits || !textInput.value.trim());
    const customTotal = Object.values(customDayCounts).reduce((a, b) => a + b, 0);

    if (!Number.isInteger(year) || year < 1970 || year > 2100) {
      showFormError("Target year must be between 1970 and 2100.");
      return;
    }
    if (currentMode === "random" && (!Number.isInteger(count) || count < 1 || count > 10000)) {
      showFormError("Number of commits must be between 1 and 10,000.");
      return;
    }
    if (isCustomSubmission && customTotal < 1) {
      showFormError("Graph is empty. Type a word or click squares to draw at least one commit.");
      return;
    }
    if (!repo) {
      showFormError("Please enter a target repository URL or local path.");
      return;
    }

    const expectedTotal = isCustomSubmission ? customTotal : (currentMode === "text" ? (lastPreviewPayload?.count || 0) : count);
    setRunningState(true);
    setJobBadge("running");
    progressFill.style.width = "0%";
    progressText.textContent = `0 / ${expectedTotal} (0%)`;
    consoleLog.textContent = "Submitting job...";

    const runPayload = {
      mode: isCustomSubmission ? "custom" : currentMode,
      year,
      repo,
      seed,
      push: pushToggle.checked,
      user_name: userNameInput.value.trim(),
      user_email: userEmailInput.value.trim(),
      idempotency_key: makeIdempotencyKey(),
    };
    if (isCustomSubmission) {
      runPayload.day_counts = customDayCounts;
    } else if (currentMode === "text") {
      runPayload.text = textInput.value;
      runPayload.font = currentFont;
      runPayload.intensity = currentIntensity;
      runPayload.align = currentAlign;
    } else {
      runPayload.count = count;
    }

    try {
      const res = await fetch("/api/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(runPayload),
      });
      const data = await res.json();
      if (!res.ok) {
        setRunningState(false);
        setJobBadge("failed");
        showFormError(data.error || "Failed to start commit job.");
        return;
      }

      clearInterval(activeJobTimer);
      activeJobTimer = setInterval(() => pollJob(data.job_id), 350);
      pollJob(data.job_id);
    } catch (err) {
      setRunningState(false);
      setJobBadge("failed");
      showFormError(`Request failed: ${err.message}`);
    }
  });

  function setMode(mode) {
    currentMode = mode === "text" ? "text" : "random";
    randomControls.hidden = currentMode !== "random";
    textControls.hidden = currentMode !== "text";
    rerollBtn.hidden = currentMode === "text";
    clearGraphBtn.hidden = currentMode !== "text";
    heatmapGrid.classList.toggle("heatmap-grid-drawable", currentMode === "text");
    hasCustomEdits = false;

    document.querySelectorAll(".mode-tab").forEach((tab) => {
      const active = tab.getAttribute("data-mode") === currentMode;
      tab.classList.toggle("active", active);
      tab.setAttribute("aria-selected", active ? "true" : "false");
    });

    showFormError("");
    updatePlanSummary();
    refreshPreview(false);
  }

  function applyPaintToCell(cell) {
    if (currentMode !== "text" || !cell || !cell.dataset.date) return;
    const iso = cell.dataset.date;
    hasCustomEdits = true;
    if (paintValue > 0) {
      customDayCounts[iso] = paintValue;
    } else {
      delete customDayCounts[iso];
    }
    const year = Number(yearInput.value) || 2025;
    const stats = computeCustomStats(year, customDayCounts);
    cell.dataset.count = String(paintValue);
    cell.className = `cell ${levelForCount(paintValue, Math.max(4, stats.max_per_day))}`;
    previewTitle.textContent = `Custom drawing -> ${stats.total_commits} commits in ${year}`;
    statActiveDays.textContent = `${stats.active_days} days`;
    statStreak.textContent = `${stats.longest_streak} days`;
    statSplit.textContent = `${stats.weekday_commits} / ${stats.weekend_commits}`;
    statMaxDay.textContent = `${stats.max_per_day} commits`;
    statSpan.textContent =
      stats.first_date && stats.last_date ? `${stats.first_date.slice(5)} .. ${stats.last_date.slice(5)}` : "—";
    updatePreviewSub();
    updatePlanSummary();
  }

  heatmapGrid.addEventListener("mousedown", (e) => {
    if (currentMode !== "text") return;
    const cell = e.target.closest(".cell[data-date]");
    if (!cell) return;
    e.preventDefault();
    const cur = Number(cell.dataset.count || 0);
    paintValue = cur > 0 ? 0 : currentIntensity;
    isPainting = true;
    applyPaintToCell(cell);
  });

  heatmapGrid.addEventListener("mouseover", (e) => {
    if (!isPainting || currentMode !== "text") return;
    const cell = e.target.closest(".cell[data-date]");
    if (cell) applyPaintToCell(cell);
  });

  window.addEventListener("mouseup", () => {
    if (isPainting) {
      isPainting = false;
      renderCustomHeatmap();
    }
  });

  document.querySelectorAll(".mode-tab").forEach((tab) => {
    tab.addEventListener("click", () => setMode(tab.getAttribute("data-mode")));
  });

  fontSelect.addEventListener("change", () => {
    currentFont = fontSelect.value || "classic";
    hasCustomEdits = false;
    refreshPreview(false);
  });

  clearTextBtn.addEventListener("click", () => {
    textInput.value = "";
    syncPresetChips("[data-text]", "data-text", "");
    hasCustomEdits = true;
    customDayCounts = {};
    refreshPreview(false);
    textInput.focus();
  });

  clearGraphBtn.addEventListener("click", () => {
    textInput.value = "";
    syncPresetChips("[data-text]", "data-text", "");
    hasCustomEdits = true;
    customDayCounts = {};
    refreshPreview(false);
  });

  document.querySelectorAll("[data-text]").forEach((btn) => {
    btn.addEventListener("click", () => {
      hasCustomEdits = false;
      textInput.value = btn.getAttribute("data-text");
      syncPresetChips("[data-text]", "data-text", textInput.value.toUpperCase());
      refreshPreview(false);
    });
  });

  document.querySelectorAll("[data-align]").forEach((btn) => {
    btn.addEventListener("click", () => {
      hasCustomEdits = false;
      currentAlign = btn.getAttribute("data-align") || "left";
      syncPresetChips("[data-align]", "data-align", currentAlign);
      refreshPreview(false);
    });
  });

  document.querySelectorAll("[data-intensity]").forEach((btn) => {
    btn.addEventListener("click", () => {
      hasCustomEdits = false;
      currentIntensity = Number(btn.getAttribute("data-intensity")) || 4;
      syncPresetChips("[data-intensity]", "data-intensity", currentIntensity);
      refreshPreview(false);
    });
  });

  textInput.addEventListener("input", () => {
    hasCustomEdits = false;
    syncPresetChips("[data-text]", "data-text", textInput.value.trim().toUpperCase());
    schedulePreview();
  });

  document.querySelectorAll("[data-year]").forEach((btn) => {
    btn.addEventListener("click", () => {
      yearInput.value = btn.getAttribute("data-year");
      syncPresetChips("[data-year]", "data-year", yearInput.value);
      customDayCounts = {};
      if (!textInput.value.trim()) hasCustomEdits = true;
      else hasCustomEdits = false;
      updatePlanSummary();
      refreshPreview(false);
      scheduleUserDetection();
      if (lastInspectedData?.exists_locally) {
        renderInspectResult(lastInspectedData);
      }
    });
  });

  document.querySelectorAll("[data-count]").forEach((btn) => {
    btn.addEventListener("click", () => {
      countInput.value = btn.getAttribute("data-count");
      syncPresetChips("[data-count]", "data-count", countInput.value);
      updatePlanSummary();
      refreshPreview(false);
    });
  });

  yearInput.addEventListener("input", () => {
    syncPresetChips("[data-year]", "data-year", yearInput.value);
    customDayCounts = {};
    if (!textInput.value.trim()) hasCustomEdits = true;
    else hasCustomEdits = false;
    updatePlanSummary();
    schedulePreview();
    scheduleUserDetection();
    if (lastInspectedData?.exists_locally) {
      renderInspectResult(lastInspectedData);
    }
  });

  countInput.addEventListener("input", () => {
    syncPresetChips("[data-count]", "data-count", countInput.value);
    updatePlanSummary();
    schedulePreview();
  });

  repoInput.addEventListener("input", () => {
    lastInspectedData = null;
    updateRepoAffordances();
    updatePreviewSub();
    scheduleUserDetection();
  });

  clearRepoBtn.addEventListener("click", () => {
    repoInput.value = "";
    lastInspectedData = null;
    updateRepoAffordances();
    updatePreviewSub();
    refreshUserDetection();
    repoInput.focus();
  });

  applyDetectedUserBtn.addEventListener("click", () => {
    const rec = lastDetectedUserInfo?.recommended;
    if (!rec) return;
    userNameInput.value = rec.name || "";
    userEmailInput.value = rec.email || "";
    userEditedName = true;
    userEditedEmail = true;
    if (identityDetails) identityDetails.open = true;
    renderDetectedUserInfo(lastDetectedUserInfo);
  });

  userNameInput.addEventListener("input", () => {
    userEditedName = Boolean(userNameInput.value.trim());
    if (lastDetectedUserInfo) {
      renderDetectedUserInfo(lastDetectedUserInfo);
    } else {
      updateIdentityPill();
    }
  });

  userEmailInput.addEventListener("input", () => {
    userEditedEmail = Boolean(userEmailInput.value.trim());
    if (lastDetectedUserInfo) {
      renderDetectedUserInfo(lastDetectedUserInfo);
    } else {
      updateIdentityPill();
    }
  });

  window.addEventListener("focus", refreshUserDetection);
  setInterval(() => {
    if (!document.hidden) {
      refreshUserDetection();
    }
  }, 5000);

  pushToggle.addEventListener("change", updatePlanSummary);
  seedInput.addEventListener("input", schedulePreview);
  rerollBtn.addEventListener("click", () => refreshPreview(true));
  inspectBtn.addEventListener("click", inspectRepo);

  heatmapGrid.addEventListener("mousemove", (e) => {
    const cell = e.target.closest(".cell[data-date]");
    if (!cell) {
      tooltip.hidden = true;
      return;
    }
    const count = Number(cell.dataset.count);
    const label = count === 1 ? "1 commit" : `${count} commits`;
    tooltip.textContent = `${label} · ${formatHumanDate(cell.dataset.date)}`;
    tooltip.hidden = false;

    const tipWidth = tooltip.offsetWidth || 180;
    const tipHeight = tooltip.offsetHeight || 28;
    const left = Math.min(e.clientX + 12, window.innerWidth - tipWidth - 12);
    const top = Math.max(8, e.clientY - tipHeight - 10);
    tooltip.style.left = `${left}px`;
    tooltip.style.top = `${top}px`;
  });

  heatmapGrid.addEventListener("mouseleave", () => {
    tooltip.hidden = true;
  });

  loadDefaults();
  refreshPreview(true);
  updateRepoAffordances();
})();
