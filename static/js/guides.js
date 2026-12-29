  // ============ 交互式攻略与地图路径控制（两段式目录 + 手机横竖屏适配） ============
  const guideDrawer = document.getElementById("guideDrawer");
  const gdDirView = document.getElementById("gdDirView");
  const gdStepView = document.getElementById("gdStepView");
  const gdDirList = document.getElementById("gdDirList");
  const gdDirSub = document.getElementById("gdDirSub");
  const gdSearchInput = document.getElementById("gdSearchInput");
  const gdSearchClear = document.getElementById("gdSearchClear");
  const gdCatPills = document.getElementById("gdCatPills");
  const gdStepsEl = document.getElementById("gdSteps");
  const gdTitleEl = document.getElementById("gdTitle");
  const gdSubEl = document.getElementById("gdSub");
  const gdWarnEl = document.getElementById("gdWarn");
  const gdSourceLink = document.getElementById("gdSourceLink");
  const gdExpandBtn = document.getElementById("gdExpandBtn");

  let gdActiveCat = "all";
  let gdMobileExpanded = false;

  const GD_CAT_FILTERS = [
    { key: "all", label: "全部" },
    { key: "missable", label: "易错过" },
    { key: "route", label: "按序路线" },
    { key: "quest", label: "支线/彩蛋" },
    { key: "vehicle", label: "稀有载具" },
    { key: "weapon", label: "武器/差事" },
    { key: "collect", label: "收集/垂钓" },
    { key: "custom", label: "自定义" },
    { key: "todo", label: "未完成" },
  ];

  const MISSABLE_GUIDE_IDS = new Set(["chapter_missables", "missing_persons", "no_tracker_hidden_vehicles"]);

  function parseGuideChapterReq(chStr) {
    const s = String(chStr || "");
    if (!s || s.includes("无章节")) return 0;
    if (/第五章|第5章/.test(s)) return 5;
    if (/第四章|第4章/.test(s)) return 4;
    if (/第三章|第3章/.test(s)) return 3;
    if (/第二章|第2章/.test(s)) return 2;
    if (/第一章|第1章/.test(s)) return 1;
    return 0;
  }

  function isGuideMissable(g) {
    return MISSABLE_GUIDE_IDS.has(g.id) || /易错过|单人前往|错过/.test((g.title || "") + " " + (g.warning || ""));
  }

  function cleanGuideTitle(t) {
    return String(t || "").replace(/^《给他爱6》|^《GTA6》/i, "").trim();
  }

  function getGuideDoneStats(g) {
    const steps = g.steps || [];
    let done = 0;
    for (const st of steps) {
      if (isGuideStepDone(g.id, st.order) || (st.landmarkId && collected.has(st.landmarkId))) done++;
    }
    return { done, total: steps.length };
  }

  function matchGuideCatFilter(g, key) {
    if (key === "all") return true;
    if (key === "custom") return !!g.isCustom;
    if (key === "missable") return isGuideMissable(g);
    if (key === "route") return g.ordered !== false && (g.steps || []).length > 1;
    if (key === "todo") {
      const st = getGuideDoneStats(g);
      return st.total > 0 && st.done < st.total;
    }
    const c = (g.category || "") + " " + (g.title || "");
    if (key === "quest") return /陌生人|怪胎|支线|彩蛋|解谜|任务流程/.test(c);
    if (key === "vehicle") return /载具|车辆|超跑|皮卡|摩托|飞机|球车|改装/.test(c);
    if (key === "weapon") return /武器|靶场|珠宝|贷款|差事|帮派|小刀/.test(c);
    if (key === "collect") {
      return !matchGuideCatFilter(g, "quest") && !matchGuideCatFilter(g, "vehicle") && !matchGuideCatFilter(g, "weapon");
    }
    return true;
  }

  let landmarkGuideIndex = new Map(); // landmarkId -> [{guide, stepIdx, step}]

  function rebuildLandmarkGuideIndex() {
    landmarkGuideIndex = new Map();
    for (const g of guidesCatalog) {
      const steps = g.steps || [];
      steps.forEach((st, idx) => {
        if (!st.landmarkId) return;
        const arr = landmarkGuideIndex.get(st.landmarkId) || [];
        arr.push({ guide: g, stepIdx: idx, step: st });
        landmarkGuideIndex.set(st.landmarkId, arr);
      });
    }
  }

  async function ensureGuidesLoaded() {
    if (guidesCatalog.length) return;
    const r = await fetch("/api/guides", { cache: "no-store" });
    const d = await r.json();
    if (!r.ok || !d.ok) throw new Error(d.error || "加载攻略失败");
    guidesCatalog = d.guides || [];
    rebuildLandmarkGuideIndex();
  }

  function renderGuideCatPills() {
    gdCatPills.innerHTML = GD_CAT_FILTERS.map(f =>
      `<button class="gd-pill${gdActiveCat === f.key ? " active" : ""}" data-gcat="${f.key}">${f.label}</button>`
    ).join("");
    gdCatPills.querySelectorAll(".gd-pill").forEach(btn => {
      btn.onclick = () => {
        gdActiveCat = btn.dataset.gcat;
        renderGuideCatPills();
        renderGuideDirectory();
      };
    });
  }

  function renderGuideDirectory() {
    const kw = (gdSearchInput.value || "").trim().toLowerCase();
    gdSearchClear.style.display = kw ? "block" : "none";

    const filtered = guidesCatalog.filter(g => {
      if (!matchGuideCatFilter(g, gdActiveCat)) return false;
      if (!kw) return true;
      const hay = `${g.title} ${g.subtitle} ${g.category} ${(g.steps || []).map(s => s.title + " " + s.landmarkName).join(" ")}`.toLowerCase();
      return hay.includes(kw);
    });
    // 未完成攻略优先展示，已全部完成的攻略自动沉底（组内保持原顺序）
    filtered.sort((a, b) => {
      const sa = getGuideDoneStats(a);
      const sb = getGuideDoneStats(b);
      const da = (sa.total > 0 && sa.done >= sa.total) ? 1 : 0;
      const db = (sb.total > 0 && sb.done >= sb.total) ? 1 : 0;
      return da - db;
    });

    let finishedGuides = 0;
    for (const g of guidesCatalog) {
      const s = getGuideDoneStats(g);
      if (s.total > 0 && s.done >= s.total) finishedGuides++;
    }
    gdDirSub.textContent = `共 ${guidesCatalog.length} 篇（已完成 ${finishedGuides} 篇） · 当前显示 ${filtered.length} 篇`;

    if (!filtered.length) {
      gdDirList.innerHTML = `<div style="padding:24px 12px;text-align:center;color:#9aa2b2;font-size:12.5px;">没有找到匹配的攻略，试试切换上方分类标签</div>`;
      return;
    }

    gdDirList.innerHTML = "";
    const frag = document.createDocumentFragment();
    for (const g of filtered) {
      const { done, total } = getGuideDoneStats(g);
      const allDone = total > 0 && done >= total;
      const isRoute = g.ordered !== false && total > 1;
      const modeText = isRoute ? `按序路线 · ${total}步` : (total > 1 ? `自由点位 · ${total}处` : "单点定位");
      const isCurrent = activeGuide && activeGuide.id === g.id;
      const pct = total > 0 ? Math.min(100, (done / total) * 100) : 0;
      const saveCh = Number((saveReport && saveReport.profile && saveReport.profile.chapter) || 0);
      const reqCh = parseGuideChapterReq(g.chapter);
      const missBadge = isGuideMissable(g) ? `<span class="gd-badge miss">易错过</span>` : "";
      const customBadge = g.isCustom ? `<span class="gd-badge custom">自定义</span>` : "";
      const customActs = g.isCustom
        ? `<span class="gd-card-acts"><button class="gd-mini-act" data-gact="export" title="导出此攻略 JSON">导出</button><button class="gd-mini-act danger" data-gact="delete" title="删除此自定义攻略">删除</button></span>`
        : "";
      let chBadge = "";
      if (saveCh > 0 && reqCh > 0) {
        if (saveCh < reqCh) chBadge = `<span class="gd-badge ch-lock">第${reqCh}章解锁</span>`;
        else chBadge = `<span class="gd-badge ch-ok">当前可做</span>`;
      }

      const card = document.createElement("div");
      card.className = "gd-card" + (isCurrent ? " current" : "");
      card.innerHTML = `
        <div class="gd-card-top">
          <div class="gd-card-title">${cleanGuideTitle(g.title)}</div>
          <span class="gd-card-prog ${allDone ? "done" : (done > 0 ? "partial" : "")}">${allDone ? "✓ 已完成" : `${done}/${total}`}</span>
        </div>
        <div class="gd-card-meta">
          <span class="gd-badge">${g.category || "攻略"}</span>
          <span class="gd-badge ${isRoute ? "route" : "pts"}">${modeText}</span>
          ${customBadge}${missBadge}${chBadge}
          ${g.chapter ? `<span>${g.chapter}</span>` : ""}
          ${isCurrent ? `<span style="color:var(--gold);font-weight:700;">● 地图显示中</span>` : ""}
          ${customActs}
        </div>
        <div class="prog-track thin" style="margin-top:6px;height:3px;"><div class="prog-fill" style="width:${pct.toFixed(1)}%"></div></div>
      `;
      card.querySelectorAll("[data-gact]").forEach(btn => {
        btn.onclick = async (ev) => {
          ev.stopPropagation();
          const act = btn.dataset.gact;
          if (act === "export") {
            exportGuideJson(g.id);
          } else if (act === "delete") {
            await deleteCustomGuideById(g);
          }
        };
      });
      card.onclick = () => openSpecificGuide(g);
      frag.appendChild(card);
    }
    gdDirList.appendChild(frag);
  }

  function showGuideDirectoryView() {
    gdDirView.style.display = "flex";
    gdStepView.style.display = "none";
    guideDrawer.classList.remove("step-mode", "m-expanded");
    renderGuideCatPills();
    renderGuideDirectory();
    flashSubView(gdDirView);
  }

  function updateMobileExpandBtn() {
    if (!gdExpandBtn || !activeGuide) return;
    const total = (activeGuide.steps || []).length;
    const lbl = gdExpandBtn.querySelector(".btn-lbl") || gdExpandBtn;
    lbl.textContent = gdMobileExpanded ? "收起单步" : `全部(${total})`;
  }

  function openSpecificGuide(g, autoFit = true) {
    if (typeof stopSmartSweep === "function") stopSmartSweep(true);
    activeGuide = g;
    activeGuideStepIdx = 0;
    gdMobileExpanded = false;
    gdDirView.style.display = "none";
    gdStepView.style.display = "flex";
    guideDrawer.classList.add("step-mode");
    guideDrawer.classList.remove("m-expanded");
    gdWarnEl.classList.add("collapsed");
    updateMobileExpandBtn();
    renderGuideSteps();
    flashSubView(gdStepView);
    if (autoFit) {
      if ((g.steps || []).length === 1) {
        selectGuideStep(0, true);
      } else {
        fitGuideRoute();
      }
    }
    if (typeof renderMiniPrompter === "function") renderMiniPrompter();
  }

  function fitGuideRoute() {
    if (!activeGuide || !activeGuide.steps.length) return;
    if (activeGuide.steps.length === 1) {
      selectGuideStep(0, true);
      return;
    }
    let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
    for (let i = 0; i < activeGuide.steps.length; i++) {
      const wp = getGuideStepWorldPos(activeGuide.steps[i], i, activeGuide.steps);
      if (!wp) continue;
      if (wp[0] < minX) minX = wp[0];
      if (wp[0] > maxX) maxX = wp[0];
      if (wp[1] < minY) minY = wp[1];
      if (wp[1] > maxY) maxY = wp[1];
    }
    if (!isFinite(minX)) return;
    const isPortrait = window.innerWidth <= 768 && window.innerHeight > window.innerWidth;
    const isShortLand = window.innerHeight <= 520 && window.innerWidth > window.innerHeight;
    const drawerW = isPortrait ? 0 : (isShortLand ? Math.min(256, window.innerWidth * 0.34) : 380);
    const drawerH = isPortrait ? 240 : 100;
    const availW = Math.max(200, uiCanvas.clientWidth - drawerW - 24);
    const availH = Math.max(180, uiCanvas.clientHeight - drawerH - 24);
    const spanX = Math.max(180, (maxX - minX) * 1.45);
    const spanY = Math.max(180, (maxY - minY) * 1.45);
    const z = Math.max(0.06, Math.min(0.65, Math.min(availW / spanX, availH / spanY)));
    // 居中偏移：让路线中心落在未被抽屉遮挡的地图可视区中央
    const cx = (minX + maxX) / 2 + (drawerW > 0 ? (drawerW / 2) / z : 0);
    const cy = (minY + maxY) / 2 + (isPortrait ? (drawerH / 3) / z : 0);
    targetCam = { x: cx, y: cy, zoom: z };
    needsRender = true;
  }

  function renderGuideSteps() {
    if (!activeGuide) return;
    const { done: doneCnt, total } = getGuideDoneStats(activeGuide);
    gdTitleEl.textContent = cleanGuideTitle(activeGuide.title);
    const modeTag = activeGuide.ordered === false ? "自由点位" : (total > 1 ? "按序路线" : "单点定位");
    gdSubEl.textContent = `${activeGuide.category} · 进度 ${doneCnt}/${total} · ${modeTag}`;
    updateMobileExpandBtn();

    if (activeGuide.sourceUrl) {
      gdSourceLink.href = activeGuide.sourceUrl;
      gdSourceLink.style.display = "inline";
    } else {
      gdSourceLink.style.display = "none";
    }
    if (activeGuide.warning) {
      gdWarnEl.innerHTML = `<span style="display:inline-flex;align-items:flex-start;gap:5px;">${lineIco("warn", "sm")}<span>${activeGuide.warning}</span></span>`;
      gdWarnEl.style.display = "block";
    } else {
      gdWarnEl.style.display = "none";
    }

    gdStepsEl.innerHTML = "";
    activeGuide.steps.forEach((st, idx) => {
      const isCur = idx === activeGuideStepIdx;
      const stepDone = isGuideStepDone(activeGuide.id, st.order);
      const lmDone = st.landmarkId ? collected.has(st.landmarkId) : false;
      const done = stepDone || lmDone;
      const card = document.createElement("div");
      card.className = "gd-step" + (isCur ? " active" : "") + (st.optional ? " optional" : "") + (done ? " done" : "");
      card.dataset.sidx = String(idx);
      card.innerHTML = `
        <div class="gd-step-head">
          <div class="gd-num">${done ? "✓" : st.order}</div>
          <div class="gd-stitle">${st.title} <span style="color:var(--muted);font-weight:500;font-size:11px;">(${idx + 1}/${total})</span></div>
        </div>
        <div class="gd-body">${st.summary}${st.tip ? `<div class="gd-tip" style="display:flex;align-items:flex-start;gap:5px;">${lineIco("bulb", "sm")}<span>${st.tip}</span></div>` : ""}</div>
        <div class="gd-actions">
          <button class="gd-mini-btn ${stepDone ? "checked" : ""}" data-act="toggle-step">${stepDone ? "✓ 本步已做" : "☐ 记为已做"}</button>
          ${st.landmarkId ? `<button class="gd-mini-btn ${lmDone ? "checked" : ""}" data-act="toggle-lm" style="display:inline-flex;align-items:center;gap:4px;">${lineIco("pin", "sm")}${lmDone ? "标点已完成" : "同步标点完成"}</button>` : ""}
        </div>`;
      card.onclick = (ev) => {
        const actBtn = ev.target.closest("button[data-act]");
        if (actBtn) {
          ev.stopPropagation();
          const act = actBtn.dataset.act;
          if (act === "toggle-step") {
            toggleGuideStepDone(activeGuide.id, st.order);
            renderGuideSteps();
            needsRender = true;
          } else if (act === "toggle-lm" && st.landmarkId) {
            const prevDone = collected.has(st.landmarkId);
            if (prevDone) collected.delete(st.landmarkId);
            else collected.add(st.landmarkId);
            playCheckSound(!prevDone);
            pushUndo({ type: "toggle_lm", id: st.landmarkId, prevDone, label: `${prevDone ? "取消完成" : "完成"}攻略点位` });
            saveProgress();
            renderCatalogSidebar();
            renderGuideSteps();
            needsRender = true;
          }
          return;
        }
        // 在手机展开全列表时点某一步，自动收起回单步聚焦卡并飞跃定位，方便看地图
        if (gdMobileExpanded && window.innerWidth <= 768 && window.innerHeight > window.innerWidth) {
          gdMobileExpanded = false;
          guideDrawer.classList.remove("m-expanded");
        }
        selectGuideStep(idx, true);
      };
      gdStepsEl.appendChild(card);
    });
    const activeCard = gdStepsEl.querySelector(".gd-step.active");
    if (activeCard) activeCard.scrollIntoView({ block: "nearest", behavior: "smooth" });
    if (typeof renderMiniPrompter === "function") renderMiniPrompter();
  }

  function selectGuideStep(idx, fly = true) {
    if (!activeGuide || !activeGuide.steps.length) return;
    activeGuideStepIdx = Math.max(0, Math.min(activeGuide.steps.length - 1, idx));
    renderGuideSteps();
    const st = activeGuide.steps[activeGuideStepIdx];
    const wp = getGuideStepWorldPos(st, activeGuideStepIdx, activeGuide.steps);
    if (wp) triggerMapPulse(wp[0], wp[1]);
    if (fly && wp) {
      const z = Math.max(camZoom, 0.35);
      const isPortrait = window.innerWidth <= 768 && window.innerHeight > window.innerWidth;
      const isShortLand = window.innerHeight <= 520 && window.innerWidth > window.innerHeight;
      const dx = isPortrait ? 0 : ((isShortLand ? Math.min(256, window.innerWidth * 0.34) : 368) / 2) / z;
      const dy = isPortrait ? 90 / z : 0;
      targetCam = { x: wp[0] + dx, y: wp[1] + dy, zoom: z };
    }
    needsRender = true;
  }

  async function openGuideDrawer() {
    try {
      await ensureGuidesLoaded();
      if (!guidesCatalog.length) { alert("暂无可用攻略。"); return; }
      closeSidebarIfOpen();
      closeAnimated(detailPopup);
      const prev = _closeTimers.get(guideDrawer);
      if (prev) { clearTimeout(prev); _closeTimers.delete(guideDrawer); }
      guideDrawer.classList.remove("is-closing");
      guideDrawer.classList.add("open", "is-entering");
      syncMobileNavActive();
      setTimeout(() => guideDrawer.classList.remove("is-entering"), 240);
      document.body.classList.add("guide-open");
      if (activeGuide) {
        gdDirView.style.display = "none";
        gdStepView.style.display = "flex";
        guideDrawer.classList.add("step-mode");
        renderGuideSteps();
      } else {
        showGuideDirectoryView();
      }
    } catch (e) {
      alert("加载攻略失败：" + e.message);
    }
  }

  function closeGuideDrawer() {
    activeGuide = null;
    guideScreenNodes = [];
    gdMobileExpanded = false;
    document.body.classList.remove("guide-open");
    needsRender = true;
    guideDrawer.classList.remove("is-entering");
    guideDrawer.classList.add("is-closing");
    syncMobileNavActive();
    const tid = setTimeout(() => {
      guideDrawer.classList.remove("open", "step-mode", "m-expanded", "is-closing");
      _closeTimers.delete(guideDrawer);
      syncMobileNavActive();
    }, 155);
    _closeTimers.set(guideDrawer, tid);
  }

  gdWarnEl.onclick = () => gdWarnEl.classList.toggle("collapsed");
  gdSearchInput.addEventListener("input", renderGuideDirectory);
  gdSearchClear.onclick = () => { gdSearchInput.value = ""; renderGuideDirectory(); gdSearchInput.focus(); };
  document.getElementById("gdBackBtn").onclick = showGuideDirectoryView;
  document.getElementById("gdDirCloseBtn").onclick = closeGuideDrawer;
  document.getElementById("gdCloseBtn").onclick = closeGuideDrawer;
  gdExpandBtn.onclick = () => {
    gdMobileExpanded = !gdMobileExpanded;
    guideDrawer.classList.toggle("m-expanded", gdMobileExpanded);
    updateMobileExpandBtn();
    const activeCard = gdStepsEl.querySelector(".gd-step.active");
    if (activeCard) activeCard.scrollIntoView({ block: "nearest" });
  };
  document.getElementById("gdPrevBtn").onclick = () => selectGuideStep(activeGuideStepIdx - 1, true);
  document.getElementById("gdNextBtn").onclick = () => selectGuideStep(activeGuideStepIdx + 1, true);
  document.getElementById("gdFitBtn").onclick = fitGuideRoute;

  // ============ 自定义攻略 JSON 导入 / 导出 / 删除 ============
  function exportGuideJson(guideId) {
    const q = guideId ? `?id=${encodeURIComponent(guideId)}` : "";
    const a = document.createElement("a");
    a.href = `/api/guides/export${q}`;
    a.download = guideId ? `${guideId}.json` : "custom_guides.json";
    document.body.appendChild(a);
    a.click();
    a.remove();
  }

  async function importCustomGuidesFile(file) {
    if (!file) return;
    try {
      const text = await file.text();
      const parsed = JSON.parse(text);
      const r = await fetch("/api/guides/import", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(parsed),
      });
      const d = await r.json();
      if (!r.ok || !d.ok) throw new Error(d.error || "导入失败");
      guidesCatalog = d.guides || [];
      rebuildLandmarkGuideIndex();
      gdActiveCat = "custom";
      renderGuideCatPills();
      renderGuideDirectory();
      showHotkeyToast(`已导入 ${d.importedCount || 1} 篇自定义攻略`);
    } catch (err) {
      alert(`导入自定义攻略失败：${err.message || err}`);
    }
  }

  async function deleteCustomGuideById(g) {
    if (!g || !g.isCustom) return;
    if (!confirm(`确定删除自定义攻略「${cleanGuideTitle(g.title)}」吗？`)) return;
    try {
      const r = await fetch("/api/guides/delete", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id: g.id }),
      });
      const d = await r.json();
      if (!r.ok || !d.ok) throw new Error(d.error || "删除失败");
      guidesCatalog = d.guides || [];
      rebuildLandmarkGuideIndex();
      if (activeGuide && activeGuide.id === g.id) {
        activeGuide = null;
        activeGuideStepIdx = -1;
        needsRender = true;
      }
      renderGuideDirectory();
      showHotkeyToast("已删除自定义攻略");
    } catch (err) {
      alert(`删除失败：${err.message || err}`);
    }
  }

  const gdImportBtn = document.getElementById("gdImportBtn");
  const gdImportFile = document.getElementById("gdImportFile");
  const gdExportAllBtn = document.getElementById("gdExportAllBtn");
  const gdExportCurBtn = document.getElementById("gdExportCurBtn");
  if (gdImportBtn && gdImportFile) {
    gdImportBtn.onclick = () => { gdImportFile.value = ""; gdImportFile.click(); };
    gdImportFile.onchange = () => {
      const f = gdImportFile.files && gdImportFile.files[0];
      if (f) importCustomGuidesFile(f);
    };
  }
  if (gdExportAllBtn) {
    gdExportAllBtn.onclick = () => {
      const hasCustom = guidesCatalog.some(g => g.isCustom);
      if (!hasCustom) {
        showHotkeyToast("暂无自定义攻略，可先打开任意攻略点「导出」获取模板");
        return;
      }
      exportGuideJson("");
    };
  }
  if (gdExportCurBtn) {
    gdExportCurBtn.onclick = () => {
      if (activeGuide && activeGuide.id) exportGuideJson(activeGuide.id);
    };
  }

  const guideBtn = document.getElementById("guideBtn");
  if (guideBtn) guideBtn.onclick = () => guideDrawer.classList.contains("open") ? closeGuideDrawer() : openGuideDrawer();

  // ============ 点位在线实景截图预览（纯在线按需加载、0 落盘 + 全屏灯箱） ============
  let landmarkMediaToken = 0;
  let lbImages = [];
  let lbIdx = 0;
  const imgLightbox = document.getElementById("imgLightbox");
  const lbImg = document.getElementById("lbImg");
  const lbCounter = document.getElementById("lbCounter");

  function openImageLightbox(images, startIdx = 0) {
    if (!images || !images.length) return;
    lbImages = images;
    lbIdx = Math.max(0, Math.min(images.length - 1, startIdx));
    renderLightboxImg();
    openAnimated(imgLightbox, "flex");
  }
  function renderLightboxImg() {
    if (!lbImages.length) return;
    const item = lbImages[lbIdx];
    lbImg.src = item.url;
    lbCounter.textContent = `${lbIdx + 1} / ${lbImages.length}${item.title ? " · " + item.title : ""}`;
    document.getElementById("lbPrevBtn").style.display = lbImages.length > 1 ? "inline-flex" : "none";
    document.getElementById("lbNextBtn").style.display = lbImages.length > 1 ? "inline-flex" : "none";
  }
  document.getElementById("lbPrevBtn").onclick = (e) => { e.stopPropagation(); if (!lbImages.length) return; lbIdx = (lbIdx - 1 + lbImages.length) % lbImages.length; renderLightboxImg(); };
  document.getElementById("lbNextBtn").onclick = (e) => { e.stopPropagation(); if (!lbImages.length) return; lbIdx = (lbIdx + 1) % lbImages.length; renderLightboxImg(); };
  document.getElementById("lbCloseBtn").onclick = () => closeAnimated(imgLightbox);
  imgLightbox.onclick = (e) => { if (e.target === imgLightbox) closeAnimated(imgLightbox); };

  async function loadLandmarkMediaOnline(landmarkId, catalogId = 0) {
    const wrap = document.getElementById("dpMediaWrap");
    if (!wrap) return;
    const tok = ++landmarkMediaToken;
    if (NO_MEDIA_CAT_IDS.has(Number(catalogId))) {
      wrap.style.display = "none";
      wrap.innerHTML = "";
      return;
    }
    wrap.style.display = "flex";
    wrap.innerHTML = `<div class="dp-media-lbl"><span>实景截图</span></div><div class="dp-media-skel">正在加载实景图...</div>`;
    try {
      const r = await fetch(`/api/landmark-media/${landmarkId}`, { cache: "no-store" });
      if (tok !== landmarkMediaToken) return;
      const d = await r.json();
      const imgs = (d && Array.isArray(d.images)) ? d.images : [];
      if (!imgs.length) {
        wrap.style.display = "none";
        wrap.innerHTML = "";
        return;
      }
      wrap.style.display = "flex";
      wrap.innerHTML = `
        <div class="dp-media-lbl">
          <span>实景截图 (${imgs.length} 张 · 点击放大)</span>
        </div>
        <div class="dp-media-strip">
          ${imgs.map((im, i) => `<img class="dp-thumb" src="${im.url}" alt="${im.title || "实景截图"}" loading="lazy" decoding="async" data-lbi="${i}" onerror="this.style.display='none';" />`).join("")}
        </div>`;
      wrap.querySelectorAll(".dp-thumb").forEach(el => {
        el.onclick = () => openImageLightbox(imgs, Number(el.dataset.lbi || 0));
      });
    } catch {
      if (tok !== landmarkMediaToken) return;
      wrap.style.display = "none";
      wrap.innerHTML = "";
    }
  }

