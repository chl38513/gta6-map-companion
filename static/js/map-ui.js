  // ============ 左侧分类目录渲染（含保底总计数与整体/小组完成度） ============
  function renderCatalogSidebar() {
    const catTotal = new Map();
    const catDone = new Map();
    for (const lm of allLandmarks) {
      catTotal.set(lm.cid, (catTotal.get(lm.cid) || 0) + 1);
      if (collected.has(lm.id)) {
        catDone.set(lm.cid, (catDone.get(lm.cid) || 0) + 1);
      }
    }

    // 单个子分类有效完成数 = max(存档保底计数, 手动勾选数)
    const effectiveFor = (cid, fallbackTotal) => {
      const ct = catTotal.get(cid) || fallbackTotal || 0;
      const manual = catDone.get(cid) || 0;
      const floor = Number(categoryFloors[String(cid)] || 0);
      const eff = Math.min(ct || Math.max(manual, floor), Math.max(manual, floor));
      return { ct, manual, floor, eff, usingFloor: floor > manual };
    };

    let overallTotal = 0;
    let overallDone = 0;
    catalogScroll.innerHTML = "";
    const frag = document.createDocumentFragment();
    for (const grp of mapData.groups) {
      const wrap = document.createElement("div");
      wrap.className = "cat-group";
      const allInGrpSelected = grp.catalogs.every(c => selectedCats.has(c.id));

      let grpTotal = 0, grpDone = 0;
      for (const c of grp.catalogs) {
        const st = effectiveFor(c.id, c.count);
        grpTotal += st.ct;
        grpDone += st.eff;
      }
      overallTotal += grpTotal;
      overallDone += grpDone;
      const grpPct = grpTotal > 0 ? (grpDone / grpTotal) * 100 : 0;
      const grpAllDone = grpTotal > 0 && grpDone >= grpTotal;

      const title = document.createElement("div");
      title.className = "cat-group-title";
      title.innerHTML = `
        <span class="cat-group-left">
          <span>${grp.groupName}</span>
          <span class="cat-group-prog${grpAllDone ? " all-done" : ""}">${grpDone}/${grpTotal} (${grpPct.toFixed(1)}%)</span>
        </span>
        <span class="cat-group-toggle">${allInGrpSelected ? "取消本组" : "全选本组"}</span>
      `;
      title.querySelector(".cat-group-toggle").onclick = () => {
        searchHighlightIds = null;
        if (allInGrpSelected) grp.catalogs.forEach(c => selectedCats.delete(c.id));
        else grp.catalogs.forEach(c => selectedCats.add(c.id));
        saveSelectedCats();
        renderCatalogSidebar();
        needsRender = true;
      };
      wrap.appendChild(title);

      const bar = document.createElement("div");
      bar.className = "prog-track thin";
      bar.innerHTML = `<div class="prog-fill" style="width:${grpPct.toFixed(2)}%"></div>`;
      wrap.appendChild(bar);

      const grid = document.createElement("div");
      grid.className = "cat-grid";
      for (const c of grp.catalogs) {
        const { ct, manual, floor, eff, usingFloor } = effectiveFor(c.id, c.count);
        const cAllDone = ct > 0 && eff >= ct;
        const el = document.createElement("div");
        el.className = "cat-item" + (selectedCats.has(c.id) ? " active" : "");
        const cntTitle = usingFloor
          ? `存档保底计数 ${floor}，当前手动勾选 ${manual}（手动超过 ${floor} 后自动递增）`
          : `已完成 ${eff} / ${ct}`;
        const cntCls = cAllDone ? " all-done" : (usingFloor ? " floor-hint" : "");
        el.innerHTML = `<img src="${c.icon}" alt="" /><span class="cat-item-name" title="${c.name}">${c.name}</span><span class="cat-item-cnt${cntCls}" title="${cntTitle}">${eff}/${ct}${usingFloor ? "*" : ""}</span>`;
        el.onclick = () => {
          searchHighlightIds = null;
          if (selectedCats.has(c.id)) selectedCats.delete(c.id);
          else selectedCats.add(c.id);
          saveSelectedCats();
          renderCatalogSidebar();
          needsRender = true;
        };
        grid.appendChild(el);
      }
      wrap.appendChild(grid);
      frag.appendChild(wrap);
    }
    catalogScroll.appendChild(frag);

    const overallPct = overallTotal > 0 ? (overallDone / overallTotal) * 100 : 0;
    document.getElementById("totalStat").textContent = `总进度 ${overallDone} / ${overallTotal}`;
    document.getElementById("overallPct").textContent = `${overallPct.toFixed(1)}%`;
    document.getElementById("overallBarFill").style.width = `${overallPct.toFixed(2)}%`;

    // 刷新顶部奖杯 / Xbox 成就摘要条（自动区分平台）
    const ts = saveReport && saveReport.trophies && saveReport.trophies.summary;
    const stripEl = document.getElementById("trophyStripContent");
    const tabBtn = document.getElementById("smTrophyTabBtn");
    if (ts && stripEl) {
      const isXbox = (saveReport.platform || "xbox") === "xbox";
      if (tabBtn) tabBtn.textContent = isXbox ? `Xbox 成就 (${ts.total})` : `PS5 奖杯 (${ts.total})`;
      if (isXbox) {
        stripEl.innerHTML = `
          <span style="display:flex;align-items:center;gap:6px;color:#6be05a;font-weight:600;">
            ${svgIcon("xbox", 15)} Xbox 成就
          </span>
          <span style="color:#cfd5e3;"><b style="color:#6be05a;">${ts.doneTotal}/${ts.total}</b> · ${ts.doneGamerscore || 0}/${ts.totalGamerscore || 1000}G</span>
        `;
      } else {
        stripEl.innerHTML = `
          <span class="tr-p">${svgIcon("trophy", 13)} 白金 <b>${ts.doneByGrade.platinum}/${ts.totalByGrade.platinum}</b></span>
          <span class="tr-g">金 <b>${ts.doneByGrade.gold}/${ts.totalByGrade.gold}</b></span>
          <span class="tr-s">银 <b>${ts.doneByGrade.silver}/${ts.totalByGrade.silver}</b></span>
          <span class="tr-b">铜 <b>${ts.doneByGrade.bronze}/${ts.totalByGrade.bronze}</b></span>
        `;
      }
    } else if (stripEl) {
      stripEl.innerHTML = `<span style="color:var(--muted);display:inline-flex;align-items:center;gap:6px;"><svg class="ui-ico sm" viewBox="0 0 24 24"><rect x="2" y="6" width="20" height="12" rx="4"/><path d="M7 12h4M9 10v4M15.5 11h.01M17.5 13h.01"/></svg>尚未导入主机存档 · 点击导入</span>`;
    }
  }

  // ============ 底部搜索逻辑 ============
  let lastSearchMatches = [];
  function runSearch() {
    const kw = searchInput.value.trim().toLowerCase();
    searchClear.style.display = kw ? "block" : "none";
    if (!kw) {
      searchPopup.style.display = "none";
      searchHighlightIds = null;
      needsRender = true;
      return;
    }
    const tokens = kw.split(/\s+/).filter(Boolean);
    const scored = [];
    for (const lm of allLandmarks) {
      let s = 0;
      if (lm._nl === kw) s = 100;
      else if (lm._nl.startsWith(kw)) s = 80;
      else if (lm._nl.includes(kw)) s = 60;
      else if (tokens.every(t => lm._nl.includes(t))) s = 50;
      else if (lm._cl.includes(kw)) s = 30;
      else if (lm._dl.includes(kw)) s = 20;
      if (s > 0) scored.push([s, lm]);
    }
    scored.sort((a, b) => b[0] - a[0] || a[1].name.length - b[1].name.length);
    lastSearchMatches = scored.map(x => x[1]);

    spCount.textContent = `找到 ${lastSearchMatches.length} 个匹配点位`;
    spList.innerHTML = "";
    const frag = document.createDocumentFragment();
    for (const lm of lastSearchMatches.slice(0, 80)) {
      const row = document.createElement("div");
      row.className = "sp-item";
      row.innerHTML = `
        <img src="/api/icon/${lm.cid}.png" alt="" />
        <div class="sp-info">
          <div class="sp-name">${lm.name}</div>
          <div class="sp-sub">${lm.nearText}</div>
        </div>
        <span class="sp-cat">${lm.cat}</span>
      `;
      row.onclick = () => {
        selectedCats.add(lm.cid);
        saveSelectedCats();
        renderCatalogSidebar();
        openDetail(lm, true);
        searchPopup.style.display = "none";
      };
      frag.appendChild(row);
    }
    spList.appendChild(frag);
    openAnimated(searchPopup, "flex");
  }

  function openDetail(lm, fly = false) {
    selectedId = lm.id;
    if (fly) targetCam = { x: lm.wx, y: lm.wy, zoom: Math.max(camZoom, 0.45) };
    triggerMapPulse(lm.wx, lm.wy);

    document.getElementById("dpTitle").textContent = lm.name;
    document.getElementById("dpIcon").src = `/api/icon/${lm.cid}.png`;
    document.getElementById("dpMeta").textContent = `${lm.grp ? lm.grp + " → " : ""}${lm.cat}`;
    const dpCondsEl = document.getElementById("dpConds");
    if (dpCondsEl) {
      const ctags = lm._conds || [];
      if (ctags.length) {
        dpCondsEl.style.display = "flex";
        dpCondsEl.innerHTML = ctags.map(k => `<span class="dp-cond-pill ${k}">${COND_LABEL_MAP[k] || k}</span>`).join("");
      } else {
        dpCondsEl.style.display = "none";
        dpCondsEl.innerHTML = "";
      }
    }
    document.getElementById("dpLoc").textContent = `位置参考：${lm.nearText}`;
    document.getElementById("dpDesc").textContent = cleanHtml(lm.desc) || "（页面暂无补充说明）";
    loadLandmarkMediaOnline(lm.id, lm.cid);
    const dpGuidesEl = document.getElementById("dpGuideLinks");
    if (dpGuidesEl) {
      const refs = landmarkGuideIndex.get(lm.id) || [];
      if (refs.length) {
        dpGuidesEl.style.display = "flex";
        dpGuidesEl.innerHTML = `<div class="dp-guides-lbl">${lineIco("route", "sm")}<span>所属互动攻略（点击直达对应步骤）</span></div>` +
          refs.map((r, i) => `
            <button class="dp-guide-chip" data-gr="${i}">
              <span style="min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${cleanGuideTitle(r.guide.title)}</span>
              <span class="dp-guide-chip-sub">第 ${r.step.order} 步 →</span>
            </button>`).join("");
        dpGuidesEl.querySelectorAll(".dp-guide-chip").forEach(btn => {
          btn.onclick = async () => {
            const ref = refs[Number(btn.dataset.gr)];
            if (!ref) return;
            closeAnimated(detailPopup);
            await openGuideDrawer();
            openSpecificGuide(ref.guide, false);
            selectGuideStep(ref.stepIdx, true);
          };
        });
      } else {
        dpGuidesEl.style.display = "none";
        dpGuidesEl.innerHTML = "";
      }
    }
    document.getElementById("dpCoord").textContent = `ID: ${lm.id} | x=${lm.x.toFixed(4)}, y=${lm.y.toFixed(4)}`;
    document.getElementById("dpLocateBtn").onclick = () => {
      targetCam = { x: lm.wx, y: lm.wy, zoom: Math.max(camZoom, 0.55) };
      triggerMapPulse(lm.wx, lm.wy);
    };

    const doneBtn = document.getElementById("dpDoneBtn");
    const updateDoneBtn = () => {
      const isDone = collected.has(lm.id);
      doneBtn.textContent = isDone ? "✓ 已完成该点位" : "✓ 完成该点位";
      doneBtn.className = "dp-done-btn" + (isDone ? " done" : "");
    };
    updateDoneBtn();
    doneBtn.onclick = () => {
      const prevDone = collected.has(lm.id);
      if (prevDone) collected.delete(lm.id);
      else { collected.add(lm.id); lastDonePos = [lm.wx, lm.wy]; }
      playCheckSound(!prevDone);
      pushUndo({ type: "toggle_lm", id: lm.id, prevDone, label: `${prevDone ? "取消完成" : "完成"}「${lm.name}」` });
      saveProgress();
      updateDoneBtn();
      renderCatalogSidebar();
      if (typeof renderSweepBar === "function") renderSweepBar();
      if (typeof renderMiniPrompter === "function") renderMiniPrompter();
      needsRender = true;
    };

    openAnimated(detailPopup, "flex");
    if (typeof renderMiniPrompter === "function") renderMiniPrompter();
    needsRender = true;
  }

  function fitLandmarks(list) {
    if (!list.length) return;
    if (list.length === 1) { targetCam = { x: list[0].wx, y: list[0].wy, zoom: 0.48 }; return; }
    let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
    for (const lm of list) {
      if (lm.wx < minX) minX = lm.wx; if (lm.wx > maxX) maxX = lm.wx;
      if (lm.wy < minY) minY = lm.wy; if (lm.wy > maxY) maxY = lm.wy;
    }
    const w = uiCanvas.clientWidth, h = uiCanvas.clientHeight;
    const zoom = Math.min((w * 0.65) / Math.max(400, maxX - minX), (h * 0.65) / Math.max(400, maxY - minY), 0.55);
    targetCam = { x: (minX + maxX) / 2, y: (minY + maxY) / 2, zoom: Math.max(0.04, zoom) };
  }

  function resetFullView() {
    const [bx0, by0, bx1, by1] = bounds;
    const w = uiCanvas.clientWidth, h = uiCanvas.clientHeight;
    const zoom = Math.min((w * 0.88) / (bx1 - bx0), (h * 0.88) / (by1 - by0));
    targetCam = { x: (bx0 + bx1) / 2, y: (by0 + by1) / 2, zoom };
  }

  // ============ 鼠标与滚轮交互 ============
  let isDragging = false, dragMoved = false, lastX = 0, lastY = 0;

  function pickMarker(mx, my, hitRadius = 16) {
    const vis = getVisibleLandmarks();
    let best = null, bestD = hitRadius;
    for (const lm of vis) {
      const [sx, sy] = worldToScreen(lm.wx, lm.wy);
      const d = Math.hypot(sx - mx, sy - my);
      if (d < bestD) { bestD = d; best = lm; }
    }
    return best;
  }

  let lastTouchEventAt = 0;
  window.addEventListener("touchstart", () => {
    lastTouchEventAt = Date.now();
    if (hoveredId !== null || tooltip.style.display !== "none") {
      hoveredId = null;
      tooltip.style.display = "none";
      needsRender = true;
    }
  }, { passive: true, capture: true });

  uiCanvas.addEventListener("mousedown", e => {
    if (Date.now() - lastTouchEventAt < 800) return;
    isDragging = true; dragMoved = false; lastX = e.clientX; lastY = e.clientY;
    targetCam = null;
    uiCanvas.classList.add("dragging");
  });

  window.addEventListener("mousemove", e => {
    if (isDragging) {
      const dx = e.clientX - lastX, dy = e.clientY - lastY;
      if (Math.abs(dx) > 2 || Math.abs(dy) > 2) dragMoved = true;
      camX -= dx / camZoom; camY -= dy / camZoom;
      lastX = e.clientX; lastY = e.clientY;
      needsRender = true;
      tooltip.style.display = "none";
      return;
    }
    // 忽略触摸屏合成的 mousemove，以及光标在按钮/侧边栏/弹窗上方的事件（避免穿透触发底层标点悬浮名）
    if (Date.now() - lastTouchEventAt < 800 || e.target !== uiCanvas) {
      if (hoveredId !== null || tooltip.style.display !== "none") {
        hoveredId = null;
        uiCanvas.style.cursor = "grab";
        tooltip.style.display = "none";
        needsRender = true;
      }
      return;
    }
    const rect = uiCanvas.getBoundingClientRect();
    const mx = e.clientX - rect.left, my = e.clientY - rect.top;
    const hitPin = pickCustomPin(mx, my);
    if (hitPin) {
      hoveredId = null;
      uiCanvas.style.cursor = "pointer";
      tooltip.textContent = `[便签] ${hitPin.title}${hitPin.note ? " · " + hitPin.note.slice(0, 26) : ""}`;
      tooltip.style.left = (mx + 14) + "px";
      tooltip.style.top = (my - 14) + "px";
      tooltip.style.display = "block";
      needsRender = true;
      return;
    }
    const hit = pickMarker(mx, my);
    if (hit) {
      hoveredId = hit.id;
      uiCanvas.style.cursor = "pointer";
      tooltip.textContent = `${hit.name} [${hit.cat}]`;
      tooltip.style.left = (mx + 14) + "px";
      tooltip.style.top = (my - 14) + "px";
      tooltip.style.display = "block";
      needsRender = true;
    } else if (hoveredId !== null) {
      hoveredId = null;
      uiCanvas.style.cursor = "grab";
      tooltip.style.display = "none";
      needsRender = true;
    }
  });

  window.addEventListener("mouseup", e => {
    if (!isDragging) return;
    isDragging = false;
    uiCanvas.classList.remove("dragging");
    if (!dragMoved) {
      const rect = uiCanvas.getBoundingClientRect();
      const sx = e.clientX - rect.left, sy = e.clientY - rect.top;
      const gIdx = pickGuideStep(sx, sy, 20);
      const swIdx = gIdx < 0 ? pickSweepStep(sx, sy, 20) : -1;
      const pinHit = (gIdx < 0 && swIdx < 0) ? pickCustomPin(sx, sy, 18) : null;
      if (gIdx >= 0) {
        selectGuideStep(gIdx, false);
      } else if (swIdx >= 0) {
        selectSweepStep(swIdx, true);
      } else if (pinHit) {
        openPinEditor(pinHit);
      } else {
        const hit = pickMarker(sx, sy);
        if (hit) openDetail(hit, false);
      }
    }
  });

  // 桌面端右键地图空白处快速插旗
  uiCanvas.addEventListener("contextmenu", e => {
    e.preventDefault();
    const rect = uiCanvas.getBoundingClientRect();
    const sx = e.clientX - rect.left, sy = e.clientY - rect.top;
    const hitPin = pickCustomPin(sx, sy, 18);
    if (hitPin) { openPinEditor(hitPin); return; }
    const [wx, wy] = screenToWorld(sx, sy);
    const [lng, lat] = worldToLngLat(wx, wy);
    openPinEditor(null, lng, lat);
  });

  uiCanvas.addEventListener("wheel", e => {
    e.preventDefault();
    targetCam = null;
    const rect = uiCanvas.getBoundingClientRect();
    const mx = e.clientX - rect.left, my = e.clientY - rect.top;
    const [wx0, wy0] = screenToWorld(mx, my);
    camZoom = Math.max(0.025, Math.min(8.0, camZoom * (e.deltaY < 0 ? 1.24 : 1 / 1.24)));
    const [wx1, wy1] = screenToWorld(mx, my);
    camX += wx0 - wx1; camY += wy0 - wy1;
    needsRender = true;
  }, { passive: false });

  // ============ 移动端单指拖拽 + 双指捏合缩放 + 双击放大 ============
  let touchMode = null; // "pan" | "pinch"
  let touchMoved = false;
  let tLastX = 0, tLastY = 0;
  let pinchDist0 = 0, pinchZoom0 = 0, pinchMidW = [0, 0];
  let lastTapTime = 0, lastTapX = 0, lastTapY = 0;
  let longPressTimer = null;
  let longPressFired = false;

  function clearLongPress() {
    if (longPressTimer) { clearTimeout(longPressTimer); longPressTimer = null; }
  }

  function zoomInAtScreenPoint(sx, sy) {
    const [wx, wy] = screenToWorld(sx, sy);
    const nextZoom = Math.min(8.0, camZoom * 1.85);
    targetCam = { x: wx, y: wy, zoom: nextZoom };
    needsRender = true;
  }

  uiCanvas.addEventListener("dblclick", e => {
    const rect = uiCanvas.getBoundingClientRect();
    zoomInAtScreenPoint(e.clientX - rect.left, e.clientY - rect.top);
  });

  uiCanvas.addEventListener("touchstart", e => {
    clearLongPress();
    longPressFired = false;
    if (e.touches.length === 1) {
      e.preventDefault();
      touchMode = "pan";
      touchMoved = false;
      tLastX = e.touches[0].clientX;
      tLastY = e.touches[0].clientY;
      targetCam = null;
      const startX = tLastX, startY = tLastY;
      longPressTimer = setTimeout(() => {
        if (!touchMoved && touchMode === "pan") {
          longPressFired = true;
          const rect = uiCanvas.getBoundingClientRect();
          const [wx, wy] = screenToWorld(startX - rect.left, startY - rect.top);
          const [lng, lat] = worldToLngLat(wx, wy);
          openPinEditor(null, lng, lat);
        }
      }, 560);
    } else if (e.touches.length === 2) {
      e.preventDefault();
      touchMode = "pinch";
      touchMoved = true;
      targetCam = null;
      const a = e.touches[0], b = e.touches[1];
      pinchDist0 = Math.max(10, Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY));
      pinchZoom0 = camZoom;
      const rect = uiCanvas.getBoundingClientRect();
      const midX = (a.clientX + b.clientX) / 2 - rect.left;
      const midY = (a.clientY + b.clientY) / 2 - rect.top;
      pinchMidW = screenToWorld(midX, midY);
    }
  }, { passive: false });

  uiCanvas.addEventListener("touchmove", e => {
    if (touchMode === "pan" && e.touches.length === 1) {
      e.preventDefault();
      const t = e.touches[0];
      const dx = t.clientX - tLastX, dy = t.clientY - tLastY;
      if (Math.abs(dx) > 4 || Math.abs(dy) > 4) { touchMoved = true; clearLongPress(); }
      camX -= dx / camZoom;
      camY -= dy / camZoom;
      tLastX = t.clientX;
      tLastY = t.clientY;
      needsRender = true;
    } else if (touchMode === "pinch" && e.touches.length === 2) {
      clearLongPress();
      e.preventDefault();
      const a = e.touches[0], b = e.touches[1];
      const dist = Math.max(10, Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY));
      camZoom = Math.max(0.025, Math.min(8.0, pinchZoom0 * (dist / pinchDist0)));
      const rect = uiCanvas.getBoundingClientRect();
      const midX = (a.clientX + b.clientX) / 2 - rect.left;
      const midY = (a.clientY + b.clientY) / 2 - rect.top;
      const [wx1, wy1] = screenToWorld(midX, midY);
      camX += pinchMidW[0] - wx1;
      camY += pinchMidW[1] - wy1;
      needsRender = true;
    }
  }, { passive: false });

  uiCanvas.addEventListener("touchend", e => {
    clearLongPress();
    if (longPressFired) { longPressFired = false; touchMode = null; return; }
    if (touchMode === "pan" && !touchMoved && e.changedTouches.length === 1) {
      const t = e.changedTouches[0];
      const rect = uiCanvas.getBoundingClientRect();
      const sx = t.clientX - rect.left, sy = t.clientY - rect.top;
      const now = Date.now();
      if (now - lastTapTime <= 320 && Math.hypot(sx - lastTapX, sy - lastTapY) <= 30) {
        lastTapTime = 0;
        zoomInAtScreenPoint(sx, sy);
      } else {
        lastTapTime = now; lastTapX = sx; lastTapY = sy;
        const gIdx = pickGuideStep(sx, sy, 26);
        const pinHit = gIdx < 0 ? pickCustomPin(sx, sy, 24) : null;
        if (gIdx >= 0) {
          selectGuideStep(gIdx, false);
        } else if (pinHit) {
          openPinEditor(pinHit);
        } else {
          const hit = pickMarker(sx, sy, 24);
          if (hit) openDetail(hit, false);
        }
      }
    }
    if (e.touches.length === 0) {
      touchMode = null;
    } else if (e.touches.length === 1) {
      touchMode = "pan";
      touchMoved = true;
      tLastX = e.touches[0].clientX;
      tLastY = e.touches[0].clientY;
    }
  }, { passive: false });

  // ============ 按钮事件 ============
  function closeSidebarIfOpen() {
    if (!sidebar.classList.contains("collapsed")) {
      sidebar.classList.add("collapsed");
      document.body.classList.remove("sidebar-open");
      collapseBtn.textContent = "展开 »";
    }
  }
  collapseBtn.onclick = () => {
    const isCollapsed = sidebar.classList.toggle("collapsed");
    document.body.classList.toggle("sidebar-open", !isCollapsed);
    collapseBtn.textContent = isCollapsed ? "展开 »" : "« 收起";
  };
  document.getElementById("sidebarBackdrop").onclick = closeSidebarIfOpen;
  document.getElementById("mobileSidebarClose").onclick = closeSidebarIfOpen;
  document.getElementById("landCatBtn").onclick = () => {
    sidebar.classList.remove("collapsed");
    document.body.classList.add("sidebar-open");
    collapseBtn.textContent = "« 收起";
  };
  document.getElementById("toggleNamesBtn").onclick = (e) => {
    showMarkerNames = !showMarkerNames;
    e.currentTarget.textContent = `标点名：${showMarkerNames ? "开" : "关"}`;
    needsRender = true;
  };
  renderSfxToggle();
  const sfxToggleBtnEl = document.getElementById("sfxToggleBtn");
  if (sfxToggleBtnEl) {
    sfxToggleBtnEl.onclick = () => {
      sfxEnabled = !sfxEnabled;
      safeSetStorage("gta6_sfx_v1", sfxEnabled ? "1" : "0");
      renderSfxToggle();
      if (sfxEnabled) playCheckSound();
      showHotkeyToast(sfxEnabled ? "按键音效已开启" : "按键音效已静音");
    };
  }
  const undoActionBtnEl = document.getElementById("undoActionBtn");
  if (undoActionBtnEl) undoActionBtnEl.onclick = () => undoLastAction();
  document.getElementById("clearDoneBtn").onclick = () => {
    if (!collected.size) { showHotkeyToast("当前没有可清除的已完成点位"); return; }
    if (!confirm(`确定清空全部 ${collected.size} 个已标记完成的点位进度吗？（可用 Ctrl+Z 撤销）`)) return;
    pushUndo({ type: "bulk_collected", prevIds: [...collected], label: `清空全部 ${collected.size} 个已完成点位` });
    collected.clear();
    saveProgress();
    renderCatalogSidebar();
    needsRender = true;
    showHotkeyToast("已清空完成进度 · 按 Ctrl+Z 可撤销");
  };
  document.querySelectorAll("#statusSeg .seg-btn").forEach(btn => {
    btn.onclick = () => {
      document.querySelectorAll("#statusSeg .seg-btn").forEach(b => b.classList.remove("active"));
      btn.classList.add("active");
      statusFilter = btn.dataset.mode;
      needsRender = true;
    };
  });
  document.querySelectorAll("#condFilterBar .cond-chip").forEach(btn => {
    btn.onclick = () => {
      const ck = btn.dataset.cond;
      condFilter = (condFilter === ck) ? "all" : ck;
      document.querySelectorAll("#condFilterBar .cond-chip").forEach(b => b.classList.toggle("active", b.dataset.cond === condFilter));
      needsRender = true;
      if (condFilter !== "all") {
        const cnt = getVisibleLandmarks().length;
        showHotkeyToast(`已筛选「${COND_LABEL_MAP[condFilter]}」· 当前分类匹配 ${cnt} 个点位`);
      } else {
        showHotkeyToast("已清除条件快筛");
      }
    };
  });
  document.getElementById("selectAllBtn").onclick = () => {
    pushUndo({ type: "cats_change", prevCats: [...selectedCats], label: "全选标点分类" });
    searchHighlightIds = null;
    for (const g of mapData.groups) for (const c of g.catalogs) selectedCats.add(c.id);
    saveSelectedCats();
    renderCatalogSidebar();
    needsRender = true;
  };
  document.getElementById("clearAllBtn").onclick = () => {
    pushUndo({ type: "cats_change", prevCats: [...selectedCats], label: "取消全选标点分类" });
    searchHighlightIds = null;
    selectedCats.clear();
    saveSelectedCats();
    renderCatalogSidebar();
    needsRender = true;
  };

  searchInput.addEventListener("input", runSearch);
  searchInput.addEventListener("focus", () => { if (searchInput.value.trim()) openAnimated(searchPopup, "flex"); });
  searchClear.onclick = () => { searchInput.value = ""; runSearch(); searchInput.focus(); };
  document.getElementById("spCloseBtn").onclick = () => { closeAnimated(searchPopup); };
  document.getElementById("spShowAllBtn").onclick = () => {
    if (!lastSearchMatches.length) return;
    searchHighlightIds = new Set(lastSearchMatches.map(l => l.id));
    closeAnimated(searchPopup);
    fitLandmarks(lastSearchMatches);
    needsRender = true;
  };
  document.getElementById("dpClose").onclick = () => { closeAnimated(detailPopup); selectedId = null; needsRender = true; };
  document.getElementById("zoomInBtn").onclick = () => { playCheckSound(); targetCam = { x: camX, y: camY, zoom: Math.min(8, camZoom * 1.6) }; };
  document.getElementById("zoomOutBtn").onclick = () => { playCheckSound(); targetCam = { x: camX, y: camY, zoom: Math.max(0.025, camZoom / 1.6) }; };
  document.getElementById("resetBtn").onclick = () => { playCheckSound(); resetFullView(); };
  document.getElementById("toggleAreasBtn").onclick = (e) => {
    showAreas = !showAreas;
    const b = e.currentTarget;
    const lbl = b.querySelector(".btn-lbl") || b;
    lbl.textContent = "地名";
    b.title = `区域地名：${showAreas ? "开" : "关"} (L)`;
    b.style.color = showAreas ? "var(--gold)" : "";
    b.style.borderColor = showAreas ? "var(--active-border)" : "";
    needsRender = true;
  };

  // ============ 3 套配色主题一键切换（极夜 / 霓虹 / 浅色） ============
  const UI_THEME_KEY = "gta6_theme_v1";
  function applyUiTheme(theme) {
    const t = (theme === "vice" || theme === "light") ? theme : "obsidian";
    document.documentElement.dataset.theme = t;
    safeSetStorage(UI_THEME_KEY, t);
    const metaTc = document.querySelector('meta[name="theme-color"]');
    if (metaTc) metaTc.setAttribute("content", t === "light" ? "#e7edf5" : (t === "vice" ? "#120d1d" : "#111318"));
    document.querySelectorAll("#themeSwitcher .theme-chip").forEach(ch => {
      ch.classList.toggle("active", ch.dataset.theme === t);
    });
    needsRender = true;
  }
  document.querySelectorAll("#themeSwitcher .theme-chip").forEach(ch => {
    ch.onclick = () => applyUiTheme(ch.dataset.theme);
  });
  try { applyUiTheme(safeGetStorage(UI_THEME_KEY, "obsidian") || "obsidian"); } catch {}
  const saveModal = document.getElementById("saveModal");
  document.getElementById("smClose").onclick = () => { closeAnimated(saveModal); };
  saveModal.onclick = (e) => { if (e.target === saveModal) closeAnimated(saveModal); };

  function fmtMoney(n) { return "$" + Number(n || 0).toLocaleString("en-US"); }

  function lineIco(name, cls = "sm") {
    const p = {
      cloudDown: `<path d="M4 15.5A4.5 4.5 0 0 1 6.5 7 6 6 0 0 1 18 8.5a4 4 0 0 1 .5 7.97"/><path d="M12 12v8m0 0l-3-3m3 3l3-3"/>`,
      phone: `<rect x="6" y="2" width="12" height="20" rx="2.5"/><path d="M11 18h2"/>`,
      download: `<path d="M12 3v12m0 0l-4-4m4 4l4-4"/><path d="M4 17v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2"/>`,
      list: `<path d="M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01"/>`,
      key: `<circle cx="7.5" cy="15.5" r="4.5"/><path d="M10.8 12.2L20 3m-4 4l2.5 2.5M18 5l2 2"/>`,
      gamepad: `<rect x="2" y="6" width="20" height="12" rx="4"/><path d="M7 12h4M9 10v4M15.5 11h.01M17.5 13h.01"/>`,
      search: `<circle cx="11" cy="11" r="7"/><path d="M20 20l-3.8-3.8"/>`,
      pkg: `<path d="M12 2l8 4.5v11L12 22l-8-4.5v-11L12 2z"/><path d="M12 22V12m0 0l8-4.5M12 12L4 7.5"/>`,
      folder: `<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7z"/>`,
      trash: `<path d="M3 6h18M8 6V4h8v2M6 6l1 14h10l1-14M10 11v6M14 11v6"/>`,
      monitor: `<rect x="2" y="4" width="20" height="13" rx="2"/><path d="M8 21h8M12 17v4"/>`,
      sync: `<path d="M21 12a9 9 0 0 0-15.4-6.36L3 8"/><path d="M3 3v5h5"/><path d="M3 12a9 9 0 0 0 15.4 6.36L21 16"/><path d="M16 16h5v5"/>`,
      rocket: `<path d="M4.5 16.5c-1.5 1.3-2 5-2 5s3.7-.5 5-2a3 3 0 0 0-3-3z"/><path d="M12 15l-3-3a22 22 0 0 1 2-3.95A12.9 12.9 0 0 1 22 2c0 2.72-.78 7.5-6 11a22 22 0 0 1-4 2z"/><path d="M9 12H4s.55-3.03 2-4c1.62-1.08 5 0 5 0M12 15v5s3.03-.55 4-2c1.08-1.62 0-5 0-5"/>`,
      zap: `<polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/>`,
      file: `<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6M8 13h8M8 17h5"/>`,
      pin: `<path d="M12 21s-6-5.2-6-10a6 6 0 1 1 12 0c0 4.8-6 10-6 10z"/><circle cx="12" cy="11" r="2"/>`,
      plus: `<path d="M12 5v14M5 12h14"/>`,
      warn: `<path d="M10.3 3.8L1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.8a2 2 0 0 0-3.4 0z"/><path d="M12 9v4M12 17h.01"/>`,
      bulb: `<path d="M9 18h6M10 22h4M12 2a7 7 0 0 0-4 12.7V17h8v-2.3A7 7 0 0 0 12 2z"/>`,
      paw: `<ellipse cx="12" cy="15.5" rx="4" ry="3.2"/><circle cx="6.5" cy="10.5" r="1.6"/><circle cx="10" cy="7.8" r="1.6"/><circle cx="14" cy="7.8" r="1.6"/><circle cx="17.5" cy="10.5" r="1.6"/>`,
      check: `<path d="M20 6L9 17l-5-5"/>`,
      upload: `<path d="M12 15V3m0 0l-4 4m4-4l4 4"/><path d="M4 17v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2"/>`,
      route: `<circle cx="6" cy="18" r="2.5"/><circle cx="18" cy="6" r="2.5"/><path d="M8.5 18H12a3 3 0 0 0 3-3V9a3 3 0 0 1 3-3"/>`,
      compass: `<circle cx="12" cy="12" r="9"/><polygon points="16.2 7.8 14.1 14.1 7.8 16.2 9.9 9.9 16.2 7.8"/>`,
      book: `<path d="M2 4h7a3 3 0 0 1 3 3v13a2 2 0 0 0-2-2H2V4z"/><path d="M22 4h-7a3 3 0 0 0-3 3v13a2 2 0 0 1 2-2h8V4z"/>`,
      pip: `<rect x="3" y="4" width="18" height="16" rx="2"/><rect x="11" y="11" width="8" height="6" rx="1"/>`,
      pinTop: `<path d="M12 17v5M9 10.76a2 2 0 0 1-1.11 1.79l-1.78.9A2 2 0 0 0 5 15.24V17h14v-1.76a2 2 0 0 0-1.11-1.79l-1.78-.9A2 2 0 0 1 15 10.76V6h1a2 2 0 0 0 0-4H8a2 2 0 0 0 0 4h1v4.76z"/>`,
    };
    return `<svg class="ui-ico${cls ? " " + cls : ""}" viewBox="0 0 24 24">${p[name] || p.check}</svg>`;
  }

