// ============ localStorage 容错封装（兼容受限 WebView / 隐私模式） ============
function safeGetStorage(key, fallback = null) {
  try {
    const v = window.localStorage.getItem(key);
    return v === null ? fallback : v;
  } catch {
    return fallback;
  }
}

function safeSetStorage(key, value) {
  try {
    window.localStorage.setItem(key, value);
    return true;
  } catch {
    return false;
  }
}

  const STORAGE_DONE = "gta6_collected_ids_v1";
  let collected = new Set();
  let customPins = []; // [{id, x, y, title, note, color, icon, updatedAt, deleted}]
  let showCustomPins = true;
  let saveHistory = [];

  let lastProgressKey = "";
  let savingProgress = false;

  function activeCustomPins() {
    return customPins.filter(p => p && !p.deleted);
  }

  function updateMyPinsCounter() {
    const lbl = document.getElementById("myPinsBtnLbl");
    if (lbl) lbl.textContent = `便签(${activeCustomPins().length})`;
  }

  async function loadProgress() {
    try {
      const r = await fetch("/api/progress", { cache: "no-store" });
      const data = await r.json();
      const fileIds = Array.isArray(data.collectedIds) ? data.collectedIds : [];
      collected = new Set(fileIds);
      customPins = Array.isArray(data.customPins) ? data.customPins : [];
      const activePinCnt = activeCustomPins().length;
      lastProgressKey = `${data.rev || 0}|${data.updatedAt || ""}|${fileIds.length}|${activePinCnt}`;
      updateMyPinsCounter();
    } catch {
      collected = new Set();
      customPins = [];
    }
  }

  async function saveProgress() {
    const arr = [...collected];
    savingProgress = true;
    try {
      const r = await fetch("/api/progress", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ collectedIds: arr, customPins }),
      });
      const res = await r.json().catch(() => null);
      if (res && res.rev) {
        lastProgressKey = `${res.rev}|${arr.length}|${activeCustomPins().length}`;
      }
      updateMyPinsCounter();
      if (isAndroid && peerConfig.peerUrl) {
        setTimeout(() => runPeerSync(true), 150);
      }
    } catch (err) {
      console.error("保存本地进度文件失败:", err);
    } finally {
      savingProgress = false;
    }
  }

  let peerConfig = { peerUrl: "", autoSync: true };
  let peerConnected = false;
  let peerSyncing = false;

  function updatePeerUiState() {
    const btn = document.getElementById("peerSyncBtn");
    const tag = document.getElementById("peerStatusTag");
    if (btn && isAndroid) {
      btn.style.display = "inline-flex";
      const lbl = btn.querySelector(".btn-lbl") || btn;
      lbl.textContent = peerConnected ? "电脑已连" : "同步电脑";
      btn.style.color = peerConnected ? "var(--green)" : "";
    }
    const mNav = document.getElementById("mobileNavBar");
    const mSyncBtn = document.getElementById("mnavSync");
    const mIco = document.getElementById("mnavSyncIco");
    const mTxt = document.getElementById("mnavSyncTxt");
    if (mSyncBtn && mNav && isAndroid) {
      mSyncBtn.style.display = "flex";
      mNav.classList.add("has-peer");
      if (mIco) mIco.style.color = peerConnected ? "var(--green)" : "";
      if (mTxt) mTxt.textContent = peerConnected ? "电脑已连" : "同步电脑";
    }
    if (tag) {
      if (peerConnected) {
        tag.innerHTML = `<span class="st-dot ok"></span><span>已连接电脑 (${peerConfig.peerUrl}) · 双向实时同步中</span>`;
        tag.className = "sm-tag done";
      } else if (peerConfig.peerUrl) {
        tag.innerHTML = `<span class="st-dot wait"></span><span>等待电脑上线 (${peerConfig.peerUrl}) · 当前离线运行</span>`;
        tag.className = "sm-tag partial";
      } else {
        tag.innerHTML = `<span class="st-dot"></span><span>未连接（当前纯离线运行）</span>`;
        tag.className = "sm-tag";
      }
    }
  }

  async function runPeerSync(silent = true) {
    if (!peerConfig.peerUrl || peerSyncing) return null;
    peerSyncing = true;
    try {
      const r = await fetch("/api/peer/sync-progress", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ peerUrl: peerConfig.peerUrl }),
      });
      const res = await r.json();
      peerConnected = Boolean(res && res.connected);
      updatePeerUiState();
      if (res && res.ok && res.changed) {
        await loadProgress();
        renderCatalogSidebar();
        if (selectedId !== null && detailPopup.style.display === "flex") {
          const doneBtn = document.getElementById("dpDoneBtn");
          if (doneBtn) {
            const isDone = collected.has(selectedId);
            doneBtn.textContent = isDone ? "✓ 已完成该点位" : "✓ 完成该点位";
            doneBtn.className = "dp-done-btn" + (isDone ? " done" : "");
          }
        }
        needsRender = true;
      }
      if (!silent) {
        if (res && res.ok) alert(`同步成功！当前共同完成 ${res.count} 个点位。`);
        else alert("连接电脑失败：" + ((res && res.error) || "请确认同一 Wi-Fi 且电脑端已打开"));
      }
      return res;
    } catch (err) {
      peerConnected = false;
      updatePeerUiState();
      if (!silent) alert("同步失败：" + err.message);
      return null;
    } finally {
      peerSyncing = false;
    }
  }

  // 桌面端与手机副屏实时同步：每 2 秒轻量轮询 /api/progress，感知其它设备的勾选变动
  function startProgressSyncLoop() {
    setInterval(async () => {
      if (isAndroid || savingProgress || document.visibilityState === "hidden") return;
      try {
        const r = await fetch("/api/progress", { cache: "no-store" });
        const data = await r.json();
        const fileIds = Array.isArray(data.collectedIds) ? data.collectedIds : [];
        const filePins = Array.isArray(data.customPins) ? data.customPins : [];
        const activePinCnt = filePins.filter(p => p && !p.deleted).length;
        const key = `${data.rev || 0}|${data.updatedAt || ""}|${fileIds.length}|${activePinCnt}`;
        if (key === lastProgressKey) return;
        // 避免与刚完成的本地保存重复刷新
        if (data.rev && lastProgressKey.startsWith(`${data.rev}|`)) {
          lastProgressKey = key;
          return;
        }
        lastProgressKey = key;
        collected = new Set(fileIds);
        customPins = filePins;
        updateMyPinsCounter();
        renderCatalogSidebar();
        if (selectedId !== null && detailPopup.style.display === "flex") {
          const doneBtn = document.getElementById("dpDoneBtn");
          if (doneBtn) {
            const isDone = collected.has(selectedId);
            doneBtn.textContent = isDone ? "✓ 已完成该点位" : "✓ 完成该点位";
            doneBtn.className = "dp-done-btn" + (isDone ? " done" : "");
          }
        }
        needsRender = true;
      } catch {}
    }, 2000);
  }

  let isAndroid = false;

  let mapData = null;
  let saveReport = null;
  let categoryFloors = {};
  let activeSaveTab = "overview";
  let trophyGradeFilter = "all";
  let allLandmarks = [];
  let selectedCats = new Set(); // 当前侧边栏勾选的 catalogId
  const SELECTED_CATS_KEY = "gta6_selected_cats_v1";
  function saveSelectedCats() {
    try {
      safeSetStorage(SELECTED_CATS_KEY, JSON.stringify([...selectedCats]));
    } catch {}
  }
  window.addEventListener("pagehide", saveSelectedCats);
  window.addEventListener("beforeunload", saveSelectedCats);
  let searchHighlightIds = null; // 搜索后临时高亮的点位集合
  let statusFilter = "all"; // all | done | todo
  let condFilter = "all"; // all | night | day | limited | tool | phone | chapter
  let showMarkerNames = false;

  const COND_DEFS = [
    { key: "night", label: "夜间", re: /夜晚|夜间|晚上|半夜|午夜|凌晨|天黑|入夜|夜里|深夜|2[0-3]:\d\d|0[0-5]:\d\d/ },
    { key: "day", label: "白天", re: /白天|清晨|早晨|上午|中午|正午|下午|黄昏|傍晚|日出|日落/ },
    { key: "limited", label: "限时/仅一次", re: /随机触发|限时|错过|仅一次|一次性|只有一次/ },
    { key: "tool", label: "工具/密码", re: /钥匙克隆器|切割工具|撬锁|密码/ },
    { key: "phone", label: "手机/短信", re: /手机|短信|打电话|拨打/ },
    { key: "chapter", label: "章节限定", re: /第[一二三四五1-5]章/ },
  ];
  const COND_LABEL_MAP = Object.fromEntries(COND_DEFS.map(d => [d.key, d.label]));

  function detectLandmarkConds(lm) {
    const text = `${lm.name || ""} ${cleanHtml(lm.desc || "")}`;
    const tags = [];
    for (const d of COND_DEFS) {
      if (d.re.test(text)) tags.push(d.key);
    }
    return tags;
  }

  function resetCondFilter() {
    if (condFilter === "all") return;
    condFilter = "all";
    document.querySelectorAll("#condFilterBar .cond-chip").forEach(b => b.classList.remove("active"));
  }

  // ============ 轻量级撤销栈 (Ctrl+Z) ============
  const UNDO_MAX = 30;
  const undoStack = [];

  function updateUndoBtn() {
    const btn = document.getElementById("undoActionBtn");
    const lbl = document.getElementById("undoActionLbl");
    if (!btn) return;
    btn.disabled = undoStack.length === 0;
    if (lbl) lbl.textContent = undoStack.length ? `撤销 (${undoStack.length})` : "撤销";
    if (undoStack.length) {
      const top = undoStack[undoStack.length - 1];
      btn.title = `撤销：${top.label} (Ctrl+Z)`;
    } else {
      btn.title = "撤销最近操作 (Ctrl+Z)";
    }
  }

  function pushUndo(action) {
    if (!action) return;
    undoStack.push(action);
    if (undoStack.length > UNDO_MAX) undoStack.shift();
    updateUndoBtn();
  }

  function undoLastAction() {
    if (!undoStack.length) {
      showHotkeyToast("暂无可撤销的操作");
      return;
    }
    const act = undoStack.pop();
    updateUndoBtn();

    if (act.type === "toggle_lm") {
      if (act.prevDone) collected.add(act.id);
      else collected.delete(act.id);
      saveProgress();
      renderCatalogSidebar();
      if (typeof renderGuideSteps === "function" && activeGuide) renderGuideSteps();
      if (typeof renderSweepBar === "function") renderSweepBar();
      if (typeof renderMiniPrompter === "function") renderMiniPrompter();
      if (selectedId === act.id && isOverlayOpen(detailPopup)) {
        const lm = allLandmarks.find(x => x.id === act.id);
        if (lm) {
          const btn = document.getElementById("dpDoneBtn");
          if (btn) {
            btn.textContent = act.prevDone ? "✓ 已完成该点位" : "✓ 完成该点位";
            btn.className = "dp-done-btn" + (act.prevDone ? " done" : "");
          }
        }
      }
      needsRender = true;
      showHotkeyToast(`已撤销：${act.label}`);
      return;
    }

    if (act.type === "bulk_collected") {
      collected = new Set(act.prevIds);
      saveProgress();
      renderCatalogSidebar();
      if (typeof renderGuideSteps === "function" && activeGuide) renderGuideSteps();
      if (typeof renderSweepBar === "function") renderSweepBar();
      if (typeof renderMiniPrompter === "function") renderMiniPrompter();
      needsRender = true;
      showHotkeyToast(`已撤销：${act.label}`);
      return;
    }

    if (act.type === "pin_upsert") {
      const idx = customPins.findIndex(x => x.id === act.id);
      if (act.prevPin) {
        if (idx >= 0) customPins[idx] = { ...act.prevPin };
        else customPins.push({ ...act.prevPin });
      } else if (idx >= 0) {
        customPins[idx].deleted = true;
        customPins[idx].updatedAt = Date.now();
      }
      saveProgress();
      if (typeof renderMyPinsList === "function") renderMyPinsList();
      needsRender = true;
      showHotkeyToast(`已撤销：${act.label}`);
      return;
    }

    if (act.type === "pin_delete") {
      const target = customPins.find(x => x.id === act.id);
      if (target) {
        target.deleted = false;
        target.updatedAt = Date.now();
      } else if (act.prevPin) {
        customPins.push({ ...act.prevPin, deleted: false, updatedAt: Date.now() });
      }
      saveProgress();
      if (typeof renderMyPinsList === "function") renderMyPinsList();
      needsRender = true;
      showHotkeyToast(`已撤销：${act.label}`);
      return;
    }

    if (act.type === "cats_change") {
      selectedCats = new Set(act.prevCats);
      saveSelectedCats();
      renderCatalogSidebar();
      needsRender = true;
      showHotkeyToast(`已撤销：${act.label}`);
    }
  }
  let showAreas = true;
  let selectedId = null;
  let hoveredId = null;

  // 图标缓存 cid -> HTMLImageElement
  const iconImages = new Map();

  // Mercator 参数
  let bounds = [5120, 5120, 21504, 25600];
  let worldSize = 8388608, originX = 0, originY = 0;

  // 相机状态
  let camX = 15539, camY = 16014, camZoom = 0.08;
  let targetCam = null;

  // WebGL2 原版双通道渲染器状态
  const glCanvas = document.getElementById("glCanvas");
  const uiCanvas = document.getElementById("uiCanvas");
  const uiCtx = uiCanvas.getContext("2d");
  let gl = null;
  let geoProg = null, paintProg = null;
  let fbo = null, colorTex = null, depthTex = null, fboW = 0, fboH = 0;
  let z2Vao = null, z2VertCount = 0;
  let paletteArr = new Float32Array(108);
  let paletteOrigin = [13104, 15184];

  // z=6 原图高精度分块流式加载缓存
  const z6GpuCache = new Map(); // key -> { vao, vbo, count, bytes } (LRU 顺序)
  const z6Pending = new Set();
  let lastActiveZ6Keys = new Set(); // 当前视口 + 预加载区内的块，绝不淘汰以防抖动重拉
  let z6GpuTotalBytes = 0;
  let z6BlocksMeta = [];
  function isMobileGpuProfile() {
    return window.innerWidth <= 900 || /Android/i.test(navigator.userAgent || "");
  }
  function getZ6GpuBudget() {
    return isMobileGpuProfile()
      ? { maxBlocks: 24, maxBytes: 24 * 1024 * 1024 }
      : { maxBlocks: 48, maxBytes: 40 * 1024 * 1024 };
  }
  function disposeZ6Entry(entry) {
    if (!gl || !entry) return;
    try { if (entry.vbo) gl.deleteBuffer(entry.vbo); } catch {}
    try { if (entry.vao) gl.deleteVertexArray(entry.vao); } catch {}
  }
  function trimZ6GpuCache(keepKeys = null, maxCount = null, maxBytes = null) {
    const budget = getZ6GpuBudget();
    const limCount = maxCount === null ? budget.maxBlocks : maxCount;
    const limBytes = maxBytes === null ? budget.maxBytes : maxBytes;
    if (z6GpuCache.size <= limCount && z6GpuTotalBytes <= limBytes) return;
    for (const [k, entry] of z6GpuCache) {
      if (z6GpuCache.size <= limCount && z6GpuTotalBytes <= limBytes) break;
      if (keepKeys && keepKeys.has(k)) continue;
      z6GpuCache.delete(k);
      z6GpuTotalBytes = Math.max(0, z6GpuTotalBytes - (entry.bytes || 0));
      disposeZ6Entry(entry);
    }
  }
  let activeLodText = "概览 LOD2";

  let needsRender = true;

  // DOM
  const sidebar = document.getElementById("sidebar");
  const collapseBtn = document.getElementById("collapseBtn");
  const catalogScroll = document.getElementById("catalogScroll");
  const searchInput = document.getElementById("searchInput");
  const searchClear = document.getElementById("searchClear");
  const searchPopup = document.getElementById("searchPopup");
  const spList = document.getElementById("spList");
  const spCount = document.getElementById("spCount");
  const detailPopup = document.getElementById("detailPopup");
  const tooltip = document.getElementById("tooltip");
  const hud = document.getElementById("hud");
  const loading = document.getElementById("loading");

  function initMercator(b) {
    bounds = b;
    const [u, q, x, lt] = b;
    const st = x - u, _t = lt - q, rt = 1.4;
    worldSize = Math.pow(2, Math.ceil(Math.log2(Math.max(st, _t) * 360 / rt)));
    const halfRt = rt / 2;
    const ct = Math.asinh(Math.tan(halfRt * Math.PI / 180)) / (2 * Math.PI);
    originX = u + st / 2 + worldSize * halfRt / 360;
    originY = q + _t / 2 + worldSize * ct;
  }

  function lngLatToWorld(lng, lat) {
    return [
      originX + worldSize * (lng / 360),
      originY - worldSize * Math.asinh(Math.tan(lat * Math.PI / 180)) / (2 * Math.PI),
    ];
  }

  function worldToLngLat(wx, wy) {
    const lng = ((wx - originX) / worldSize) * 360;
    const lat = Math.atan(Math.sinh(((originY - wy) * 2 * Math.PI) / worldSize)) * (180 / Math.PI);
    return [lng, lat];
  }

  function worldToScreen(wx, wy) {
    const w = uiCanvas.clientWidth, h = uiCanvas.clientHeight;
    return [(wx - camX) * camZoom + w / 2, (wy - camY) * camZoom + h / 2];
  }

  function screenToWorld(sx, sy) {
    const w = uiCanvas.clientWidth, h = uiCanvas.clientHeight;
    return [(sx - w / 2) / camZoom + camX, (sy - h / 2) / camZoom + camY];
  }

  function compassDir(dx, dy) {
    if (Math.hypot(dx, dy) < 120) return "附近";
    const ang = ((Math.atan2(-dy, dx) * 180 / Math.PI) % 360 + 360) % 360;
    const dirs = ["正东", "东北", "正北", "西北", "正西", "西南", "正南", "东南"];
    return dirs[Math.floor((ang + 22.5) / 45) % 8] + "方向";
  }

  function getNearestAreas(wx, wy, topN = 3) {
    return mapData.areas
      .map(a => ({ name: a.name, dist: Math.hypot(wx - a.wx, wy - a.wy), dir: compassDir(wx - a.wx, wy - a.wy) }))
      .sort((a, b) => a.dist - b.dist)
      .slice(0, topN);
  }

  function cleanHtml(s) {
    if (!s) return "";
    const d = document.createElement("div");
    d.innerHTML = s.replace(/<br\s*\/?>/gi, "\n").replace(/<\/p>/gi, "\n");
    return (d.textContent || "").split("\n").map(t => t.trim()).filter(Boolean).join("\n");
  }

  // ============ 原版双通道 WebGL2 渲染器 ============
  function compileProgram(vsSrc, fsSrc) {
    const compile = (type, src) => {
      const sh = gl.createShader(type);
      gl.shaderSource(sh, src);
      gl.compileShader(sh);
      if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(sh));
      return sh;
    };
    const prog = gl.createProgram();
    gl.attachShader(prog, compile(gl.VERTEX_SHADER, vsSrc));
    gl.attachShader(prog, compile(gl.FRAGMENT_SHADER, fsSrc));
    gl.linkProgram(prog);
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(prog));
    return prog;
  }

  function createVaoFromBytes(uint8Bytes) {
    const vao = gl.createVertexArray();
    gl.bindVertexArray(vao);
    const vbo = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, vbo);
    gl.bufferData(gl.ARRAY_BUFFER, uint8Bytes, gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 16, 0);
    gl.enableVertexAttribArray(1);
    gl.vertexAttribPointer(1, 4, gl.UNSIGNED_BYTE, true, 16, 12);
    gl.bindVertexArray(null);
    return { vao, vbo };
  }

  function ensureFbo(w, h) {
    if (fbo && fboW === w && fboH === h) return;
    if (colorTex) gl.deleteTexture(colorTex);
    if (depthTex) gl.deleteTexture(depthTex);
    if (fbo) gl.deleteFramebuffer(fbo);
    fboW = w; fboH = h;

    const makeTex = (internalFmt) => {
      const t = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, t);
      gl.texStorage2D(gl.TEXTURE_2D, 1, internalFmt, w, h);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      return t;
    };
    colorTex = makeTex(gl.RGBA8);
    depthTex = makeTex(gl.DEPTH_COMPONENT24);
    fbo = gl.createFramebuffer();
    gl.bindFramebuffer(gl.FRAMEBUFFER, fbo);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, colorTex, 0);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.TEXTURE_2D, depthTex, 0);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
  }

  function initWebGL(meshBuffer) {
    gl = glCanvas.getContext("webgl2", { alpha: false, antialias: false, depth: true, stencil: false });
    if (!gl) { alert("请使用支持 WebGL2 的 Chrome / Edge 浏览器。"); return; }

    // Pass 1: 几何 + 深度写入 FBO（与原版 map-engine.js Ic.geo 一致）
    geoProg = compileProgram(
      `#version 300 es
      precision highp float;
      layout(location=0) in vec3 a_pos;
      layout(location=1) in vec4 a_color;
      uniform vec2 u_center;
      uniform vec2 u_scale;
      out vec4 surface;
      void main() {
        vec2 ndc = (a_pos.xy - u_center) * u_scale;
        gl_Position = vec4(ndc, -a_pos.z / 524288.0, 1.0);
        surface = a_color;
      }`,
      `#version 300 es
      precision highp float;
      in vec4 surface;
      out vec4 pixel;
      void main() { pixel = surface; }`
    );

    // Pass 2: 原版调色板梯度 + 建筑/道路/地形轮廓描边（与原版 Ic.paint 完全一致）
    paintProg = compileProgram(
      `#version 300 es
      precision highp float;
      void main() {
        vec2 uv = vec2(gl_VertexID & 1, gl_VertexID >> 1);
        gl_Position = vec4(uv * 2.0 - 1.0, 0.0, 1.0);
      }`,
      `#version 300 es
      precision highp float;
      uniform highp sampler2D surfaces;
      uniform highp sampler2D heights;
      uniform vec3 palette[36];
      uniform vec3 local;
      out vec4 result;
      const ivec2 dx = ivec2(1, 0), dy = ivec2(0, 1);

      float border(ivec2 p, vec4 surface, float z) {
        vec4 other = texelFetch(surfaces, p, 0) * 255.0;
        if (surface.a < 4.5 && other.a < 4.5) return 0.0;
        if (abs(z - texelFetch(heights, p, 0).r) > 922.0 / 1048576.0) return 18.0;
        if (abs(other.a - surface.a) > 0.5) return min(other.a, surface.a) < 47.5 ? 9.0 : 5.0;
        return surface.a > 207.5 ? min(abs(other.r - surface.r), 15.0) : 0.0;
      }

      void main() {
        ivec2 p = ivec2(gl_FragCoord.xy);
        vec4 s = texelFetch(surfaces, p, 0) * 255.0;
        vec3 rgb = s.rgb;
        if (s.a < 47.5) {
          int band = s.a < 4.5 ? 0 : (s.a < 17.5 ? 1 : (s.a < 18.5 ? 2 : 3));
          float t = min(8.0, length(local.xy + gl_FragCoord.xy * local.z) * 0.001);
          int k = min(7, int(t));
          int idx = band * 9 + k;
          rgb = mix(palette[idx], palette[idx + 1], t - float(k));
        }
        float z = texelFetch(heights, p, 0).r;
        float line = max(
          max(border(p - dx, s, z), border(p + dx, s, z)),
          max(border(p - dy, s, z), border(p + dy, s, z))
        );
        result = vec4((rgb - line) / 255.0, 1.0);
      }`
    );

    const dv = new DataView(meshBuffer);
    z2VertCount = dv.getUint32(4, true);
    paletteOrigin = [dv.getFloat32(8, true), dv.getFloat32(12, true)];
    const palBytes = new Uint8Array(meshBuffer, 16, 108);
    for (let i = 0; i < 108; i++) paletteArr[i] = palBytes[i];

    z2Vao = createVaoFromBytes(new Uint8Array(meshBuffer, 124)).vao;

    gl.disable(gl.BLEND);
    gl.disable(gl.DITHER);
    gl.depthFunc(gl.LEQUAL);

    gl.useProgram(paintProg);
    gl.uniform1i(gl.getUniformLocation(paintProg, "surfaces"), 0);
    gl.uniform1i(gl.getUniformLocation(paintProg, "heights"), 1);
    gl.uniform3fv(gl.getUniformLocation(paintProg, "palette"), paletteArr);
  }

  const Z6_MAX_CONCURRENCY = 2;
  let z6InFlight = 0;
  const z6Queue = []; // [{ key, hi }]
  const z6Queued = new Set();

  function requestZ6Block(key, highPriority = false) {
    if (z6GpuCache.has(key) || z6Pending.has(key)) return;
    if (z6Queued.has(key)) {
      if (highPriority) {
        const idx = z6Queue.findIndex(item => item.key === key);
        if (idx > 0) {
          const [it] = z6Queue.splice(idx, 1);
          it.hi = true;
          z6Queue.unshift(it);
        }
      }
      return;
    }
    z6Queued.add(key);
    if (highPriority) z6Queue.unshift({ key, hi: true });
    else z6Queue.push({ key, hi: false });
  }

  function pumpZ6Queue() {
    while (z6InFlight < Z6_MAX_CONCURRENCY && z6Queue.length > 0) {
      const next = z6Queue.shift();
      const key = next.key;
      z6Queued.delete(key);
      if (z6GpuCache.has(key) || z6Pending.has(key)) continue;
      if (!lastActiveZ6Keys.has(key)) continue; // 视野已离开，取消无效下载
      z6Pending.add(key);
      z6InFlight++;
      fetch(`/api/block/${key}`)
        .then(r => r.ok ? r.arrayBuffer() : null)
        .then(buf => {
          if (!buf || !gl || !lastActiveZ6Keys.has(key)) return;
          const count = new DataView(buf).getUint32(0, true);
          const vertBytes = new Uint8Array(buf, 4);
          const byteLen = vertBytes.byteLength;
          const { vao, vbo } = createVaoFromBytes(vertBytes);
          z6GpuCache.set(key, { vao, vbo, count, bytes: byteLen });
          z6GpuTotalBytes += byteLen;
          trimZ6GpuCache(lastActiveZ6Keys);
          needsRender = true;
        })
        .catch(() => {})
        .finally(() => {
          z6Pending.delete(key);
          z6InFlight--;
          pumpZ6Queue();
        });
    }
  }

  function getVisibleLandmarks() {
    const list = [];
    const useSearch = searchHighlightIds !== null;
    for (const lm of allLandmarks) {
      if (useSearch) {
        if (!searchHighlightIds.has(lm.id)) continue;
      } else {
        if (!selectedCats.has(lm.cid)) continue;
      }
      const isDone = collected.has(lm.id);
      if (statusFilter === "done" && !isDone) continue;
      if (statusFilter === "todo" && isDone) continue;
      if (condFilter !== "all" && !(lm._conds && lm._conds.includes(condFilter))) continue;
      list.push(lm);
    }
    return list;
  }

  // ============ 完成点位轻微按键音效（零依赖 Web Audio 合成） ============
  let _sfxCtx = null;
  let sfxEnabled = safeGetStorage("gta6_sfx_v1", "1") !== "0";
  function renderSfxToggle() {
    const btn = document.getElementById("sfxToggleBtn");
    if (!btn) return;
    btn.classList.toggle("muted", !sfxEnabled);
    btn.title = sfxEnabled ? "按键音效已开启（点击静音）" : "按键音效已静音（点击开启）";
    btn.innerHTML = sfxEnabled
      ? `<svg class="ui-ico sm" viewBox="0 0 24 24"><path d="M11 5L6 9H2v6h4l5 4V5z"/><path d="M15.54 8.46a5 5 0 0 1 0 7.07"/><path d="M19.07 4.93a10 10 0 0 1 0 14.14"/></svg>音效`
      : `<svg class="ui-ico sm" viewBox="0 0 24 24"><path d="M11 5L6 9H2v6h4l5 4V5z"/><line x1="23" y1="9" x2="17" y2="15"/><line x1="17" y1="9" x2="23" y2="15"/></svg>静音`;
  }
  function playCheckSound() {
    if (!sfxEnabled) return;
    try {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return;
      if (!_sfxCtx) _sfxCtx = new AC();
      if (_sfxCtx.state === "suspended") _sfxCtx.resume().catch(() => {});
      const now = _sfxCtx.currentTime;
      const osc = _sfxCtx.createOscillator();
      const gain = _sfxCtx.createGain();
      osc.type = "triangle";
      osc.frequency.setValueAtTime(420, now);
      osc.frequency.exponentialRampToValueAtTime(310, now + 0.045);
      gain.gain.setValueAtTime(0.001, now);
      gain.gain.linearRampToValueAtTime(0.038, now + 0.006);
      gain.gain.exponentialRampToValueAtTime(0.0008, now + 0.065);
      osc.connect(gain); gain.connect(_sfxCtx.destination);
      osc.start(now); osc.stop(now + 0.07);
    } catch {}
  }

  // 无实景截图的常规服务/餐饮/交通/商店分类（点击时直接跳过在线请求）
  const NO_MEDIA_CAT_IDS = new Set([
    10290, // ATM
    10324, 10325, 10326, 10327, 10328, 10329, 10330, 10331, 10332, // 载具与服务（含公交/火车站）
    10333, 10334, 10335, 10336, // 武装国度
    10337, 10338, 10339, 10340, 10341, 10342, 10343, 10344, 10345, // 服装与门店
    10346, 10347, 10348, 10349, 10350, 10351, // 餐饮（含便利店/快餐/餐厅/酒吧）
  ]);

  // 手机竖屏底部导航栏激活态同步
  function syncMobileNavActive() {
    const smEl = document.getElementById("saveModal");
    const cpEl = document.getElementById("compendiumModal");
    const prEl = document.getElementById("peerModal");
    const smOpen = smEl && smEl.style.display === "flex" && !smEl.classList.contains("is-closing");
    const cpOpen = cpEl && cpEl.style.display === "flex" && !cpEl.classList.contains("is-closing");
    const prOpen = prEl && prEl.style.display === "flex" && !prEl.classList.contains("is-closing");
    const gdOpen = guideDrawer && guideDrawer.classList.contains("open") && !guideDrawer.classList.contains("is-closing");
    const bSave = document.getElementById("mnavSave");
    const bComp = document.getElementById("mnavComp");
    const bGuide = document.getElementById("mnavGuide");
    const bSync = document.getElementById("mnavSync");
    if (bSave) bSave.classList.toggle("active", !!smOpen);
    if (bComp) bComp.classList.toggle("active", !!cpOpen);
    if (bGuide) bGuide.classList.toggle("active", !!gdOpen);
    if (bSync) bSync.classList.toggle("active", !!prOpen);
  }

  // ============ 通用丝滑进出场动画辅助与地图落点脉冲波纹 ============
  const _closeTimers = new WeakMap();
  let _cpReleaseTimer = null;
  function openAnimated(el, displayVal = "flex") {
    if (!el) return;
    if (el.id === "compendiumModal" && _cpReleaseTimer) {
      clearTimeout(_cpReleaseTimer);
      _cpReleaseTimer = null;
    }
    const prev = _closeTimers.get(el);
    if (prev) { clearTimeout(prev); _closeTimers.delete(el); }
    const alreadyOpen = el.style.display === displayVal && !el.classList.contains("is-closing");
    el.classList.remove("is-closing");
    el.style.display = displayVal;
    if (!alreadyOpen) {
      el.classList.remove("is-entering");
      void el.offsetWidth;
      el.classList.add("is-entering");
      setTimeout(() => el.classList.remove("is-entering"), 260);
    }
    if (el.id === "saveModal" || el.id === "compendiumModal" || el.id === "peerModal") syncMobileNavActive();
  }
  function closeAnimated(el, onClosed = null) {
    if (!el || el.style.display === "none") {
      if (onClosed) onClosed();
      return;
    }
    const prev = _closeTimers.get(el);
    if (prev) clearTimeout(prev);
    el.classList.remove("is-entering");
    el.classList.add("is-closing");
    if (el.id === "saveModal" || el.id === "compendiumModal" || el.id === "peerModal") syncMobileNavActive();
    const tid = setTimeout(() => {
      el.classList.remove("is-closing");
      el.style.display = "none";
      _closeTimers.delete(el);
      if (el.id === "saveModal" || el.id === "compendiumModal" || el.id === "peerModal") syncMobileNavActive();
      if (el.id === "compendiumModal") {
        const cpb = document.getElementById("cpBody");
        if (cpb) cpb.innerHTML = "";
        if (_cpReleaseTimer) clearTimeout(_cpReleaseTimer);
        // 关闭图鉴 30 秒后若未重新打开，释放 compendiumData 大对象供 GC 回收
        _cpReleaseTimer = setTimeout(() => {
          compendiumData = null;
          _cpReleaseTimer = null;
        }, 30000);
      } else if (el.id === "saveModal") {
        const smb = document.getElementById("smBody");
        if (smb) smb.innerHTML = "";
      }
      if (onClosed) onClosed();
    }, 165);
    _closeTimers.set(el, tid);
  }
  function flashSubView(el) {
    if (!el) return;
    el.classList.remove("view-anim");
    void el.offsetWidth;
    el.classList.add("view-anim");
  }

  let mapPulse = null; // { wx, wy, startMs }
  function triggerMapPulse(wx, wy) {
    if (!isFinite(wx) || !isFinite(wy)) return;
    mapPulse = { wx, wy, startMs: performance.now() };
    needsRender = true;
  }
  function drawMapPulse(w, h) {
    if (!mapPulse) return;
    const elapsed = performance.now() - mapPulse.startMs;
    if (elapsed >= 1850) {
      mapPulse = null;
      return;
    }
    const [sx, sy] = worldToScreen(mapPulse.wx, mapPulse.wy);
    if (sx >= -80 && sx <= w + 80 && sy >= -80 && sy <= h + 80) {
      uiCtx.save();
      for (let ring = 0; ring < 2; ring++) {
        const localT = (elapsed - ring * 340) / 1400;
        if (localT <= 0 || localT >= 1) continue;
        const ease = 1 - Math.pow(1 - localT, 2.4);
        const radius = 14 + ease * 38;
        const alpha = (1 - localT) * 0.72;
        uiCtx.beginPath();
        uiCtx.arc(sx, sy, radius, 0, Math.PI * 2);
        uiCtx.lineWidth = 2.4 - ease * 1.1;
        uiCtx.strokeStyle = `rgba(240, 192, 90, ${alpha.toFixed(3)})`;
        uiCtx.stroke();
      }
      uiCtx.restore();
    }
    needsRender = true;
  }

  function renderFrame() {
    requestAnimationFrame(renderFrame);

    if (mapPulse) needsRender = true;

    if (targetCam) {
      const k = 0.24;
      camX += (targetCam.x - camX) * k;
      camY += (targetCam.y - camY) * k;
      camZoom += (targetCam.zoom - camZoom) * k;
      needsRender = true;
      if (Math.abs(targetCam.x - camX) < 0.4 && Math.abs(targetCam.y - camY) < 0.4 && Math.abs(targetCam.zoom - camZoom) / camZoom < 0.003) {
        camX = targetCam.x; camY = targetCam.y; camZoom = targetCam.zoom;
        targetCam = null;
      }
    }

    const dpr = window.devicePixelRatio || 1;
    const glDpr = Math.min(dpr, 2);
    const w = uiCanvas.clientWidth, h = uiCanvas.clientHeight;
    const pw = Math.max(1, Math.round(w * dpr)), ph = Math.max(1, Math.round(h * dpr));
    const glW = Math.max(1, Math.round(w * glDpr)), glH = Math.max(1, Math.round(h * glDpr));
    if (glCanvas.width !== glW || glCanvas.height !== glH || uiCanvas.width !== pw || uiCanvas.height !== ph) {
      glCanvas.width = glW; glCanvas.height = glH;
      uiCanvas.width = pw; uiCanvas.height = ph;
      needsRender = true;
    }

    if (!needsRender) return;
    needsRender = false;

    // 1. 原版双通道 WebGL2 渲染（仅底图限制 DPR≤2，覆盖层地名图标维持原生清晰度）
    if (gl && z2Vao) {
      ensureFbo(glW, glH);
      const [wxMin, wyMin] = screenToWorld(0, 0);
      const [wxMax, wyMax] = screenToWorld(w, h);

      // 切入阈值 0.15：大视野/全岛保留 LOD2 概览，避免白拉 70+ 高精块推高 WebView2 峰值内存
      let useZ6 = false;
      const visibleZ6 = [];
      const activeKeys = new Set();
      const wantZ6 = camZoom >= 0.15 && z6BlocksMeta.length > 0;
      if (wantZ6) {
        const padX = (wxMax - wxMin) * 0.15;
        const padY = (wyMax - wyMin) * 0.15;
        let allReady = true;
        const padCandidates = [];
        for (const b of z6BlocksMeta) {
          const inView = !(b.x1 < wxMin || b.x0 > wxMax || b.y1 < wyMin || b.y0 > wyMax);
          if (inView) {
            activeKeys.add(b.key);
            const gpu = z6GpuCache.get(b.key);
            if (gpu) {
              z6GpuCache.delete(b.key);
              z6GpuCache.set(b.key, gpu);
              visibleZ6.push(gpu);
            } else { allReady = false; requestZ6Block(b.key, true); }
          } else if (!(b.x1 < wxMin - padX || b.x0 > wxMax + padX || b.y1 < wyMin - padY || b.y0 > wyMax + padY)) {
            activeKeys.add(b.key);
            const gpuPad = z6GpuCache.get(b.key);
            if (gpuPad) {
              z6GpuCache.delete(b.key);
              z6GpuCache.set(b.key, gpuPad);
            } else {
              padCandidates.push(b.key);
            }
          }
        }
        // 仅在视野块数适中时预加载周边块，防止拉远时一次性拉取过多高精块
        if (visibleZ6.length <= 16) {
          for (const pk of padCandidates) requestZ6Block(pk, false);
        }
        if (visibleZ6.length > 0 && allReady) useZ6 = true;
        lastActiveZ6Keys = activeKeys;
        pumpZ6Queue();
        trimZ6GpuCache(activeKeys);
      } else {
        lastActiveZ6Keys = activeKeys;
        const idleBytes = (isMobileGpuProfile() ? 8 : 16) * 1024 * 1024;
        trimZ6GpuCache(null, 16, idleBytes);
      }
      activeLodText = useZ6 ? `原图最高精度 LOD6 (${visibleZ6.length}块)` : "矢量概览 LOD2";

      // Pass 1 -> FBO
      gl.bindFramebuffer(gl.FRAMEBUFFER, fbo);
      gl.viewport(0, 0, glW, glH);
      gl.enable(gl.DEPTH_TEST);
      gl.clearColor(0, 0, 0, 4 / 255);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);

      gl.useProgram(geoProg);
      gl.uniform2f(gl.getUniformLocation(geoProg, "u_center"), camX, camY);
      gl.uniform2f(gl.getUniformLocation(geoProg, "u_scale"), (2 * camZoom) / w, (-2 * camZoom) / h);

      if (useZ6) {
        for (const blk of visibleZ6) {
          gl.bindVertexArray(blk.vao);
          gl.drawArrays(gl.TRIANGLES, 0, blk.count);
        }
      } else {
        gl.bindVertexArray(z2Vao);
        gl.drawArrays(gl.TRIANGLES, 0, z2VertCount);
      }
      gl.bindVertexArray(null);

      // Pass 2 -> 屏幕（原版调色板 + 描边轮廓）
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.viewport(0, 0, glW, glH);
      gl.disable(gl.DEPTH_TEST);
      gl.useProgram(paintProg);
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, colorTex);
      gl.activeTexture(gl.TEXTURE1);
      gl.bindTexture(gl.TEXTURE_2D, depthTex);
      // gl_FragCoord.x = 0 -> wxMin, gl_FragCoord.y = 0 (底部) -> wyMax
      const worldPerPhysPx = 1.0 / (camZoom * glDpr);
      gl.uniform3f(
        gl.getUniformLocation(paintProg, "local"),
        wxMin - paletteOrigin[0],
        paletteOrigin[1] - wyMax,
        worldPerPhysPx
      );
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    }

    // 2. 2D 叠加层：区域地名 + 原版分类图标标点
    uiCtx.save();
    uiCtx.scale(dpr, dpr);
    uiCtx.clearRect(0, 0, w, h);

    if (showAreas && mapData) {
      uiCtx.textAlign = "center";
      uiCtx.textBaseline = "middle";
      const fs = Math.max(13, Math.min(22, 13 + camZoom * 16));
      uiCtx.font = `700 ${fs.toFixed(0)}px "Microsoft YaHei", sans-serif`;
      uiCtx.lineWidth = 4;
      uiCtx.strokeStyle = "#0F0B09";
      uiCtx.fillStyle = "#E2FFB6";
      for (const a of mapData.areas) {
        const [sx, sy] = worldToScreen(a.wx, a.wy);
        if (sx < -120 || sx > w + 120 || sy < -40 || sy > h + 40) continue;
        uiCtx.strokeText(a.name, sx, sy);
        uiCtx.fillText(a.name, sx, sy);
      }
    }

    const visList = getVisibleLandmarks();
    let selectedObj = null;
    for (const lm of visList) {
      if (lm.id === selectedId) { selectedObj = lm; continue; }
      drawMarker(lm, false);
    }
    if (!selectedObj && selectedId !== null) {
      selectedObj = allLandmarks.find(l => l.id === selectedId);
    }
    if (selectedObj) drawMarker(selectedObj, true);

    drawGuideOverlay(w, h);
    drawSweepOverlay(w, h);
    drawCustomPins(w, h);
    drawMapPulse(w, h);

    uiCtx.restore();
    hud.textContent = `${activeLodText} | 显示 ${visList.length} 点`;
  }

  // 页面退到后台时主动释放闲置高精矢量块显存
  document.addEventListener("visibilitychange", () => {
    if (document.hidden && typeof trimZ6GpuCache === "function") {
      trimZ6GpuCache(lastActiveZ6Keys, 24, 24 * 1024 * 1024);
    }
  });

  let guidesCatalog = [];
  let activeGuide = null;
  let activeGuideStepIdx = 0;
  let guideScreenNodes = []; // [{idx, sx, sy, step}]
  const GUIDE_DONE_KEY = "gta6_guide_done_v1";
  let guideDoneMap = (() => {
    try { return JSON.parse(safeGetStorage(GUIDE_DONE_KEY, "{}") || "{}") || {}; } catch { return {}; }
  })();
  function saveGuideDone() {
    safeSetStorage(GUIDE_DONE_KEY, JSON.stringify(guideDoneMap));
  }
  function isGuideStepDone(gid, order) {
    return !!(guideDoneMap[gid] && guideDoneMap[gid][order]);
  }
  function toggleGuideStepDone(gid, order) {
    if (!guideDoneMap[gid]) guideDoneMap[gid] = {};
    guideDoneMap[gid][order] = !guideDoneMap[gid][order];
    saveGuideDone();
  }

  function getGuideStepWorldPos(step, idx, allSteps) {
    if (step.wx === undefined || step.wy === undefined) {
      if (step.x == null || step.y == null) return null;
      const [wx, wy] = lngLatToWorld(step.x, step.y);
      step.wx = wx; step.wy = wy;
    }
    return [step.wx, step.wy];
  }

  function drawGuideOverlay(w, h) {
    guideScreenNodes = [];
    if (!activeGuide || !Array.isArray(activeGuide.steps) || !activeGuide.steps.length) return;
    const steps = activeGuide.steps;
    const pts = [];
    const sameCoordCount = new Map();
    for (let i = 0; i < steps.length; i++) {
      const wp = getGuideStepWorldPos(steps[i], i, steps);
      if (!wp) { pts.push(null); continue; }
      const [sx0, sy0] = worldToScreen(wp[0], wp[1]);
      const coordKey = `${steps[i].landmarkId || ""}_${Math.round(wp[0])}_${Math.round(wp[1])}`;
      const dupIdx = sameCoordCount.get(coordKey) || 0;
      sameCoordCount.set(coordKey, dupIdx + 1);
      // 同一地点重复经过（如步骤2与步骤7）做轻微错开，确保两个编号都清晰可见且可点击
      const sx = sx0 + (dupIdx > 0 ? dupIdx * 24 : 0);
      const sy = sy0 - (dupIdx > 0 ? dupIdx * 16 : 0);
      pts.push({ idx: i, sx, sy, step: steps[i] });
    }

    // 1. 仅当攻略为「有先后顺序的路线」(ordered !== false) 时绘制步骤间带方向箭头的路径连线；自由顺序收集类攻略只标地点不画连线
    if (activeGuide.ordered !== false) {
      let prevMain = null;
      for (let i = 0; i < pts.length; i++) {
        const cur = pts[i];
        if (!cur) continue;
        if (prevMain) {
          const isOpt = !!cur.step.optional;
          uiCtx.save();
          uiCtx.lineCap = "round";
          uiCtx.lineJoin = "round";
          // 深色外描边，保证在亮色道路和暗色地形上都清晰可见
          uiCtx.beginPath();
          uiCtx.moveTo(prevMain.sx, prevMain.sy);
          uiCtx.lineTo(cur.sx, cur.sy);
          uiCtx.setLineDash(isOpt ? [6, 6] : [10, 7]);
          uiCtx.lineWidth = 5.5;
          uiCtx.strokeStyle = "rgba(12, 14, 18, 0.85)";
          uiCtx.stroke();
          // 金色（主流程）/ 紫色（可选彩蛋）路径主线
          uiCtx.lineWidth = 2.8;
          uiCtx.strokeStyle = isOpt ? "#a58bff" : "#f0c05a";
          uiCtx.stroke();
          uiCtx.setLineDash([]);

          // 在线段中点绘制方向箭头
          const dx = cur.sx - prevMain.sx, dy = cur.sy - prevMain.sy;
          const dist = Math.hypot(dx, dy);
          if (dist > 34) {
            const mx = (prevMain.sx + cur.sx) / 2;
            const my = (prevMain.sy + cur.sy) / 2;
            const ang = Math.atan2(dy, dx);
            const al = 9;
            uiCtx.beginPath();
            uiCtx.moveTo(mx + Math.cos(ang) * 5, my + Math.sin(ang) * 5);
            uiCtx.lineTo(mx - Math.cos(ang - 0.55) * al, my - Math.sin(ang - 0.55) * al);
            uiCtx.lineTo(mx - Math.cos(ang + 0.55) * al, my - Math.sin(ang + 0.55) * al);
            uiCtx.closePath();
            uiCtx.fillStyle = isOpt ? "#b8a3ff" : "#ffd875";
            uiCtx.strokeStyle = "#12141a";
            uiCtx.lineWidth = 1.6;
            uiCtx.fill();
            uiCtx.stroke();
          }
          uiCtx.restore();
        }
        // 可选彩蛋分支不打断主干顺序连接
        if (!cur.step.optional) prevMain = cur;
      }
    }

    // 2. 绘制编号步骤圆点徽章
    for (const p of pts) {
      if (!p) continue;
      guideScreenNodes.push(p);
      if (p.sx < -40 || p.sx > w + 40 || p.sy < -40 || p.sy > h + 40) continue;
      const isCur = p.idx === activeGuideStepIdx;
      const isDone = isGuideStepDone(activeGuide.id, p.step.order);
      const isOpt = !!p.step.optional;
      const r = isCur ? 15 : 12.5;

      uiCtx.save();
      if (isCur) {
        uiCtx.beginPath();
        uiCtx.arc(p.sx, p.sy, r + 7, 0, Math.PI * 2);
        uiCtx.fillStyle = "rgba(240, 192, 90, 0.28)";
        uiCtx.fill();
        uiCtx.lineWidth = 2;
        uiCtx.strokeStyle = "#ffd875";
        uiCtx.stroke();
      }
      uiCtx.beginPath();
      uiCtx.arc(p.sx, p.sy, r, 0, Math.PI * 2);
      uiCtx.fillStyle = isDone ? "#46c97b" : (isOpt ? "#8f7ae6" : "#f0c05a");
      uiCtx.fill();
      uiCtx.lineWidth = 2.4;
      uiCtx.strokeStyle = isCur ? "#ffffff" : "#14161a";
      uiCtx.stroke();

      uiCtx.font = `800 ${isCur ? 13 : 11.5}px "Segoe UI", "Microsoft YaHei", sans-serif`;
      uiCtx.textAlign = "center";
      uiCtx.textBaseline = "middle";
      uiCtx.fillStyle = (isOpt && !isDone) ? "#ffffff" : "#12141a";
      uiCtx.fillText(String(p.step.order), p.sx, p.sy + 0.5);

      // 选中步骤在下方显示简短标题标签
      if (isCur) {
        const tag = `步骤 ${p.step.order}: ${p.step.landmarkName || p.step.title}`;
        uiCtx.font = `700 12px "Microsoft YaHei", sans-serif`;
        const tw = uiCtx.measureText(tag).width;
        const bx = p.sx - tw / 2 - 8, by = p.sy + r + 5;
        uiCtx.fillStyle = "rgba(16, 18, 24, 0.92)";
        uiCtx.strokeStyle = "rgba(240, 192, 90, 0.7)";
        uiCtx.lineWidth = 1.2;
        uiCtx.fillRect(bx, by, tw + 16, 22);
        uiCtx.strokeRect(bx, by, tw + 16, 22);
        uiCtx.fillStyle = "#ffe394";
        uiCtx.textBaseline = "top";
        uiCtx.fillText(tag, p.sx, by + 4);
      }
      uiCtx.restore();
    }
  }

  function pickGuideStep(sx, sy, radius = 20) {
    if (!activeGuide || !guideScreenNodes.length) return -1;
    let best = -1, bestD = radius;
    for (const n of guideScreenNodes) {
      const d = Math.hypot(n.sx - sx, n.sy - sy);
      if (d <= bestD) { bestD = d; best = n.idx; }
    }
    return best;
  }

  function drawMarker(lm, isSelected) {
    const w = uiCanvas.clientWidth, h = uiCanvas.clientHeight;
    const [sx, sy] = worldToScreen(lm.wx, lm.wy);
    if (sx < -30 || sx > w + 30 || sy < -30 || sy > h + 30) return;

    const isDone = collected.has(lm.id);
    const isHover = lm.id === hoveredId;
    const icon = iconImages.get(lm.cid);
    const size = isSelected ? 30 : (isHover ? 28 : 24);

    if (isSelected) {
      uiCtx.beginPath();
      uiCtx.arc(sx, sy, 22, 0, Math.PI * 2);
      uiCtx.fillStyle = "rgba(240, 192, 90, 0.25)";
      uiCtx.fill();
      uiCtx.lineWidth = 2.5;
      uiCtx.strokeStyle = "#f0c05a";
      uiCtx.stroke();
    }

    uiCtx.save();
    if (isDone && !isSelected) uiCtx.globalAlpha = 0.42;
    if (icon && icon.complete && icon.naturalWidth > 0) {
      uiCtx.drawImage(icon, sx - size / 2, sy - size / 2, size, size);
    } else {
      uiCtx.beginPath();
      uiCtx.arc(sx, sy, size / 3, 0, Math.PI * 2);
      uiCtx.fillStyle = isSelected ? "#f0c05a" : "#ff5252";
      uiCtx.fill();
      uiCtx.lineWidth = 2;
      uiCtx.strokeStyle = "#fff";
      uiCtx.stroke();
    }
    uiCtx.restore();

    if (showMarkerNames || isSelected || (searchHighlightIds && searchHighlightIds.size <= 20)) {
      uiCtx.font = `${isSelected ? "700" : "600"} 12px "Microsoft YaHei", sans-serif`;
      uiCtx.textAlign = "center";
      uiCtx.textBaseline = "top";
      const tw = uiCtx.measureText(lm.name).width;
      const bx = sx - tw / 2 - 6, by = sy + size / 2 + 3;
      uiCtx.fillStyle = "rgba(15, 11, 9, 0.88)";
      uiCtx.fillRect(bx, by, tw + 12, 19);
      uiCtx.strokeStyle = isSelected ? "#f0c05a" : "#292614";
      uiCtx.lineWidth = 1.2;
      uiCtx.strokeRect(bx, by, tw + 12, 19);
      uiCtx.fillStyle = isSelected ? "#ffe399" : "#F3FFE1";
      uiCtx.fillText(lm.name, sx, by + 3);
    }
  }

