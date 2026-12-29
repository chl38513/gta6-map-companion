  // ============ 个人自定义标点 / 便签插旗（My Pins）绘制与管理 ============
  const PIN_COLORS = [
    { hex: "#f5be58", name: "暖金" },
    { hex: "#ff5eb2", name: "霓虹粉" },
    { hex: "#4be3ff", name: "冰青" },
    { hex: "#45df97", name: "翠绿" },
    { hex: "#ff5c6c", name: "警示红" },
    { hex: "#a78bfa", name: "幻紫" },
  ];
  const PIN_ICONS = [
    { key: "flag", label: "旗帜", glyph: "⚑" },
    { key: "star", label: "星标", glyph: "★" },
    { key: "car", label: "载具", glyph: "◆" },
    { key: "warn", label: "注意", glyph: "!" },
    { key: "heart", label: "收藏", glyph: "♥" },
    { key: "pin", label: "定位", glyph: "●" },
  ];

  let pinScreenNodes = []; // [{pin, sx, sy}]
  let editingPinState = null; // { id, x, y, color, icon, isNew }
  const pinModal = document.getElementById("pinModal");
  const myPinsModal = document.getElementById("myPinsModal");

  function drawCustomPins(w, h) {
    pinScreenNodes = [];
    if (!showCustomPins) return;
    const list = activeCustomPins();
    if (!list.length) return;
    uiCtx.save();
    for (const p of list) {
      const [wx, wy] = lngLatToWorld(p.x, p.y);
      const [sx, sy] = worldToScreen(wx, wy);
      pinScreenNodes.push({ pin: p, sx, sy });
      if (sx < -40 || sx > w + 40 || sy < -40 || sy > h + 40) continue;

      const color = p.color || "#f5be58";
      const ico = (PIN_ICONS.find(i => i.key === p.icon) || PIN_ICONS[0]).glyph;

      // 定位泪滴旗帜外形
      uiCtx.beginPath();
      uiCtx.arc(sx, sy - 10, 12, Math.PI * 0.85, Math.PI * 0.15, false);
      uiCtx.lineTo(sx, sy + 5);
      uiCtx.closePath();
      uiCtx.fillStyle = color;
      uiCtx.shadowColor = "rgba(0,0,0,0.55)";
      uiCtx.shadowBlur = 8;
      uiCtx.fill();
      uiCtx.shadowBlur = 0;
      uiCtx.lineWidth = 2;
      uiCtx.strokeStyle = "#ffffff";
      uiCtx.stroke();

      uiCtx.font = `700 11.5px "Microsoft YaHei", sans-serif`;
      uiCtx.textAlign = "center";
      uiCtx.textBaseline = "middle";
      uiCtx.fillStyle = "#121318";
      uiCtx.fillText(ico, sx, sy - 10);

      if (showMarkerNames || camZoom >= 0.28) {
        const tag = p.title.length > 14 ? p.title.slice(0, 13) + "…" : p.title;
        uiCtx.font = `700 11px "Microsoft YaHei", sans-serif`;
        const tw = uiCtx.measureText(tag).width;
        const bx = sx - tw / 2 - 6, by = sy + 8;
        uiCtx.fillStyle = "rgba(14, 16, 22, 0.88)";
        uiCtx.fillRect(bx, by, tw + 12, 18);
        uiCtx.strokeStyle = color;
        uiCtx.lineWidth = 1.2;
        uiCtx.strokeRect(bx, by, tw + 12, 18);
        uiCtx.fillStyle = "#ffffff";
        uiCtx.textBaseline = "top";
        uiCtx.fillText(tag, sx, by + 3);
      }
    }
    uiCtx.restore();
  }

  function pickCustomPin(sx, sy, radius = 18) {
    if (!showCustomPins || !pinScreenNodes.length) return null;
    let best = null, bestD = radius;
    for (const n of pinScreenNodes) {
      const d = Math.hypot(n.sx - sx, (n.sy - 8) - sy);
      if (d <= bestD) { bestD = d; best = n.pin; }
    }
    return best;
  }

  function renderPinPickerUi() {
    if (!editingPinState) return;
    const cBox = document.getElementById("pinColors");
    const iBox = document.getElementById("pinIcons");
    cBox.innerHTML = PIN_COLORS.map(c =>
      `<button type="button" class="pin-color-dot${editingPinState.color === c.hex ? " active" : ""}" style="background:${c.hex};" data-pc="${c.hex}" title="${c.name}"></button>`
    ).join("");
    cBox.querySelectorAll(".pin-color-dot").forEach(b => {
      b.onclick = () => { editingPinState.color = b.dataset.pc; renderPinPickerUi(); };
    });
    iBox.innerHTML = PIN_ICONS.map(ic =>
      `<button type="button" class="pin-ico-chip${editingPinState.icon === ic.key ? " active" : ""}" data-pi="${ic.key}"><span>${ic.glyph}</span><span>${ic.label}</span></button>`
    ).join("");
    iBox.querySelectorAll(".pin-ico-chip").forEach(b => {
      b.onclick = () => { editingPinState.icon = b.dataset.pi; renderPinPickerUi(); };
    });
  }

  function openPinEditor(existingPin = null, lng = null, lat = null) {
    if (existingPin) {
      editingPinState = { ...existingPin, isNew: false };
    } else {
      const [wx, wy] = (lng != null && lat != null) ? lngLatToWorld(lng, lat) : [camX, camY];
      const [fx, fy] = (lng != null && lat != null) ? [lng, lat] : worldToLngLat(wx, wy);
      editingPinState = {
        id: "pin_" + Date.now() + "_" + Math.random().toString(36).slice(2, 7),
        x: Number(fx.toFixed(6)),
        y: Number(fy.toFixed(6)),
        title: "",
        note: "",
        color: "#f5be58",
        icon: "flag",
        isNew: true,
      };
    }
    const [wx, wy] = lngLatToWorld(editingPinState.x, editingPinState.y);
    const near = mapData ? getNearestAreas(wx, wy, 2).map(n => `${n.name}${n.dir}`).join(" / ") : "";
    document.getElementById("pinModalTitle").textContent = editingPinState.isNew ? "新建个人便签插旗" : "编辑个人便签插旗";
    document.getElementById("pinCoordHint").textContent = `位置参考：${near || "-"} (x=${editingPinState.x.toFixed(4)}, y=${editingPinState.y.toFixed(4)})`;
    document.getElementById("pinTitleInput").value = editingPinState.title || "";
    document.getElementById("pinNoteInput").value = editingPinState.note || "";
    document.getElementById("pinDeleteBtn").style.display = editingPinState.isNew ? "none" : "inline-flex";
    renderPinPickerUi();
    openAnimated(pinModal, "flex");
    setTimeout(() => document.getElementById("pinTitleInput").focus(), 60);
  }

  function renderMyPinsList() {
    const box = document.getElementById("myPinsList");
    const tBtn = document.getElementById("toggleShowPinsBtn");
    if (tBtn) {
      tBtn.textContent = `地图显示插旗：${showCustomPins ? "开" : "关"}`;
      tBtn.style.color = showCustomPins ? "var(--gold)" : "var(--muted)";
    }
    const list = activeCustomPins().slice().sort((a, b) => (b.updatedAt || 0) - (a.updatedAt || 0));
    if (!list.length) {
      box.innerHTML = `<div style="text-align:center;padding:24px 12px;color:var(--muted);font-size:12.5px;">暂无个人便签插旗。<br/>桌面端右键地图空白处，或点上方按钮即可插旗！</div>`;
      return;
    }
    box.innerHTML = "";
    for (const p of list) {
      const [wx, wy] = lngLatToWorld(p.x, p.y);
      const near = mapData ? getNearestAreas(wx, wy, 1).map(n => `${n.name}${n.dir}`).join("") : "";
      const row = document.createElement("div");
      row.className = "mypin-row";
      row.innerHTML = `
        <span class="mypin-dot" style="background:${p.color || "#f5be58"};color:${p.color || "#f5be58"};"></span>
        <div style="min-width:0;flex:1;">
          <div style="font-size:13px;font-weight:700;color:var(--text-strong);">${p.title}</div>
          <div style="font-size:11px;color:var(--gold);margin-top:1px;">${near || `x=${p.x.toFixed(3)}, y=${p.y.toFixed(3)}`}</div>
          ${p.note ? `<div style="font-size:11.5px;color:var(--muted);margin-top:3px;line-height:1.45;word-break:break-word;">${p.note}</div>` : ""}
        </div>
        <div style="display:flex;gap:5px;flex-shrink:0;">
          <button class="dp-mini-btn btn-pin-edit" style="font-size:11px;">编辑</button>
          <button class="dp-mini-btn btn-pin-del" style="font-size:11px;color:var(--danger);">删除</button>
        </div>
      `;
      row.onclick = (ev) => {
        if (ev.target.closest("button")) return;
        closeAnimated(myPinsModal);
        showCustomPins = true;
        targetCam = { x: wx, y: wy, zoom: Math.max(camZoom, 0.45) };
        triggerMapPulse(wx, wy);
        needsRender = true;
      };
      row.querySelector(".btn-pin-edit").onclick = () => {
        closeAnimated(myPinsModal);
        openPinEditor(p);
      };
      row.querySelector(".btn-pin-del").onclick = () => {
        if (!confirm(`确定删除便签「${p.title}」吗？`)) return;
        const target = customPins.find(x => x.id === p.id);
        if (target) {
          pushUndo({ type: "pin_delete", id: p.id, prevPin: { ...target }, label: `删除便签「${p.title}」` });
          target.deleted = true;
          target.updatedAt = Date.now();
        }
        saveProgress();
        renderMyPinsList();
        needsRender = true;
        showHotkeyToast(`已删除便签「${p.title}」· Ctrl+Z 可撤销`);
      };
      box.appendChild(row);
    }
  }

  document.getElementById("pinClose").onclick = () => closeAnimated(pinModal);
  document.getElementById("pinCancelBtn").onclick = () => closeAnimated(pinModal);
  pinModal.onclick = (e) => { if (e.target === pinModal) closeAnimated(pinModal); };
  document.getElementById("pinSaveBtn").onclick = () => {
    if (!editingPinState) return;
    const title = (document.getElementById("pinTitleInput").value || "").trim() || "我的便签";
    const note = (document.getElementById("pinNoteInput").value || "").trim();
    const now = Date.now();
    const idx = customPins.findIndex(x => x.id === editingPinState.id);
    const saved = {
      id: editingPinState.id,
      x: editingPinState.x,
      y: editingPinState.y,
      title,
      note,
      color: editingPinState.color || "#f5be58",
      icon: editingPinState.icon || "flag",
      updatedAt: now,
      deleted: false,
    };
    if (idx >= 0) {
      pushUndo({ type: "pin_upsert", id: saved.id, prevPin: { ...customPins[idx] }, label: `编辑便签「${title}」` });
      customPins[idx] = saved;
    } else {
      pushUndo({ type: "pin_upsert", id: saved.id, prevPin: null, label: `新增便签「${title}」` });
      customPins.push(saved);
    }
    showCustomPins = true;
    saveProgress();
    closeAnimated(pinModal);
    const [wx, wy] = lngLatToWorld(saved.x, saved.y);
    triggerMapPulse(wx, wy);
    needsRender = true;
    showHotkeyToast(`已保存便签插旗：${title}`);
  };
  document.getElementById("pinDeleteBtn").onclick = () => {
    if (!editingPinState) return;
    const target = customPins.find(x => x.id === editingPinState.id);
    if (target) {
      pushUndo({ type: "pin_delete", id: target.id, prevPin: { ...target }, label: `删除便签「${target.title}」` });
      target.deleted = true;
      target.updatedAt = Date.now();
    }
    saveProgress();
    closeAnimated(pinModal);
    needsRender = true;
    showHotkeyToast("已删除该便签插旗 · Ctrl+Z 可撤销");
  };

  document.getElementById("myPinsBtn").onclick = () => {
    renderMyPinsList();
    openAnimated(myPinsModal, "flex");
  };
  document.getElementById("myPinsClose").onclick = () => closeAnimated(myPinsModal);
  myPinsModal.onclick = (e) => { if (e.target === myPinsModal) closeAnimated(myPinsModal); };
  document.getElementById("toggleShowPinsBtn").onclick = () => {
    showCustomPins = !showCustomPins;
    renderMyPinsList();
    needsRender = true;
  };
  document.getElementById("myPinsAddBtn").onclick = () => {
    closeAnimated(myPinsModal);
    const [lng, lat] = worldToLngLat(camX, camY);
    openPinEditor(null, lng, lat);
  };

  async function boot() {
    try {
      // 手机 / App 端默认收起侧边栏，露出全屏地图
      if (window.innerWidth <= 768 || window.innerHeight <= 520) {
        sidebar.classList.add("collapsed");
        document.body.classList.remove("sidebar-open");
        collapseBtn.textContent = "展开 »";
      }
      // Android App 内启用一键横竖屏切换按钮（即使系统锁了自动旋转也能随时切）
      const rotBtn = document.getElementById("rotateBtn");
      if (rotBtn && window.AndroidApp && typeof window.AndroidApp.toggleOrientation === "function") {
        rotBtn.style.display = "flex";
        rotBtn.onclick = () => { playCheckSound(); window.AndroidApp.toggleOrientation(); };
      }
      // 监听屏幕旋屏与窗口尺寸变化，即时重绘 WebGL2 画布
      const onViewportResize = () => { needsRender = true; };
      window.addEventListener("resize", onViewportResize);
      window.addEventListener("orientationchange", () => setTimeout(onViewportResize, 120));
      // 检测是否为 Android 离线 App 环境
      fetch("/api/lan-info").then(r => r.json()).then(async info => {
        if (info && info.isAndroid) {
          isAndroid = true;
          updateMobileFsBtn();
          const lb = document.getElementById("lanModalBtn");
          const ld = document.getElementById("lanModalDiv");
          if (lb) lb.style.display = "none";
          if (ld) ld.style.display = "none";
          try {
            const cr = await fetch("/api/peer/config");
            peerConfig = await cr.json();
          } catch {}
          updatePeerUiState();
          if (peerConfig.peerUrl) runPeerSync(true);
          setInterval(() => {
            if (isAndroid && peerConfig.peerUrl && !savingProgress && document.visibilityState !== "hidden") {
              runPeerSync(true);
            }
          }, 3500);
        }
      }).catch(() => {});

      await Promise.all([loadProgress(), loadSaveReport()]);
      const [, meshResp] = await Promise.all([loadApiData(), fetch("/api/mesh")]);
      initWebGL(await meshResp.arrayBuffer());
      // 默认对准原版中心（罪恶城区域）
      camX = mapData.center[0];
      camY = mapData.center[1];
      camZoom = window.innerWidth <= 768 ? 0.11 : 0.16;
      loading.style.display = "none";
      needsRender = true;
      requestAnimationFrame(renderFrame);
      startProgressSyncLoop();
      // 后台静默预载互动攻略目录，支撑标点详情卡「关联攻略」双向跳转
      ensureGuidesLoaded().catch(() => {});
      startHqStatusWatcher();
      // 启动 3 秒后静默检查一次是否有新版本（离线自动忽略）
      setTimeout(() => checkAppUpdate(false), 3000);
    } catch (err) {
      document.getElementById("loadText").textContent = "加载失败：" + err.message;
      console.error(err);
    }
  }

  let hqWatcherTimer = null;
  let hqDismissed = false;
  function startHqStatusWatcher() {
    const pill = document.getElementById("hqProgressPill");
    const msgEl = document.getElementById("hqProgressMsg");
    const fillEl = document.getElementById("hqProgressFill");
    const trackEl = document.getElementById("hqProgressTrack");
    const retryBtn = document.getElementById("hqRetryBtn");
    const closeBtn = document.getElementById("hqCloseBtn");
    if (!pill) return;

    closeBtn.onclick = () => { hqDismissed = true; pill.classList.remove("show"); };
    retryBtn.onclick = async () => {
      hqDismissed = false;
      retryBtn.style.display = "none";
      trackEl.style.display = "block";
      fillEl.style.width = "0%";
      msgEl.textContent = "正在重新连接下载高精矢量图...";
      pill.classList.add("show");
      try { await fetch("/api/hq-retry", { method: "POST" }); } catch {}
      pollHq();
    };

    async function hotReloadZ6() {
      try {
        const r = await fetch("/api/data");
        if (!r.ok) return;
        const fresh = await r.json();
        if (fresh && Array.isArray(fresh.z6Blocks) && fresh.z6Blocks.length > 0) {
          z6BlocksMeta = fresh.z6Blocks;
          z6Pending.clear();
          needsRender = true;
        }
      } catch {}
    }

    async function pollHq() {
      if (hqWatcherTimer) { clearTimeout(hqWatcherTimer); hqWatcherTimer = null; }
      try {
        const r = await fetch("/api/hq-status");
        if (!r.ok) return;
        const st = await r.json();
        if (st.state === "downloading") {
          if (!hqDismissed) {
            pill.classList.add("show");
            trackEl.style.display = "block";
            retryBtn.style.display = "none";
            msgEl.textContent = st.message || `高精矢量图下载中 ${st.percent || 0}%`;
            fillEl.style.width = `${Math.max(2, Math.min(100, Number(st.percent) || 0))}%`;
          }
          hqWatcherTimer = setTimeout(pollHq, 900);
          return;
        }
        if (st.state === "ready" || (st.z6Count && st.z6Count >= 90)) {
          if (z6BlocksMeta.length === 0) {
            await hotReloadZ6();
            if (!hqDismissed) {
              pill.classList.add("show");
              trackEl.style.display = "block";
              retryBtn.style.display = "none";
              fillEl.style.width = "100%";
              msgEl.textContent = "高精矢量图已就绪，已自动切换清晰视图";
              setTimeout(() => pill.classList.remove("show"), 3200);
            }
          } else {
            pill.classList.remove("show");
          }
          return;
        }
        if (st.state === "error") {
          if (!hqDismissed) {
            pill.classList.add("show");
            trackEl.style.display = "none";
            retryBtn.style.display = "inline-block";
            msgEl.textContent = st.message || "高精矢量图下载失败";
          }
          return;
        }
        // idle 且还没有 z6 时稍后再查一次
        if (z6BlocksMeta.length === 0) {
          hqWatcherTimer = setTimeout(pollHq, 1500);
        }
      } catch {
        hqWatcherTimer = setTimeout(pollHq, 3000);
      }
    }
    pollHq();
  }

  // ============ 智能扫图路线（Nearest-Neighbor + 2-opt）与最近未完成点巡航 ============
  let sweepTour = null; // { points: Landmark[], idx: number, totalOriginal: number, capped: boolean, label: string }
  let sweepScreenNodes = []; // [{ idx, sx, sy, lm }]
  let lastDonePos = null; // [wx, wy]
  const sweepBar = document.getElementById("sweepBar");

  // 智能扫图默认排除：服装店、餐饮店、武器店（武装国度）、载具与服务、任务、ATM
  const SWEEP_EXCLUDED_GROUPS = new Set(["服装", "餐饮", "武装国度", "载具与服务", "任务"]);
  const SWEEP_EXCLUDED_CIDS = new Set([
    10290, // ATM
    10358, 10359, 10360, // 任务
    10324, 10325, 10326, 10327, 10328, 10329, 10330, 10331, 10332, // 载具与服务
    10333, 10334, 10335, 10336, // 武器店（武装国度）
    10337, 10338, 10339, 10340, 10341, 10342, 10343, 10344, 10345, // 服装店
    10346, 10347, 10348, 10349, 10350, 10351, // 餐饮店
  ]);

  function isSweepExcluded(lm) {
    if (!lm) return false;
    return SWEEP_EXCLUDED_CIDS.has(lm.cid) || SWEEP_EXCLUDED_GROUPS.has(lm.grp) || lm.cat === "ATM";
  }

  function getVisibleTodoLandmarks(excludeNonCollectibles = true) {
    if (!allLandmarks.length) return [];
    let base;
    if (searchHighlightIds && searchHighlightIds.size > 0) {
      base = allLandmarks.filter(lm => searchHighlightIds.has(lm.id) && !collected.has(lm.id));
    } else {
      base = allLandmarks.filter(lm => selectedCats.has(lm.cid) && !collected.has(lm.id));
    }
    if (!excludeNonCollectibles) return base;
    return base.filter(lm => !isSweepExcluded(lm));
  }

  function getAnchorPos() {
    return lastDonePos || [camX, camY];
  }

  function flyToNearestTodo() {
    const todos = getVisibleTodoLandmarks(true);
    if (!todos.length) {
      const raw = getVisibleTodoLandmarks(false);
      showHotkeyToast(raw.length
        ? "已勾选点位均为默认排除项（服装/餐饮/武器店/载具服务/任务/ATM）"
        : "当前已勾选分类没有未完成点位");
      return null;
    }
    const [ax, ay] = getAnchorPos();
    let best = null, bestD = Infinity;
    for (const lm of todos) {
      const d = Math.hypot(lm.wx - ax, lm.wy - ay);
      if (d < bestD) { bestD = d; best = lm; }
    }
    if (best) {
      openDetail(best, true);
      showHotkeyToast(`最近未完成点：${best.name}`);
    }
    return best;
  }

  function optimizeTourOrder(list, ax, ay, maxCount = 60) {
    const totalOriginal = list.length;
    let pool = list.slice();
    let capped = false;
    if (pool.length > maxCount) {
      pool.sort((a, b) => Math.hypot(a.wx - ax, a.wy - ay) - Math.hypot(b.wx - ax, b.wy - ay));
      pool = pool.slice(0, maxCount);
      capped = true;
    }
    // 1. Greedy Nearest-Neighbor from anchor
    const remaining = pool.slice();
    const route = [];
    let cx = ax, cy = ay;
    while (remaining.length) {
      let bestI = 0, bestD = Infinity;
      for (let i = 0; i < remaining.length; i++) {
        const d = Math.hypot(remaining[i].wx - cx, remaining[i].wy - cy);
        if (d < bestD) { bestD = d; bestI = i; }
      }
      const next = remaining.splice(bestI, 1)[0];
      route.push(next);
      cx = next.wx; cy = next.wy;
    }
    // 2. 2-opt 去交叉优化（最多 3 轮，<=60 点耗时 <1ms）
    const dist = (a, b) => Math.hypot(a.wx - b.wx, a.wy - b.wy);
    for (let pass = 0; pass < 3; pass++) {
      let improved = false;
      for (let i = 0; i < route.length - 2; i++) {
        for (let j = i + 2; j < route.length - 1; j++) {
          if (dist(route[i], route[j]) + dist(route[i + 1], route[j + 1]) + 1e-6 < dist(route[i], route[i + 1]) + dist(route[j], route[j + 1])) {
            let l = i + 1, r = j;
            while (l < r) { const tmp = route[l]; route[l] = route[r]; route[r] = tmp; l++; r--; }
            improved = true;
          }
        }
      }
      if (!improved) break;
    }
    return { route, totalOriginal, capped };
  }

  function drawSweepOverlay(w, h) {
    sweepScreenNodes = [];
    if (!sweepTour || !sweepTour.points.length) return;
    const pts = sweepTour.points.map((lm, idx) => {
      const [sx, sy] = worldToScreen(lm.wx, lm.wy);
      const done = collected.has(lm.id);
      return { idx, sx, sy, lm, done };
    });

    uiCtx.save();
    if (pts.length >= 2) {
      uiCtx.lineCap = "round";
      uiCtx.lineJoin = "round";
      uiCtx.beginPath();
      uiCtx.moveTo(pts[0].sx, pts[0].sy);
      for (let i = 1; i < pts.length; i++) uiCtx.lineTo(pts[i].sx, pts[i].sy);
      uiCtx.lineWidth = 6;
      uiCtx.strokeStyle = "rgba(8, 14, 22, 0.72)";
      uiCtx.stroke();

      uiCtx.setLineDash([8, 6]);
      uiCtx.lineWidth = 2.8;
      uiCtx.strokeStyle = "rgba(75, 227, 255, 0.92)";
      uiCtx.stroke();
      uiCtx.setLineDash([]);

      for (let i = 0; i < pts.length - 1; i++) {
        const a = pts[i], b = pts[i + 1];
        const len = Math.hypot(b.sx - a.sx, b.sy - a.sy);
        if (len < 36) continue;
        const mx = (a.sx + b.sx) / 2, my = (a.sy + b.sy) / 2;
        const ang = Math.atan2(b.sy - a.sy, b.sx - a.sx);
        uiCtx.save();
        uiCtx.translate(mx, my);
        uiCtx.rotate(ang);
        uiCtx.beginPath();
        uiCtx.moveTo(6, 0); uiCtx.lineTo(-5, -4.5); uiCtx.lineTo(-5, 4.5); uiCtx.closePath();
        uiCtx.fillStyle = "#4be3ff";
        uiCtx.strokeStyle = "#08121a";
        uiCtx.lineWidth = 1.5;
        uiCtx.stroke();
        uiCtx.fill();
        uiCtx.restore();
      }
    }

    for (const p of pts) {
      const isCur = p.idx === sweepTour.idx;
      sweepScreenNodes.push({ idx: p.idx, sx: p.sx, sy: p.sy, lm: p.lm });
      if (p.sx < -40 || p.sx > w + 40 || p.sy < -40 || p.sy > h + 40) continue;
      const r = isCur ? 15 : 11.5;
      if (isCur) {
        uiCtx.beginPath();
        uiCtx.arc(p.sx, p.sy, r + 6, 0, Math.PI * 2);
        uiCtx.fillStyle = "rgba(75, 227, 255, 0.24)";
        uiCtx.fill();
      }
      uiCtx.beginPath();
      uiCtx.arc(p.sx, p.sy, r, 0, Math.PI * 2);
      uiCtx.fillStyle = p.done ? "#2f9e5b" : (isCur ? "#f5be58" : "#0e1d2b");
      uiCtx.fill();
      uiCtx.lineWidth = isCur ? 2.6 : 2;
      uiCtx.strokeStyle = isCur ? "#ffffff" : "#4be3ff";
      uiCtx.stroke();

      uiCtx.font = `700 ${isCur ? 12 : 10.5}px "Microsoft YaHei", sans-serif`;
      uiCtx.textAlign = "center";
      uiCtx.textBaseline = "middle";
      uiCtx.fillStyle = p.done ? "#eafff1" : (isCur ? "#15120c" : "#d9f8ff");
      uiCtx.fillText(p.done ? "✓" : String(p.idx + 1), p.sx, p.sy + 0.5);
    }
    uiCtx.restore();
  }

  function pickSweepStep(sx, sy, radius = 20) {
    if (!sweepTour || !sweepScreenNodes.length) return -1;
    let best = -1, bestD = radius;
    for (const n of sweepScreenNodes) {
      const d = Math.hypot(n.sx - sx, n.sy - sy);
      if (d <= bestD) { bestD = d; best = n.idx; }
    }
    return best;
  }

  function renderSweepBar() {
    if (!sweepBar) return;
    if (!sweepTour || !sweepTour.points.length) {
      sweepBar.style.display = "none";
      return;
    }
    const lm = sweepTour.points[sweepTour.idx];
    const doneCnt = sweepTour.points.filter(x => collected.has(x.id)).length;
    document.getElementById("swProgress").textContent = `扫图 ${sweepTour.idx + 1}/${sweepTour.points.length} (已完 ${doneCnt})`;
    document.getElementById("swName").textContent = lm.name;
    document.getElementById("swSub").textContent = `${lm.cat} · ${lm.nearText}`;
    const btn = document.getElementById("swDoneNextBtn");
    if (btn) {
      const isDone = collected.has(lm.id);
      btn.innerHTML = `${lineIco("check", "sm")}${isDone ? "飞往下一站" : "打卡并下一站"}`;
    }
    sweepBar.style.display = "flex";
    if (typeof renderMiniPrompter === "function") renderMiniPrompter();
  }

  function selectSweepStep(idx, fly = true) {
    if (!sweepTour || !sweepTour.points.length) return;
    sweepTour.idx = (idx + sweepTour.points.length) % sweepTour.points.length;
    const lm = sweepTour.points[sweepTour.idx];
    selectedId = lm.id;
    renderSweepBar();
    if (fly) {
      targetCam = { x: lm.wx, y: lm.wy, zoom: Math.max(camZoom, 0.42) };
      triggerMapPulse(lm.wx, lm.wy);
    }
    needsRender = true;
  }

  function completeCurrentSweepAndNext() {
    if (!sweepTour || !sweepTour.points.length) return;
    const cur = sweepTour.points[sweepTour.idx];
    if (!collected.has(cur.id)) {
      playCheckSound(true);
      pushUndo({ type: "toggle_lm", id: cur.id, prevDone: false, label: `扫图打卡「${cur.name}」` });
      collected.add(cur.id);
      lastDonePos = [cur.wx, cur.wy];
      saveProgress();
      renderCatalogSidebar();
    }
    // 找下一个尚未完成的站点
    let nextIdx = -1;
    for (let offset = 1; offset <= sweepTour.points.length; offset++) {
      const cand = (sweepTour.idx + offset) % sweepTour.points.length;
      if (!collected.has(sweepTour.points[cand].id)) { nextIdx = cand; break; }
    }
    if (nextIdx >= 0) {
      selectSweepStep(nextIdx, true);
      showHotkeyToast(`已打卡「${cur.name}」→ 飞往第 ${nextIdx + 1} 站`);
    } else {
      renderSweepBar();
      needsRender = true;
      showHotkeyToast(`太棒了！本轮 ${sweepTour.points.length} 处扫图点位已全部完成`);
    }
  }

  function fitSweepRoute() {
    if (!sweepTour || !sweepTour.points.length) return;
    fitLandmarks(sweepTour.points);
    needsRender = true;
  }

  function stopSmartSweep(silent = false) {
    if (!sweepTour) return;
    sweepTour = null;
    sweepScreenNodes = [];
    if (sweepBar) sweepBar.style.display = "none";
    needsRender = true;
    if (typeof renderMiniPrompter === "function") renderMiniPrompter();
    if (!silent) showHotkeyToast("已退出智能扫图路线");
  }

  function startSmartSweep() {
    const rawTodos = getVisibleTodoLandmarks(false);
    const todos = rawTodos.filter(lm => !isSweepExcluded(lm));
    const skipped = rawTodos.length - todos.length;
    if (!todos.length) {
      showHotkeyToast(skipped > 0
        ? "智能扫图默认排除服装/餐饮/武器店/载具服务/任务/ATM，当前无其他未完成点"
        : "当前已勾选分类没有未完成点位可规划");
      return;
    }
    if (isGuideOpen()) closeGuideDrawer();
    closeAnimated(detailPopup);
    const [ax, ay] = getAnchorPos();
    const { route, totalOriginal, capped } = optimizeTourOrder(todos, ax, ay, 60);
    sweepTour = { points: route, idx: 0, totalOriginal, capped, label: "智能扫图" };
    renderSweepBar();
    selectSweepStep(0, true);
    const skipHint = skipped > 0 ? "（已自动排除商店/服务/任务/ATM）" : "";
    showHotkeyToast(
      capped
        ? `已规划视野附近 ${route.length} 点（共 ${totalOriginal} 点）${skipHint}`
        : `已规划 ${route.length} 点最优扫图路线${skipHint}`
    );
  }

  document.getElementById("sweepPlanBtn").onclick = () => {
    if (sweepTour) stopSmartSweep(); else startSmartSweep();
  };
  document.getElementById("nearestTodoBtn").onclick = () => flyToNearestTodo();
  document.getElementById("swDoneNextBtn").onclick = () => completeCurrentSweepAndNext();
  document.getElementById("swPrevBtn").onclick = () => selectSweepStep((sweepTour ? sweepTour.idx : 0) - 1, true);
  document.getElementById("swNextBtn").onclick = () => selectSweepStep((sweepTour ? sweepTour.idx : 0) + 1, true);
  document.getElementById("swFitBtn").onclick = () => fitSweepRoute();
  document.getElementById("swCloseBtn").onclick = () => stopSmartSweep();

  // ============ 桌面「置顶小地图」与「极简悬浮小图标」三态平滑切换 ============
  let desktopViewMode = "normal"; // "normal" | "minimap" | "icon"
  let desktopTopMost = true;
  const MINI_OPACITY_STEPS = [1.0, 0.88, 0.74];
  let miniOpacityIdx = 0;

  function isNativeDesktopHost() {
    return !!(window.__GTA_DESKTOP_HOST__ || (window.chrome && window.chrome.webview));
  }

  function postDesktopMsg(cmd) {
    try {
      if (window.chrome && window.chrome.webview && typeof window.chrome.webview.postMessage === "function") {
        window.chrome.webview.postMessage(cmd);
        return true;
      }
    } catch {}
    return false;
  }

  function triggerViewTransitionAnim() {
    const appEl = document.getElementById("app");
    if (!appEl) return;
    appEl.classList.remove("view-animating");
    void appEl.offsetWidth;
    appEl.classList.add("view-animating");
    setTimeout(() => appEl.classList.remove("view-animating"), 260);
  }

  function renderMiniPrompter() {
    // 在小地图模式下，仅当有活跃攻略或扫图路线时在底部浮出单行极简胶囊
    const pill = document.getElementById("miniRoutePill");
    const titleEl = document.getElementById("mrpTitle");
    const doneBtn = document.getElementById("mrpDone");
    if (!pill || !titleEl || !doneBtn) return;
    if (desktopViewMode !== "minimap") {
      pill.classList.remove("show");
      return;
    }
    const native = isNativeDesktopHost();
    const tmBtn = document.getElementById("mmTopMostBtn");
    const opBtn = document.getElementById("mmOpacityBtn");
    if (tmBtn) tmBtn.style.display = native ? "inline-flex" : "none";
    if (opBtn) opBtn.style.display = native ? "inline-flex" : "none";

    if (activeGuide && Array.isArray(activeGuide.steps) && activeGuide.steps.length) {
      const st = activeGuide.steps[activeGuideStepIdx] || activeGuide.steps[0];
      const done = isGuideStepDone(activeGuide.id, st.order) || (st.landmarkId && collected.has(st.landmarkId));
      titleEl.textContent = `${st.order}/${activeGuide.steps.length} · ${st.title}`;
      doneBtn.textContent = done ? "✓" : "记完成";
      doneBtn.classList.toggle("active", !done);
      pill.classList.add("show");
      return;
    }
    if (sweepTour && sweepTour.points.length) {
      const lm = sweepTour.points[sweepTour.idx];
      const isDone = collected.has(lm.id);
      titleEl.textContent = `${sweepTour.idx + 1}/${sweepTour.points.length} · ${lm.name}`;
      doneBtn.textContent = isDone ? "下一站" : "✓ 打卡";
      doneBtn.classList.add("active");
      pill.classList.add("show");
      return;
    }
    pill.classList.remove("show");
  }

  function applyDesktopViewMode(mode, notifyHost = true) {
    const valid = (mode === "minimap" || mode === "icon") ? mode : "normal";
    const changed = desktopViewMode !== valid;
    desktopViewMode = valid;
    document.body.classList.toggle("native-host", isNativeDesktopHost());
    document.body.classList.toggle("minimap-mode", valid === "minimap");
    document.body.classList.toggle("icon-mode", valid === "icon");
    if (valid !== "normal") closeAllCenterModals();
    if (valid === "icon") trimZ6GpuCache(null, 0, 0);
    else if (valid === "minimap") trimZ6GpuCache(lastActiveZ6Keys, 16, 16 * 1024 * 1024);
    if (changed) triggerViewTransitionAnim();
    if (notifyHost) postDesktopMsg(`mode:${valid}`);
    renderMiniPrompter();
    setTimeout(() => { needsRender = true; }, 90);
    setTimeout(() => { needsRender = true; }, 220);
  }

  window.__onDesktopState = (mode, topMost, opacityVal) => {
    const m = (mode === "minimap" || mode === "icon" || mode === "normal") ? mode : (mode ? "minimap" : "normal");
    desktopTopMost = !!topMost;
    const tmBtn = document.getElementById("mmTopMostBtn");
    if (tmBtn) tmBtn.classList.toggle("active", desktopTopMost);
    if (typeof opacityVal === "number") {
      const opBtn = document.getElementById("mmOpacityBtn");
      if (opBtn) opBtn.textContent = `${Math.round(opacityVal * 100)}%`;
    }
    applyDesktopViewMode(m, false);
  };

  const miniMapBtn = document.getElementById("miniMapBtn");
  if (miniMapBtn) miniMapBtn.onclick = () => applyDesktopViewMode(desktopViewMode === "normal" ? "minimap" : "normal");
  const gdMiniBtn = document.getElementById("gdMiniBtn");
  if (gdMiniBtn) gdMiniBtn.onclick = () => applyDesktopViewMode("minimap");
  const swMiniBtn = document.getElementById("swMiniBtn");
  if (swMiniBtn) swMiniBtn.onclick = () => applyDesktopViewMode("minimap");
  const miniMapBarEl = document.getElementById("miniMapBar");
  if (miniMapBarEl) {
    miniMapBarEl.addEventListener("mousedown", (e) => {
      if (e.button !== 0 || desktopViewMode !== "minimap") return;
      if (e.target.closest("button")) return;
      postDesktopMsg("window:drag");
    });
  }
  document.getElementById("mmToIconBtn").onclick = () => applyDesktopViewMode("icon");
  document.getElementById("mmRestoreBtn").onclick = () => applyDesktopViewMode("normal");
  document.getElementById("mmTopMostBtn").onclick = () => {
    desktopTopMost = !desktopTopMost;
    document.getElementById("mmTopMostBtn").classList.toggle("active", desktopTopMost);
    postDesktopMsg(desktopTopMost ? "topmost:on" : "topmost:off");
  };
  document.getElementById("mmOpacityBtn").onclick = () => {
    miniOpacityIdx = (miniOpacityIdx + 1) % MINI_OPACITY_STEPS.length;
    const val = MINI_OPACITY_STEPS[miniOpacityIdx];
    document.getElementById("mmOpacityBtn").textContent = `${Math.round(val * 100)}%`;
    postDesktopMsg(`opacity:${val.toFixed(2)}`);
  };

  // 小地图极简底部路线条事件
  document.getElementById("mrpPrev").onclick = () => {
    if (activeGuide) selectGuideStep(activeGuideStepIdx - 1, true);
    else if (sweepTour) selectSweepStep(sweepTour.idx - 1, true);
  };
  document.getElementById("mrpNext").onclick = () => {
    if (activeGuide) selectGuideStep(activeGuideStepIdx + 1, true);
    else if (sweepTour) selectSweepStep(sweepTour.idx + 1, true);
  };
  document.getElementById("mrpDone").onclick = () => {
    if (activeGuide && activeGuide.steps[activeGuideStepIdx]) {
      const st = activeGuide.steps[activeGuideStepIdx];
      toggleGuideStepDone(activeGuide.id, st.order);
      if (st.landmarkId && isGuideStepDone(activeGuide.id, st.order) && !collected.has(st.landmarkId)) {
        playCheckSound(true);
        pushUndo({ type: "toggle_lm", id: st.landmarkId, prevDone: false, label: "完成攻略点位" });
        collected.add(st.landmarkId);
        saveProgress();
        renderCatalogSidebar();
      }
      renderGuideSteps();
      renderMiniPrompter();
      needsRender = true;
    } else if (sweepTour) {
      completeCurrentSweepAndNext();
    }
  };

  // 悬浮小图标交互：单击展开小地图、按住拖动位置、右键直接还原大地图
  const miniIconBtn = document.getElementById("miniIconBtn");
  if (miniIconBtn) {
    let iconDownPos = null;
    let iconDragged = false;
    miniIconBtn.addEventListener("mousedown", (e) => {
      if (e.button !== 0) return;
      iconDownPos = [e.screenX, e.screenY];
      iconDragged = false;
    });
    window.addEventListener("mousemove", (e) => {
      if (!iconDownPos || desktopViewMode !== "icon") return;
      if (Math.hypot(e.screenX - iconDownPos[0], e.screenY - iconDownPos[1]) > 5) {
        iconDragged = true;
        iconDownPos = null;
        postDesktopMsg("window:drag");
      }
    });
    window.addEventListener("mouseup", () => { iconDownPos = null; });
    miniIconBtn.onclick = () => {
      if (iconDragged) { iconDragged = false; return; }
      applyDesktopViewMode("minimap");
    };
    miniIconBtn.oncontextmenu = (e) => {
      e.preventDefault();
      applyDesktopViewMode("normal");
    };
  }

  // ============ 桌面端全局快捷键与速查浮层 ============
  const shortcutModal = document.getElementById("shortcutModal");
  const hotkeyToast = document.getElementById("hotkeyToast");
  const searchKbdHint = document.getElementById("searchKbdHint");
  let hotkeyToastTimer = null;

  function showHotkeyToast(msg) {
    if (!hotkeyToast) return;
    hotkeyToast.textContent = msg;
    hotkeyToast.classList.add("show");
    if (hotkeyToastTimer) clearTimeout(hotkeyToastTimer);
    hotkeyToastTimer = setTimeout(() => hotkeyToast.classList.remove("show"), 1350);
  }

  function syncSearchKbdHint() {
    if (!searchKbdHint) return;
    searchKbdHint.style.display = searchInput.value.trim() ? "none" : "";
  }
  searchInput.addEventListener("input", syncSearchKbdHint);
  searchClear.addEventListener("click", syncSearchKbdHint);

  const isOverlayOpen = (el) => !!(el && el.style.display && el.style.display !== "none" && !el.classList.contains("is-closing"));
  const isGuideOpen = () => guideDrawer.classList.contains("open") && !guideDrawer.classList.contains("is-closing");
  const isGuideStepMode = () => isGuideOpen() && gdStepView.style.display !== "none" && !!activeGuide;

  function closeAllCenterModals(except = null) {
    for (const m of [pinModal, myPinsModal, shortcutModal, updateModal, lanModal, peerModal, compendiumModal, saveModal]) {
      if (m && m !== except && isOverlayOpen(m)) closeAnimated(m);
    }
  }

  function anyCenterModalOpen() {
    return [pinModal, myPinsModal, shortcutModal, updateModal, lanModal, peerModal, compendiumModal, saveModal].some(isOverlayOpen);
  }

  function toggleShortcutModal() {
    if (isOverlayOpen(shortcutModal)) {
      closeAnimated(shortcutModal);
    } else {
      openAnimated(shortcutModal, "flex");
    }
  }
  const scCloseBtn = document.getElementById("scClose");
  if (scCloseBtn) scCloseBtn.onclick = () => closeAnimated(shortcutModal);
  if (shortcutModal) shortcutModal.onclick = (e) => { if (e.target === shortcutModal) closeAnimated(shortcutModal); };
  const scHelpBtn = document.getElementById("shortcutHelpBtn");
  if (scHelpBtn) scHelpBtn.onclick = toggleShortcutModal;

  function focusSmartSearch() {
    if (isOverlayOpen(compendiumModal)) {
      const inp = document.getElementById("cpSearchInput");
      if (inp) { inp.focus(); inp.select(); }
      return;
    }
    if (isGuideOpen() && gdDirView.style.display !== "none") {
      gdSearchInput.focus();
      gdSearchInput.select();
      return;
    }
    closeAllCenterModals();
    searchInput.focus();
    searchInput.select();
  }

  function panMapByScreen(dxPx, dyPx) {
    const z = targetCam ? targetCam.zoom : camZoom;
    const bx = targetCam ? targetCam.x : camX;
    const by = targetCam ? targetCam.y : camY;
    targetCam = { x: bx + dxPx / z, y: by + dyPx / z, zoom: z };
    needsRender = true;
  }

  function zoomMapByFactor(factor) {
    const z = targetCam ? targetCam.zoom : camZoom;
    const bx = targetCam ? targetCam.x : camX;
    const by = targetCam ? targetCam.y : camY;
    targetCam = { x: bx, y: by, zoom: Math.max(0.025, Math.min(8, z * factor)) };
    needsRender = true;
  }

  window.addEventListener("keydown", (e) => {
    const ae = document.activeElement;
    const inInput = !!(ae && (ae.tagName === "INPUT" || ae.tagName === "TEXTAREA" || ae.tagName === "SELECT" || ae.isContentEditable));
    const key = e.key;
    const lower = key.length === 1 ? key.toLowerCase() : key;

    // 1. Ctrl+K / Cmd+K 智能搜索（在输入框内也支持）
    if ((e.ctrlKey || e.metaKey) && !e.altKey && lower === "k") {
      e.preventDefault();
      focusSmartSearch();
      return;
    }

    // 1b. Ctrl+Z / Cmd+Z 一键撤销最近操作（输入框内保留系统文本撤销）
    if ((e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey && lower === "z" && !inInput) {
      e.preventDefault();
      undoLastAction();
      return;
    }

    // 2. Esc：输入框内先失焦，否则按优先级逐层关闭浮层
    if (key === "Escape") {
      if (inInput) {
        ae.blur();
        if (ae === searchInput && isOverlayOpen(searchPopup)) closeAnimated(searchPopup);
        return;
      }
      if (isOverlayOpen(imgLightbox)) { closeAnimated(imgLightbox); return; }
      if (desktopViewMode === "icon") { applyDesktopViewMode("minimap"); return; }
      if (desktopViewMode === "minimap") { applyDesktopViewMode("normal"); return; }
      if (isOverlayOpen(pinModal)) { closeAnimated(pinModal); return; }
      if (isOverlayOpen(myPinsModal)) { closeAnimated(myPinsModal); return; }
      if (isOverlayOpen(shortcutModal)) { closeAnimated(shortcutModal); return; }
      if (isOverlayOpen(updateModal)) { closeAnimated(updateModal); return; }
      if (isOverlayOpen(lanModal)) { closeAnimated(lanModal); return; }
      if (isOverlayOpen(peerModal)) { closeAnimated(peerModal); return; }
      if (isOverlayOpen(compendiumModal)) { closeAnimated(compendiumModal); return; }
      if (isOverlayOpen(saveModal)) { closeAnimated(saveModal); return; }
      if (isOverlayOpen(searchPopup)) { closeAnimated(searchPopup); return; }
      if (isOverlayOpen(detailPopup)) {
        closeAnimated(detailPopup);
        selectedId = null;
        needsRender = true;
        return;
      }
      if (isGuideOpen()) { closeGuideDrawer(); return; }
      if (sweepTour) { stopSmartSweep(); return; }
      return;
    }

    // 输入中或按住修饰键（Ctrl/Meta/Alt）时不拦截单键热键
    if (inInput || e.ctrlKey || e.metaKey || e.altKey) return;

    // 3. 快捷键速查 (? 或 F1)
    if (key === "?" || key === "F1") {
      e.preventDefault();
      toggleShortcutModal();
      return;
    }

    // 4. 智能聚焦搜索 (/)
    if (key === "/") {
      e.preventDefault();
      focusSmartSearch();
      return;
    }

    // 若快捷键速查弹窗打开，除上面 Esc/? 外不响应其他底层操作
    if (isOverlayOpen(shortcutModal)) return;

    // 5. 灯箱切图 & 弹窗内数字键快捷切页
    if (isOverlayOpen(imgLightbox)) {
      if (key === "ArrowLeft") { e.preventDefault(); document.getElementById("lbPrevBtn").click(); return; }
      if (key === "ArrowRight") { e.preventDefault(); document.getElementById("lbNextBtn").click(); return; }
      return;
    }
    if (isOverlayOpen(compendiumModal)) {
      const cpMap = { "1": "vehicles", "2": "weapons", "3": "animals" };
      if (cpMap[key]) { e.preventDefault(); selectCompendiumTab(cpMap[key]); return; }
    }
    if (isOverlayOpen(saveModal)) {
      const smMap = { "1": "overview", "2": "character", "3": "trophies", "4": "weapons", "5": "vehicles", "6": "wardrobe" };
      if (smMap[key]) {
        e.preventDefault();
        activeSaveTab = smMap[key];
        document.querySelectorAll("#smTabs .sm-tab").forEach(b => b.classList.toggle("active", b.dataset.tab === activeSaveTab));
        renderSaveModalBody();
        flashSubView(document.getElementById("smBody"));
        return;
      }
    }

    // 6. 全局功能面板一键开关 & 主题轮换
    if (lower === "g") {
      e.preventDefault();
      closeAllCenterModals();
      if (isGuideOpen()) closeGuideDrawer(); else openGuideDrawer();
      return;
    }
    if (lower === "c") {
      e.preventDefault();
      if (isOverlayOpen(compendiumModal)) closeAnimated(compendiumModal);
      else { closeAllCenterModals(compendiumModal); openCompendiumModal(cpActiveTab || "vehicles"); }
      return;
    }
    if (lower === "s") {
      e.preventDefault();
      if (isOverlayOpen(saveModal)) closeAnimated(saveModal);
      else { closeAllCenterModals(saveModal); openSaveModal(saveReport && saveReport.slot ? "overview" : "extract"); }
      return;
    }
    if (lower === "q") {
      e.preventDefault();
      if (isAndroid) {
        if (isOverlayOpen(peerModal)) closeAnimated(peerModal);
        else { closeAllCenterModals(peerModal); document.getElementById("peerSyncBtn").click(); }
      } else {
        if (isOverlayOpen(lanModal)) closeAnimated(lanModal);
        else { closeAllCenterModals(lanModal); document.getElementById("lanModalBtn").click(); }
      }
      return;
    }
    if (lower === "t") {
      e.preventDefault();
      const order = ["obsidian", "vice", "light"];
      const labels = { obsidian: "极夜", vice: "霓虹", light: "浅色" };
      const cur = document.documentElement.dataset.theme || "obsidian";
      const next = order[(order.indexOf(cur) + 1) % order.length];
      applyUiTheme(next);
      showHotkeyToast(`已切换主题：${labels[next]}`);
      return;
    }

    // 以下热键仅在没有居中大弹窗遮挡时生效
    if (anyCenterModalOpen()) return;

    // 7. 侧边栏折叠 ([ 或 Tab)
    if (key === "[" || key === "Tab") {
      e.preventDefault();
      collapseBtn.click();
      return;
    }

    // 8. 地图视野控制：方向键平移、+/- 缩放、0/R 重置、L 区域地名
    const panStep = e.shiftKey ? 280 : 140;
    if (key === "ArrowUp") { e.preventDefault(); panMapByScreen(0, -panStep); return; }
    if (key === "ArrowDown") { e.preventDefault(); panMapByScreen(0, panStep); return; }
    if (key === "ArrowLeft") { e.preventDefault(); panMapByScreen(-panStep, 0); return; }
    if (key === "ArrowRight") { e.preventDefault(); panMapByScreen(panStep, 0); return; }
    if (key === "+" || key === "=") { e.preventDefault(); zoomMapByFactor(1.45); return; }
    if (key === "-" || key === "_") { e.preventDefault(); zoomMapByFactor(1 / 1.45); return; }
    if (key === "0" || lower === "r") {
      e.preventDefault();
      resetFullView();
      showHotkeyToast("已重置全岛视角");
      return;
    }
    if (lower === "l") {
      e.preventDefault();
      document.getElementById("toggleAreasBtn").click();
      showHotkeyToast(`区域地名：${showAreas ? "开" : "关"}`);
      return;
    }
    if (lower === "b" || key === "F2") {
      e.preventDefault();
      applyDesktopViewMode(desktopViewMode === "normal" ? "minimap" : "normal");
      return;
    }
    if (lower === "p") {
      e.preventDefault();
      if (sweepTour) stopSmartSweep(); else startSmartSweep();
      return;
    }
    if (lower === "n") {
      e.preventDefault();
      flyToNearestTodo();
      return;
    }

    // 9. 智能扫图巡航快捷键：,/. 切站，Space/Enter 打卡并下一站，V 全路线
    if (sweepTour && sweepTour.points.length) {
      if (key === "," || key === "<" || key === "PageUp") {
        e.preventDefault();
        selectSweepStep(sweepTour.idx - 1, true);
        return;
      }
      if (key === "." || key === ">" || key === "PageDown") {
        e.preventDefault();
        selectSweepStep(sweepTour.idx + 1, true);
        return;
      }
      if (key === "v" || lower === "v") {
        e.preventDefault();
        fitSweepRoute();
        showHotkeyToast("已缩放至扫图全路线");
        return;
      }
      if ((key === " " || key === "Enter") && !isOverlayOpen(detailPopup)) {
        e.preventDefault();
        completeCurrentSweepAndNext();
        return;
      }
    }

    // 9. 点位详情卡操作：Space/Enter 完成打卡，F 居中定位
    if (isOverlayOpen(detailPopup) && selectedId !== null) {
      if (key === " " || key === "Enter") {
        e.preventDefault();
        const btn = document.getElementById("dpDoneBtn");
        if (btn) btn.click();
        return;
      }
      if (lower === "f") {
        e.preventDefault();
        const btn = document.getElementById("dpLocateBtn");
        if (btn) btn.click();
        return;
      }
    }

    // 10. 攻略步骤模式快捷键：,/. 切步，M 打卡当前步，V 全路线，Backspace 返回目录
    if (isGuideStepMode()) {
      if (key === "," || key === "<" || key === "PageUp") {
        e.preventDefault();
        selectGuideStep(activeGuideStepIdx - 1, true);
        return;
      }
      if (key === "." || key === ">" || key === "PageDown") {
        e.preventDefault();
        selectGuideStep(activeGuideStepIdx + 1, true);
        return;
      }
      if (lower === "m") {
        e.preventDefault();
        const st = activeGuide.steps[activeGuideStepIdx];
        if (st) {
          toggleGuideStepDone(activeGuide.id, st.order);
          renderGuideSteps();
          needsRender = true;
          const nowDone = isGuideStepDone(activeGuide.id, st.order);
          showHotkeyToast(nowDone ? `步骤 ${st.order} 已记为完成` : `已取消步骤 ${st.order} 完成标记`);
        }
        return;
      }
      if (lower === "v") {
        e.preventDefault();
        fitGuideRoute();
        showHotkeyToast("已缩放至全路线视野");
        return;
      }
      if (key === "Backspace") {
        e.preventDefault();
        showGuideDirectoryView();
        return;
      }
    }
  });

  boot();
