  // ============ 独立全量图鉴弹窗（载具 / 武器 / 动物 / 服装） ============
  const compendiumModal = document.getElementById("compendiumModal");
  let compendiumData = null;
  let cpActiveTab = "vehicles";
  let cpStateFilter = "all";
  let cpCatFilter = "all";
  let cpWdrChar = "all"; // "all" | "L" | "J"
  let cpWdrTier = "normal"; // "normal" | "all"
  let cpLimit = 120;

  document.getElementById("cpClose").onclick = () => { closeAnimated(compendiumModal); };
  compendiumModal.onclick = (e) => { if (e.target === compendiumModal) closeAnimated(compendiumModal); };
  document.getElementById("compendiumBtn").onclick = () => openCompendiumModal("vehicles");

  function garmentSilhouetteSvg(rawCat) {
    const p = {
      tops: `<path d="M9 4l3 2 3-2 5 3-2 4-3-1.5V20H9V9.5L6 11 4 7l5-3z"/>`,
      bottoms: `<path d="M7 4h10l1.5 16h-4.5l-2-9-2 9H5.5L7 4z"/>`,
      shoes: `<path d="M4 16v-3c0-2 2-5 3.5-6l2 2c1.5 1.2 3.5 1.8 6.5 2 2.2.2 4 1.5 4 3.5V16H4z"/><path d="M4 16h16v2H4z"/>`,
      hats: `<path d="M5 14a7 7 0 0 1 14 0"/><path d="M2 14h20v2.5a1.5 1.5 0 0 1-1.5 1.5h-17A1.5 1.5 0 0 1 2 16.5V14z"/>`,
      glasses: `<rect x="2" y="9" width="8" height="6" rx="2"/><rect x="14" y="9" width="8" height="6" rx="2"/><path d="M10 11.5h4"/>`,
      jewellery: `<circle cx="12" cy="12" r="5"/><path d="M9.5 7l.5-4h4l.5 4M9.5 17l.5 4h4l.5-4M12 10v2.5l1.5 1"/>`,
      piercings: `<circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="2"/>`,
      bags: `<rect x="5" y="8" width="14" height="12" rx="2"/><path d="M9 8V6a3 3 0 0 1 6 0v2"/>`,
      underwear: `<path d="M4 7h16v4l-5 8h-6l-5-8V7z"/>`,
    };
    return `<svg class="ui-ico lg" viewBox="0 0 24 24">${p[rawCat] || p.tops}</svg>`;
  }

  async function openCompendiumModal(tab = "vehicles") {
    cpActiveTab = tab;
    cpStateFilter = "all";
    cpCatFilter = "all";
    cpLimit = 120;
    document.getElementById("cpSearchInput").value = "";
    openAnimated(compendiumModal, "flex");
    document.getElementById("cpBody").innerHTML = "<div style='color:#9aa0ae;padding:24px;text-align:center;'>正在加载全量图鉴...</div>";
    try {
      const r = await fetch("/api/compendium", { cache: "no-store" });
      compendiumData = await r.json();
      if (!compendiumData || !compendiumData.ok) throw new Error((compendiumData && compendiumData.error) || "加载失败");
      const s = compendiumData.summary || {};
      const setTabLbl = (id, txt) => { const el = document.getElementById(id); if (!el) return; (el.querySelector(".btn-lbl") || el).textContent = txt; };
      setTabLbl("cpTabVeh", `载具 (${(s.vehicles && s.vehicles.discovered) || 0}/${(s.vehicles && s.vehicles.total) || 0})`);
      setTabLbl("cpTabWpn", `武器 (${(s.weapons && s.weapons.discovered) || 0}/${(s.weapons && s.weapons.total) || 0})`);
      setTabLbl("cpTabAni", `动物 (${(s.animals && s.animals.discovered) || 0}/${(s.animals && s.animals.total) || 0})`);
      setTabLbl("cpTabWdr", `服装 (${(s.wardrobe && s.wardrobe.normalDiscovered) || 0}/${(s.wardrobe && s.wardrobe.normalTotal) || 0})`);
      const sv = compendiumData.save || {};
      document.getElementById("cpSub").textContent = sv.hasSave
        ? `已同步 ${(sv.platform || "xbox").toUpperCase()} 存档：${sv.slot}「${sv.title}」`
        : "尚未导入主机存档（当前展示全量图鉴，导入存档后自动点亮已发现条目）";
      selectCompendiumTab(cpActiveTab);
    } catch (err) {
      document.getElementById("cpBody").innerHTML = `<div style="color:#ff7b86;padding:20px;">加载图鉴失败：${err.message}</div>`;
    }
  }

  function selectCompendiumTab(tab) {
    cpActiveTab = tab;
    cpStateFilter = "all";
    cpCatFilter = "all";
    cpLimit = 120;
    document.querySelectorAll("#cpTabs .sm-tab").forEach(b => b.classList.toggle("active", b.dataset.ctab === tab));
    const list = (compendiumData && compendiumData[tab]) || [];
    const cats = [...new Set(list.map(x => x.cat))].sort();
    const sel = document.getElementById("cpCatSelect");
    sel.innerHTML = `<option value="all">全部分类 (${cats.length})</option>` + cats.map(c => `<option value="${c}">${c}</option>`).join("");
    renderCompendiumBody();
    flashSubView(document.getElementById("cpBody"));
  }

  // ============ 图鉴未发现条目 → 地图精准定位与区域反查 ============
  const CP_STOP_WORDS = new Set([
    "手枪","步枪","冲锋枪","霰弹枪","狙击枪","机枪","左轮","自动手枪","迷你手枪","突击步枪","卡宾步枪","战斗步枪","消音步枪","微冲","轻机枪","近战","投掷","炸药",
    "款","型","版","经典","经典版","定制","定制版","改装","运动","越野","轿跑","肌肉车","超跑","跑车","轿车","皮卡","货车","卡车","摩托","摩托车","直升机","飞机","船","快艇",
    "威皮","绝致","佩嘉西","古罗帝","卡林","埃努斯","傲弗拉","麦霸子","浪子","丁卡","冒险家","赛乐斯特","贝飞特","奥北","爱尼仕","亚班尼","绝品","诗津","西部","长崎","载具","武器"
  ]);

  function extractCompendiumTokens(item) {
    const cn = String(item.name || "").trim();
    const en = String(item.enName || "").trim();
    const out = [];
    const push = (t) => {
      const s = t.toLowerCase().trim();
      if (s.length >= 2 && !CP_STOP_WORDS.has(s) && !/^\d+$/.test(s) && !out.includes(s)) out.push(s);
    };
    if (cn) push(cn);
    const cnNoYear = cn.replace(/^\d+款\s*/, "").trim();
    if (cnNoYear) push(cnNoYear);
    for (const raw of cnNoYear.split(/[\s/·()（）]+/)) {
      const seg = raw.replace(/(自动手枪|迷你手枪|突击步枪|卡宾步枪|战斗步枪|消音步枪|冲锋枪|霰弹枪|狙击枪|手枪|步枪|左轮|机枪|经典版|定制版|巴吉版)$/g, "").trim();
      if (seg.length >= 2 && !/^[a-z]{1,2}$/i.test(seg)) push(seg);
    }
    // 保留完整型号代码（如 ES9、ES18、K17、WCR1、SM-69、.38、1922）
    const codeRe = /(?:[A-Za-z]{1,4}-\d{1,4}[A-Za-z]?|[A-Za-z]{1,4}\d{1,4}[A-Za-z]?|\.\d{2,3}|\b19\d\d\b)/g;
    let m;
    while ((m = codeRe.exec(en)) !== null) {
      if (m[0].length >= 3) push(m[0]);
    }
    return out;
  }

  let cpLocateCache = new Map();
  function resolveCompendiumMapTarget(item, tab) {
    const key = `${tab}|${item.code || item.name}`;
    if (cpLocateCache.has(key)) return cpLocateCache.get(key);

    const poolCids = tab === "vehicles"
      ? new Set([10305, 10372, 10281, 10282])
      : (tab === "weapons" ? new Set([10306, 10362]) : new Set([10374, 10323, 10322]));
    const toks = extractCompendiumTokens(item);
    const exact = [];
    if (toks.length && allLandmarks.length) {
      for (const lm of allLandmarks) {
        if (!poolCids.has(lm.cid)) continue;
        const nl = lm._nl || lm.name.toLowerCase();
        if (toks.some(t => nl.includes(t))) exact.push(lm);
      }
    }

    let fallbackCats = [];
    let fallbackLabel = "";
    if (!exact.length) {
      if (tab === "animals") {
        if (/鱼类|海洋|水生/.test(item.cat || "")) {
          fallbackCats = [10322];
          fallbackLabel = "查看钓鱼点";
        } else {
          fallbackCats = [10323, 10374];
          fallbackLabel = "狩猎/独特动物";
        }
      } else if (tab === "weapons") {
        fallbackCats = item.isStandard ? [10333, 10334, 10335, 10336] : [10306];
        fallbackLabel = item.isStandard ? "查看武器店" : "改款武器点";
      } else if (tab === "vehicles") {
        fallbackCats = [10305];
        fallbackLabel = "出众载具点";
      }
    }
    const res = { exact, fallbackCats, fallbackLabel };
    cpLocateCache.set(key, res);
    return res;
  }

  function locateCompendiumItemOnMap(item, tab) {
    const target = resolveCompendiumMapTarget(item, tab);
    closeAnimated(compendiumModal);
    if (target.exact.length) {
      for (const lm of target.exact) selectedCats.add(lm.cid);
      saveSelectedCats();
      statusFilter = "all";
      document.querySelectorAll("#statusSeg .seg-btn").forEach(b => b.classList.toggle("active", b.dataset.mode === "all"));
      searchHighlightIds = new Set(target.exact.map(x => x.id));
      renderCatalogSidebar();
      if (target.exact.length === 1) {
        openDetail(target.exact[0], true);
        showHotkeyToast(`已定位「${item.name}」：${target.exact[0].name}`);
      } else {
        fitLandmarks(target.exact);
        triggerMapPulse(target.exact[0].wx, target.exact[0].wy);
        showHotkeyToast(`已为「${item.name}」标出 ${target.exact.length} 处地图点位`);
      }
      needsRender = true;
      return;
    }
    if (target.fallbackCats.length) {
      searchHighlightIds = null;
      selectedCats.clear();
      for (const cid of target.fallbackCats) selectedCats.add(cid);
      saveSelectedCats();
      statusFilter = "all";
      document.querySelectorAll("#statusSeg .seg-btn").forEach(b => b.classList.toggle("active", b.dataset.mode === "all"));
      renderCatalogSidebar();
      const matched = allLandmarks.filter(lm => selectedCats.has(lm.cid));
      if (matched.length) fitLandmarks(matched);
      showHotkeyToast(`「${item.name}」无单独固定点位 · 已切至「${target.fallbackLabel}」(${matched.length} 处)`);
      needsRender = true;
    }
  }

  function renderCompendiumBody() {
    if (!compendiumData) return;
    const wdrBar = document.getElementById("cpWdrBar");
    const isWardrobe = cpActiveTab === "wardrobe";
    if (wdrBar) wdrBar.style.display = isWardrobe ? "flex" : "none";

    let list = compendiumData[cpActiveTab] || [];
    if (isWardrobe) {
      if (cpWdrTier === "normal") list = list.filter(x => x.tier === "normal");
      if (cpWdrChar !== "all") list = list.filter(x => x.char === cpWdrChar);
      const sW = (compendiumData.summary && compendiumData.summary.wardrobe) || {};
      if (wdrBar) {
        wdrBar.innerHTML = `
          <span style="font-size:11px;color:var(--muted);">主角：</span>
          <button class="sm-pill${cpWdrChar === "all" ? " active" : ""}" data-wch="all">全部主角</button>
          <button class="sm-pill${cpWdrChar === "L" ? " active" : ""}" data-wch="L">露西亚 (${sW.luciaDiscovered || 0}/${sW.luciaTotal || 0})</button>
          <button class="sm-pill${cpWdrChar === "J" ? " active" : ""}" data-wch="J">杰森 (${sW.jasonDiscovered || 0}/${sW.jasonTotal || 0})</button>
          <span style="font-size:11px;color:var(--muted);margin-left:6px;">范围：</span>
          <button class="sm-pill${cpWdrTier === "normal" ? " active" : ""}" data-wtier="normal">常规可获取 (${sW.normalTotal || 0})</button>
          <button class="sm-pill${cpWdrTier === "all" ? " active" : ""}" data-wtier="all">全量库内 (${sW.total || 0})</button>
        `;
        wdrBar.querySelectorAll("button[data-wch]").forEach(b => {
          b.onclick = () => { cpWdrChar = b.dataset.wch; cpLimit = 120; renderCompendiumBody(); };
        });
        wdrBar.querySelectorAll("button[data-wtier]").forEach(b => {
          b.onclick = () => { cpWdrTier = b.dataset.wtier; cpLimit = 120; renderCompendiumBody(); };
        });
      }
    }

    const pillsBox = document.getElementById("cpStatePills");
    const doneCnt = list.filter(x => x.state !== "none").length;
    const lockCnt = list.length - doneCnt;
    const pills = [
      ["all", `全部 (${list.length})`],
      ["done", `${isWardrobe ? "已拥有" : "已解锁"} (${doneCnt})`],
      ["none", `${isWardrobe ? "未拥有" : "未解锁"} (${lockCnt})`],
    ];
    if (isWardrobe) {
      const spCnt = list.filter(x => x.sourceKind === "story" || x.sourceKind === "watch").length;
      pills.push(["special", `剧情/手表限定 (${spCnt})`]);
    } else {
      const pinnedCnt = list.filter(x => resolveCompendiumMapTarget(x, cpActiveTab).exact.length > 0).length;
      pills.push(["pinned", `可精准定位 (${pinnedCnt})`]);
    }
    if (cpActiveTab === "vehicles") {
      pills.push(["studied", `已驾驶 (${list.filter(x => x.state === "studied").length})`]);
    } else if (cpActiveTab === "animals") {
      pills.push(["studied", `已研究 (${list.filter(x => x.state === "studied").length})`]);
    } else if (cpActiveTab === "weapons") {
      pills.push(["standard", `标准武器 (${list.filter(x => x.isStandard).length})`]);
    }
    pillsBox.innerHTML = pills.map(([k, lbl]) =>
      `<button class="sm-pill${cpStateFilter === k ? " active" : ""}" data-st="${k}">${lbl}</button>`
    ).join("");
    pillsBox.querySelectorAll(".sm-pill").forEach(b => {
      b.onclick = () => { cpStateFilter = b.dataset.st; cpLimit = 120; renderCompendiumBody(); };
    });

    const kw = (document.getElementById("cpSearchInput").value || "").trim().toLowerCase();
    const filtered = list.filter(x => {
      if (cpStateFilter === "done" && x.state === "none") return false;
      if (cpStateFilter === "none" && x.state !== "none") return false;
      if (cpStateFilter === "special" && x.sourceKind !== "story" && x.sourceKind !== "watch") return false;
      if (cpStateFilter === "pinned" && resolveCompendiumMapTarget(x, cpActiveTab).exact.length === 0) return false;
      if (cpStateFilter === "studied" && x.state !== "studied") return false;
      if (cpStateFilter === "standard" && !x.isStandard) return false;
      if (cpCatFilter !== "all" && x.cat !== cpCatFilter) return false;
      if (kw && !x.name.toLowerCase().includes(kw) && !(x.enName || "").toLowerCase().includes(kw) && !x.cat.toLowerCase().includes(kw) && !(x.source || "").toLowerCase().includes(kw) && !(x.code || "").toLowerCase().includes(kw)) return false;
      return true;
    });

    const pct = list.length > 0 ? (doneCnt / list.length) * 100 : 0;
    const shown = filtered.slice(0, cpLimit);
    const cardsHtml = shown.map((item, idx) => {
      const isDone = item.state !== "none";
      if (isWardrobe) {
        const sw = Array.isArray(item.swatches) ? item.swatches : [];
        const c1 = sw[0] || "#64748b";
        const c2 = sw[1] || c1;
        const bgGrad = sw.length >= 2
          ? `linear-gradient(135deg, ${c1}44 0%, ${c2}44 100%)`
          : `radial-gradient(circle at 50% 42%, ${c1}38 0%, rgba(15,18,26,0.45) 100%)`;
        const dotsHtml = sw.map(hx => `<span class="cp-swatch-dot" style="background:${hx};"></span>`).join("");
        const charLbl = item.char === "L" ? "露西亚" : "杰森";
        const isSpec = item.sourceKind === "story" || item.sourceKind === "watch";
        const shopBtn = (item.shopCats && item.shopCats.length)
          ? `<div class="cp-foot"><button class="cp-loc-btn ${isSpec && !isDone ? "exact" : "area"}" data-wdrloc="${idx}">${lineIco("pin", "sm")}${item.shopLabel || "找对应店铺"}</button></div>`
          : "";
        return `<div class="cp-item ${isDone ? "done" : "locked"}">
          <div class="cp-img-box" style="background:${bgGrad};">
            <span class="cp-char-badge ${item.char}">${charLbl}</span>
            <span class="cp-badge ${isDone ? "done" : ""}">${isDone ? "已拥有" : "未拥有"}</span>
            <div class="cp-wdr-box">
              <div class="cp-wdr-sil" style="background:${c1}33;color:${sw[0] ? "#ffffff" : "var(--gold)"};">
                ${garmentSilhouetteSvg(item.rawCat)}
              </div>
              ${item.colorText ? `<span class="cp-swatch-pill">${dotsHtml}<span>${item.colorText}</span></span>` : ""}
            </div>
          </div>
          <div class="cp-info">
            <div class="cp-name">${item.baseName || item.name}</div>
            <div class="cp-meta">${item.cat}${item.tier === "extra" ? " · 库内拓展" : ""}</div>
            <div class="cp-src-txt${isSpec ? " special" : ""}" title="${item.source || ""}">${item.source || ""}</div>
            ${shopBtn}
          </div>
        </div>`;
      }

      const badgeText = item.state === "studied"
        ? (cpActiveTab === "vehicles" ? "已驾驶" : "已研究")
        : (isDone ? "已发现" : "未发现");
      const badgeCls = item.state === "studied" ? "studied" : (isDone ? "done" : "");
      let mediaHtml = "";
      if (cpActiveTab === "animals") {
        mediaHtml = item.image
          ? `<img src="${item.image}" alt="" loading="lazy" decoding="async" style="width:100%;height:100%;object-fit:cover;border-radius:6px;" onerror="this.style.display='none';this.nextElementSibling.style.display='flex';" /><div class="cp-animal-ico" style="display:none;">${lineIco("paw", "lg")}</div>`
          : `<div class="cp-animal-ico">${lineIco("paw", "lg")}</div>`;
      } else if (item.image) {
        mediaHtml = `<img src="${item.image}" alt="" loading="lazy" decoding="async" />`;
      } else {
        mediaHtml = svgIcon(cpActiveTab === "vehicles" ? "car" : "weapon", 34);
      }
      const subEn = item.enName && item.enName !== item.name ? ` · ${item.enName}` : "";
      const locTarget = resolveCompendiumMapTarget(item, cpActiveTab);
      let locBtnHtml = "";
      if (!isDone) {
        if (locTarget.exact.length > 0) {
          locBtnHtml = `<div class="cp-foot"><button class="cp-loc-btn exact" data-cploc="${idx}" title="在地图上高亮并飞往该条目点位">${lineIco("pin", "sm")}地图定位 (${locTarget.exact.length}处)</button></div>`;
        } else if (locTarget.fallbackCats.length > 0) {
          locBtnHtml = `<div class="cp-foot"><button class="cp-loc-btn area" data-cploc="${idx}" title="无固定命名刷点，定位到相关刷新/购买分类">${lineIco("compass", "sm")}${locTarget.fallbackLabel}</button></div>`;
        }
      } else if (locTarget.exact.length > 0) {
        locBtnHtml = `<div class="cp-foot"><button class="cp-loc-btn area" data-cploc="${idx}" title="在地图查看该条目点位">${lineIco("pin", "sm")}地图查看 (${locTarget.exact.length})</button></div>`;
      }
      return `<div class="cp-item ${isDone ? "done" : "locked"}">
        <div class="cp-img-box">
          ${mediaHtml}
          <span class="cp-badge ${badgeCls}">${badgeText}</span>
        </div>
        <div class="cp-info">
          <div class="cp-name">${item.name}</div>
          <div class="cp-meta">${item.cat}${subEn}</div>
          ${locBtnHtml}
        </div>
      </div>`;
    }).join("");

    const moreHtml = filtered.length > cpLimit
      ? `<div style="text-align:center;margin-top:14px;"><button class="dp-mini-btn" id="cpLoadMoreBtn" style="padding:7px 18px;">展开更多（剩余 ${filtered.length - cpLimit} 项）</button></div>`
      : "";

    const body = document.getElementById("cpBody");
    body.innerHTML = `
      <div style="display:flex;align-items:center;justify-content:space-between;font-size:12px;color:var(--muted);margin-bottom:6px;">
        <span>当前筛选 ${filtered.length} 项 · 当前范围${isWardrobe ? "已拥有" : "已解锁"} ${doneCnt} / ${list.length}</span>
        <span style="color:var(--gold);font-weight:700;">${pct.toFixed(1)}%</span>
      </div>
      <div class="prog-track thin" style="margin-bottom:12px;"><div class="prog-fill" style="width:${pct.toFixed(1)}%"></div></div>
      <div class="cp-grid">${cardsHtml || "<div style='color:var(--muted);padding:20px;'>没有匹配的图鉴条目</div>"}</div>
      ${moreHtml}
    `;
    body.querySelectorAll("button[data-cploc]").forEach(btn => {
      btn.onclick = (ev) => {
        ev.stopPropagation();
        const it = shown[Number(btn.dataset.cploc)];
        if (it) locateCompendiumItemOnMap(it, cpActiveTab);
      };
    });
    body.querySelectorAll("button[data-wdrloc]").forEach(btn => {
      btn.onclick = (ev) => {
        ev.stopPropagation();
        const it = shown[Number(btn.dataset.wdrloc)];
        if (!it || !it.shopCats || !it.shopCats.length) return;
        closeAnimated(compendiumModal);
        searchHighlightIds = null;
        selectedCats.clear();
        for (const cid of it.shopCats) selectedCats.add(cid);
        saveSelectedCats();
        statusFilter = "all";
        document.querySelectorAll("#statusSeg .seg-btn").forEach(b => b.classList.toggle("active", b.dataset.mode === "all"));
        renderCatalogSidebar();
        const matched = allLandmarks.filter(lm => selectedCats.has(lm.cid));
        if (matched.length) fitLandmarks(matched);
        showHotkeyToast(`已为「${it.baseName || it.name}」切至「${it.shopLabel}」(${matched.length} 处)`);
        needsRender = true;
      };
    });
    const moreBtn = document.getElementById("cpLoadMoreBtn");
    if (moreBtn) moreBtn.onclick = () => { cpLimit += 120; renderCompendiumBody(); };
  }

  document.querySelectorAll("#cpTabs .sm-tab").forEach(b => {
    b.onclick = () => selectCompendiumTab(b.dataset.ctab);
  });
  document.getElementById("cpCatSelect").onchange = (e) => { cpCatFilter = e.target.value; cpLimit = 120; renderCompendiumBody(); };
  document.getElementById("cpSearchInput").addEventListener("input", () => { cpLimit = 120; renderCompendiumBody(); });

  // ============ 手机竖屏专属导航栏 & 顶部搜索栏事件 ============
  const mSearchInput = document.getElementById("mobileSearchInput");
  const mSearchClear = document.getElementById("mobileSearchClear");
  const mSearchPopup = document.getElementById("mobileSearchPopup");

  document.getElementById("mnavSave").onclick = () => {
    const openNow = saveModal.style.display === "flex" && !saveModal.classList.contains("is-closing");
    if (openNow) { closeAnimated(saveModal); return; }
    closeAnimated(compendiumModal);
    closeAnimated(peerModal);
    if (guideDrawer.classList.contains("open")) closeGuideDrawer();
    openSaveModal(saveReport && saveReport.slot ? "overview" : "extract");
  };
  document.getElementById("mnavComp").onclick = () => {
    const openNow = compendiumModal.style.display === "flex" && !compendiumModal.classList.contains("is-closing");
    if (openNow) { closeAnimated(compendiumModal); return; }
    closeAnimated(saveModal);
    closeAnimated(peerModal);
    if (guideDrawer.classList.contains("open")) closeGuideDrawer();
    openCompendiumModal("vehicles");
  };
  document.getElementById("mnavGuide").onclick = () => {
    if (guideDrawer.classList.contains("open") && !guideDrawer.classList.contains("is-closing")) {
      closeGuideDrawer();
    } else {
      closeAnimated(saveModal);
      closeAnimated(compendiumModal);
      closeAnimated(peerModal);
      openGuideDrawer();
    }
    syncMobileNavActive();
  };
  document.getElementById("mnavSync").onclick = () => {
    if (!isAndroid) return;
    const openNow = peerModal.style.display === "flex" && !peerModal.classList.contains("is-closing");
    if (openNow) { closeAnimated(peerModal); return; }
    closeAnimated(saveModal);
    closeAnimated(compendiumModal);
    if (guideDrawer.classList.contains("open")) closeGuideDrawer();
    document.getElementById("peerSyncBtn").click();
  };

  // 手机扫码网页全屏切换（进入全屏保持竖屏；全屏中显示 #rotateBtn 可一键切换横竖屏）
  const mobileFsBtn = document.getElementById("mobileFsBtn");
  const webRotBtn = document.getElementById("rotateBtn");
  function updateMobileFsBtn() {
    if (!mobileFsBtn) return;
    if (isAndroid) { mobileFsBtn.style.display = "none"; return; }
    mobileFsBtn.style.display = "inline-flex";
    const isFs = !!(document.fullscreenElement || document.webkitFullscreenElement);
    mobileFsBtn.classList.toggle("active", isFs);
    const ico = document.getElementById("mobileFsIco");
    if (ico) {
      ico.innerHTML = isFs
        ? `<path d="M9 4v4a1 1 0 0 1-1 1H4M15 4v4a1 1 0 0 0 1 1h4M9 20v-4a1 1 0 0 0-1-1H4M15 20v-4a1 1 0 0 1-1 1h4"/>`
        : `<path d="M4 9V5a1 1 0 0 1 1-1h4M20 9V5a1 1 0 0 0-1-1h-4M4 15v4a1 1 0 0 0 1 1h4M20 15v4a1 1 0 0 1-1 1h-4"/>`;
    }
    if (webRotBtn && !(window.AndroidApp && typeof window.AndroidApp.toggleOrientation === "function")) {
      webRotBtn.style.display = isFs ? "flex" : "none";
      webRotBtn.title = "全屏中切换横竖屏";
      if (isFs) {
        webRotBtn.onclick = async () => {
          playCheckSound();
          const isLandNow = window.innerWidth > window.innerHeight;
          const next = isLandNow ? "portrait" : "landscape";
          try {
            if (screen.orientation && screen.orientation.lock) {
              await screen.orientation.lock(next);
              showHotkeyToast(next === "landscape" ? "已切换全屏横屏" : "已切换全屏竖屏");
            } else {
              showHotkeyToast("当前浏览器不支持按键锁旋转，请直接旋转手机");
            }
          } catch {
            showHotkeyToast("当前浏览器限制旋转锁定，请关闭系统方向锁定或直接横拿手机");
          }
          setTimeout(() => { needsRender = true; }, 160);
        };
      }
    }
  }
  if (mobileFsBtn) {
    mobileFsBtn.onclick = async () => {
      const fsEl = document.fullscreenElement || document.webkitFullscreenElement;
      const docEl = document.documentElement;
      try {
        if (fsEl) {
          if (screen.orientation && screen.orientation.unlock) {
            try { screen.orientation.unlock(); } catch {}
          }
          if (document.exitFullscreen) await document.exitFullscreen();
          else if (document.webkitExitFullscreen) document.webkitExitFullscreen();
        } else {
          if (docEl.requestFullscreen) await docEl.requestFullscreen();
          else if (docEl.webkitRequestFullscreen) docEl.webkitRequestFullscreen();
          else {
            showHotkeyToast("当前浏览器不支持网页全屏，请用系统浏览器打开或添加到主屏幕");
            return;
          }
          // 进入全屏尽量锁定竖屏（portrait-primary → portrait 兼容兜底）
          let lockedOk = false;
          if (screen.orientation && typeof screen.orientation.lock === "function") {
            try {
              await screen.orientation.lock("portrait-primary");
              lockedOk = true;
            } catch {
              try {
                await screen.orientation.lock("portrait");
                lockedOk = true;
              } catch (lockErr) {
                const nm = (lockErr && lockErr.name) || "";
                showHotkeyToast(`已全屏；该浏览器不支持锁定竖屏${nm ? ` (${nm})` : ""}，建议开启手机方向锁定或用 Chrome/App`);
              }
            }
          }
          if (!lockedOk && !(screen.orientation && typeof screen.orientation.lock === "function")) {
            showHotkeyToast("已全屏；当前浏览器不支持锁定竖屏，请在系统控制中心开启「锁定竖屏」");
          }
        }
      } catch {
        showHotkeyToast("无法进入全屏（微信/iOS Safari 请用「添加到主屏幕」全屏打开）");
      }
      setTimeout(updateMobileFsBtn, 120);
    };
    document.addEventListener("fullscreenchange", () => {
      const fsEl = document.fullscreenElement || document.webkitFullscreenElement;
      if (!fsEl && !isAndroid && screen.orientation && screen.orientation.unlock) {
        try { screen.orientation.unlock(); } catch {}
      }
      updateMobileFsBtn();
    });
    document.addEventListener("webkitfullscreenchange", updateMobileFsBtn);
    setTimeout(updateMobileFsBtn, 300);
  }

  function runMobileSearch() {
    const kw = mSearchInput.value.trim().toLowerCase();
    mSearchClear.style.display = kw ? "block" : "none";
    searchInput.value = mSearchInput.value;
    if (!kw) {
      closeAnimated(mSearchPopup);
      searchHighlightIds = null;
      needsRender = true;
      return;
    }
    runSearch();
    searchPopup.style.display = "none";
    document.getElementById("mspCount").textContent = `找到 ${lastSearchMatches.length} 个匹配点位`;
    const mspList = document.getElementById("mspList");
    mspList.innerHTML = "";
    const frag = document.createDocumentFragment();
    for (const lm of lastSearchMatches.slice(0, 60)) {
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
        closeAnimated(mSearchPopup);
      };
      frag.appendChild(row);
    }
    mspList.appendChild(frag);
    openAnimated(mSearchPopup, "flex");
  }
  mSearchInput.addEventListener("input", runMobileSearch);
  mSearchClear.onclick = () => { mSearchInput.value = ""; runMobileSearch(); };
  document.getElementById("mspCloseBtn").onclick = () => { closeAnimated(mSearchPopup); };
  document.getElementById("mspShowAllBtn").onclick = () => {
    if (!lastSearchMatches.length) return;
    searchHighlightIds = new Set(lastSearchMatches.map(l => l.id));
    closeAnimated(mSearchPopup);
    fitLandmarks(lastSearchMatches);
    needsRender = true;
  };

  document.getElementById("syncBtn").onclick = async (e) => {
    const btn = e.currentTarget;
    const lbl = btn.querySelector(".btn-lbl") || btn;
    lbl.textContent = "同步中..."; btn.disabled = true;
    try {
      const r = await fetch("/api/sync", { method: "POST" });
      const res = await r.json();
      if (!res.ok) throw new Error(res.error || "同步失败");
      await loadApiData();
      const added = res.added || 0, updated = res.updated || 0, removed = res.removed || 0, total = res.total || 0;
      const changed = added + updated + removed;
      lbl.textContent = changed > 0 ? `已更${changed}` : "已最新";
      alert(
        changed > 0
          ? `同步完成！当前共 ${total} 个点位。\n本次变动：新增 ${added} 项，内容更新 ${updated} 项，移除 ${removed} 项。`
          : `同步完成！当前共 ${total} 个点位，与上次一致（无新增或变动）。`
      );
      setTimeout(() => { lbl.textContent = "同步"; btn.disabled = false; }, 2500);
    } catch (err) {
      alert("同步失败：" + err.message);
      lbl.textContent = "同步"; btn.disabled = false;
    }
  };

  async function loadApiData() {
    const resp = await fetch("/api/data");
    mapData = await resp.json();
    initMercator(mapData.bounds);
    z6BlocksMeta = mapData.z6Blocks || [];

    for (const a of mapData.areas) {
      const [wx, wy] = lngLatToWorld(a.x, a.y);
      a.wx = wx; a.wy = wy;
    }
    // 从 groups 构建 cid -> { cat, grp } 共享查表，配合瘦身后的 /api/data 省去重复字符串
    const catMetaById = new Map();
    for (const g of (mapData.groups || [])) {
      const gn = g.groupName || "";
      for (const c of (g.catalogs || [])) {
        catMetaById.set(c.id, { cat: c.name || "", grp: gn });
      }
    }
    allLandmarks = mapData.landmarks.map(lm => {
      const [wx, wy] = lngLatToWorld(lm.x, lm.y);
      const near = getNearestAreas(wx, wy, 2);
      const meta = catMetaById.get(lm.cid);
      const cat = (meta && meta.cat) || lm.cat || "";
      const grp = (meta && meta.grp) || lm.grp || "";
      const desc = lm.desc || "";
      return {
        ...lm, cat, grp, desc, wx, wy,
        nearText: near.map(n => `${n.name}${n.dir}`).join(" / "),
        _nl: (lm.name || "").toLowerCase(),
        _cl: cat.toLowerCase(),
        _dl: desc.toLowerCase(),
        _conds: detectLandmarkConds({ ...lm, cat, grp, desc }),
      };
    });

    // 预加载原版分类图标并收集有效分类 ID
    const validCatIds = new Set();
    for (const g of mapData.groups) {
      for (const c of g.catalogs) {
        validCatIds.add(c.id);
        if (!iconImages.has(c.id)) {
          const img = new Image();
          img.onload = () => { needsRender = true; };
          img.src = c.icon;
          iconImages.set(c.id, img);
        }
      }
    }
    // 优先恢复上次退出前保存的分类选择；仅在首次使用（无本地记录）时默认选中第一组
    let restoredFromStorage = false;
    try {
      const rawSaved = safeGetStorage(SELECTED_CATS_KEY);
      if (rawSaved !== null) {
        const arr = JSON.parse(rawSaved);
        if (Array.isArray(arr)) {
          selectedCats = new Set(arr.filter(id => validCatIds.has(id)));
          restoredFromStorage = true;
        }
      }
    } catch {}
    if (!restoredFromStorage) {
      for (const g of mapData.groups) {
        for (const c of g.catalogs) {
          if (c.isDefault && selectedCats.size === 0) selectedCats.add(c.id);
        }
      }
      if (selectedCats.size === 0 && mapData.groups[0]) {
        mapData.groups[0].catalogs.forEach(c => selectedCats.add(c.id));
      }
    }
    renderCatalogSidebar();
  }

  // 从存档弹窗一键精准定位单个地图点位（如车库/藏身处）
  function locateLandmarkFromSave(landmarkId, fallbackCatId = 10291) {
    const lid = Number(landmarkId);
    const lm = allLandmarks.find(x => x.id === lid);
    if (!lm) {
      if (fallbackCatId) jumpToSaveTarget({ catIds: [fallbackCatId] }, "车库资产");
      else showHotkeyToast("未在当前地图数据中找到该点位");
      return;
    }
    closeAnimated(saveModal);
    searchHighlightIds = null;
    resetCondFilter();
    if (!selectedCats.has(lm.cid)) {
      selectedCats.add(lm.cid);
      saveSelectedCats();
      renderCatalogSidebar();
    }
    if (statusFilter === "todo" && collected.has(lm.id)) {
      statusFilter = "all";
      document.querySelectorAll("#statusSeg .seg-btn").forEach(b => b.classList.toggle("active", b.dataset.mode === "all"));
    } else if (statusFilter === "done" && !collected.has(lm.id)) {
      statusFilter = "all";
      document.querySelectorAll("#statusSeg .seg-btn").forEach(b => b.classList.toggle("active", b.dataset.mode === "all"));
    }
    openDetail(lm, true);
    needsRender = true;
    showHotkeyToast(`已定位：${lm.name}`);
  }

  // ============ 绝版车 / 车库深度体检看板渲染（自动兼容旧 save_report） ============
  let garageAuditFilter = "all";
  let garageAuditFetching = false;
  let garageUnownedExpanded = false;

  async function renderGarageAuditTab(rep, smBody) {
    const v = rep.vehicles || {};
    const needsRefresh = !v.garageAudit || !Array.isArray(v.garageAudit.unownedGarages);
    if (needsRefresh && !garageAuditFetching) {
      garageAuditFetching = true;
      smBody.innerHTML = `<div style="text-align:center;padding:30px;color:var(--muted);font-size:13px;">正在深度扫描车库绝版车指纹、改装、定位与车位状态...</div>`;
      try {
        const r = await fetch("/api/garage-audit", { cache: "no-store" });
        const d = await r.json();
        if (d && d.ok && d.garageAudit) {
          rep.vehicles = { ...v, garageCount: d.garageCount, garage: d.garage, garageAudit: d.garageAudit };
        }
      } catch {}
      garageAuditFetching = false;
      if (activeSaveTab !== "vehicles") return;
    }

    const vNow = rep.vehicles || {};
    const cars = vNow.garage || [];
    const au = vNow.garageAudit || null;

    let auditBannerHtml = "";
    let alertsHtml = "";
    let propsHtml = "";
    let unownedHtml = "";
    if (au) {
      const lowSpace = au.totalSpots > 0 && au.freeSpots <= 2;
      auditBannerHtml = `
        <div class="ga-kpis">
          <div class="ga-kpi${lowSpace ? " warn" : ""}">
            <div class="ga-kpi-num">${au.totalCars} 辆 · 剩 ${au.freeSpots} 位</div>
            <div class="ga-kpi-lbl">已购 ${au.propertiesOwned} 处车库 (${au.totalSpots - au.freeSpots}/${au.totalSpots} 车位)</div>
          </div>
          <div class="ga-kpi${au.standoutCount > 0 || au.chameleonCount > 0 ? " gold" : ""}">
            <div class="ga-kpi-num">${au.standoutCount} 绝版 / ${au.chameleonCount} 变色漆</div>
            <div class="ga-kpi-lbl">改装指纹识别稀有载具</div>
          </div>
          <div class="ga-kpi${(au.unregisteredCount || 0) > 0 || (au.hasTrackerCount || 0) > 0 ? " warn" : ""}">
            <div class="ga-kpi-num">${au.unregisteredCount || 0} 未登记 / ${au.hasTrackerCount || 0} 追踪器</div>
            <div class="ga-kpi-lbl">红标未登记易丢失 · 带追踪器改装受限</div>
          </div>
          <div class="ga-kpi">
            <div class="ga-kpi-num">${au.totalRepairCost > 0 ? fmtMoney(au.totalRepairCost) : "完好"}</div>
            <div class="ga-kpi-lbl">待修 ${au.damagedCount} 辆 · 重复 ${(au.duplicateModels || []).length} 组</div>
          </div>
        </div>`;

      const alertRows = [];
      if (lowSpace) {
        const freeDesc = (au.emptyGarages || []).length ? `仅剩空位：${au.emptyGarages.join("、")}` : "所有已购车库均已停满";
        alertRows.push({
          urgent: true, tag: "车位告急",
          title: `已购车库仅剩 ${au.freeSpots} 个空车位`,
          desc: `${freeDesc}。收录新绝版车前建议先购买新车库或清理普通/重复车型。`,
          btnText: "地图找车库", btnCat: 10291,
        });
      }
      if (au.unregisteredCarNames && au.unregisteredCarNames.length) {
        alertRows.push({
          urgent: true, tag: "未登记/红标预警",
          title: `${au.unregisteredCarNames.length} 辆载具处于红标/未合法登记或暂存池状态`,
          desc: `涉及：${au.unregisteredCarNames.join("、")}。未登记车辆开出后若损毁或遗弃容易丢失，且红标车可能无法进入改装店或加油站，建议及时登记入库。`,
        });
      }
      if (au.trackerCarNames && au.trackerCarNames.length) {
        const unlocked = au.trackerUnlockState === "unlocked" || au.trackerUnlockState === "done";
        alertRows.push({
          urgent: !unlocked, tag: "防盗追踪器",
          title: `${au.trackerCarNames.length} 辆载具仍带有防盗追踪器`,
          desc: `涉及：${au.trackerCarNames.join("、")}。${unlocked ? "当前存档已解锁拆除追踪器，可前往改装店拆除。" : "未拆除防盗追踪器前改装店会限制改装（推进兰迪任务可解锁拆追踪器）。"}`,
        });
      }
      if (au.duplicateModels && au.duplicateModels.length) {
        alertRows.push({
          urgent: false, tag: "重复车型",
          title: `检测到 ${au.duplicateModels.length} 组重复车型：${au.duplicateModels.map(d => `${d.label} ×${d.count}`).join("、")}`,
          desc: "如果车位紧张，可优先卖掉非绝版/非改装的那一辆腾出车位。",
        });
      }
      if (alertRows.length) {
        alertsHtml = `
          <div class="ov-panel warn" style="margin-bottom:10px;">
            <div class="ov-panel-head" style="margin-bottom:6px;">
              <span class="ov-panel-title">${lineIco("warn", "sm")}车库深度体检建议</span>
              <span style="font-size:11px;color:var(--muted);">基础图鉴已发现 ${vNow.studiedCount || 0} (${vNow.compendiumPercent || 0}%)</span>
            </div>
            <div class="miss-list">
              ${alertRows.map(a => `
                <div class="miss-row${a.urgent ? " urgent" : ""}">
                  <div style="min-width:0;flex:1;">
                    <div style="font-size:12px;font-weight:700;color:var(--text-strong);margin-bottom:2px;">
                      <span class="miss-tag ${a.urgent ? "urgent" : "ok"}">${a.tag}</span>${a.title}
                    </div>
                    <div style="font-size:11px;color:var(--muted);line-height:1.45;">${a.desc}</div>
                  </div>
                  ${a.btnCat ? `<button class="sm-jump-btn" data-gacat="${a.btnCat}">${lineIco("pin", "sm")}${a.btnText}</button>` : ""}
                </div>`).join("")}
            </div>
          </div>`;
      }

      if (au.properties && au.properties.length) {
        propsHtml = `
          <div class="sm-sec-title">
            <span>已购车库车位占用 (${au.properties.length} 处 · 点击可定位)</span>
            <button class="text-link" id="gaFindGaragesBtn" style="font-size:11.5px;">在地图查看全部车库资产 →</button>
          </div>
          <div class="ga-props">
            ${au.properties.map(p => {
              const lid = p.landmarkId || 0;
              const cid = p.catalogId || 10291;
              const tip = p.enLabel && p.enLabel !== p.label ? `${p.label} (${p.enLabel}) · 点击在地图定位` : `${p.label} · 点击在地图定位`;
              if (lid) {
                return `<button type="button" class="ga-prop clickable${p.free > 0 ? " free" : ""}" data-galm="${lid}" data-gacid="${cid}" title="${tip}">
                  <span style="min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:var(--text-strong);font-weight:600;display:inline-flex;align-items:center;gap:4px;">${lineIco("pin", "sm")}<span>${p.label}</span></span>
                  <span class="ga-prop-meta" style="font-weight:700;color:${p.free > 0 ? "var(--green)" : "var(--muted)"};">${p.free > 0 ? `空 ${p.free}/${p.total}` : `满 ${p.occupied}/${p.total}`}</span>
                </button>`;
              }
              return `<div class="ga-prop${p.free > 0 ? " free" : ""}">
                <span style="min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:var(--text-strong);font-weight:600;" title="${p.label}">${p.label}</span>
                <span style="flex-shrink:0;font-weight:700;color:${p.free > 0 ? "var(--green)" : "var(--muted)"};">${p.free > 0 ? `空 ${p.free}/${p.total}` : `满 ${p.occupied}/${p.total}`}</span>
              </div>`;
            }).join("")}
          </div>`;
      }

      const unowned = Array.isArray(au.unownedGarages) ? au.unownedGarages : [];
      if (unowned.length) {
        const buyCnt = unowned.filter(u => u.tag === "购买" || String(u.hint || "").includes("购买")).length;
        unownedHtml = `
          <div class="ga-unowned-wrap">
            <button type="button" class="ga-unowned-toggle" id="gaToggleUnownedBtn">
              <span style="display:inline-flex;align-items:center;gap:6px;">${lineIco("plus", "sm")}<span>可购 / 未解锁车库补给 (${unowned.length} 处${buyCnt ? ` · 含 ${buyCnt} 处可购买` : ""})</span></span>
              <span>${garageUnownedExpanded ? "收起 ▲" : "展开查看并定位 ▼"}</span>
            </button>
            ${garageUnownedExpanded ? `<div class="ga-props" style="margin-top:6px;">
              ${unowned.map(u => {
                const isBuy = u.tag === "购买" || String(u.hint || "").includes("购买");
                return `<button type="button" class="ga-prop clickable unowned" data-galm="${u.landmarkId}" data-gacid="${u.catalogId || 10291}" title="${u.label} · ${u.hint || ""} · 点击定位">
                  <span style="min-width:0;display:flex;flex-direction:column;gap:1px;">
                    <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:var(--text-strong);font-weight:600;">${u.label}</span>
                    <span style="font-size:10px;color:var(--muted);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${u.hint || u.tag || "未解锁"}</span>
                  </span>
                  <span class="ga-tag-mini${isBuy ? " buy" : ""}">${isBuy ? "可购" : (u.tag || "定位")}</span>
                </button>`;
              }).join("")}
            </div>` : ""}
          </div>`;
      }
    }

    // 筛选胶囊
    const fCounts = {
      all: cars.length,
      rare: cars.filter(c => c.standout || c.isChameleon || (c.protection && c.protection.length) || c.isPolice).length,
      unreg: cars.filter(c => c.unregisteredRisk || c.tagged || c.trackerKind).length,
      damaged: cars.filter(c => c.damaged || (c.repairCost || 0) > 0).length,
      dup: cars.filter(c => c.isDuplicate).length,
    };
    const filterDefs = [
      ["all", `全部实车 (${fCounts.all})`],
      ["rare", `绝版/稀有漆 (${fCounts.rare})`],
      ["unreg", `未登记/防盗追踪 (${fCounts.unreg})`],
      ["damaged", `待修车损 (${fCounts.damaged})`],
      ["dup", `重复车型 (${fCounts.dup})`],
    ];
    const filteredCars = cars.filter(c => {
      if (garageAuditFilter === "rare") return !!(c.standout || c.isChameleon || (c.protection && c.protection.length) || c.isPolice);
      if (garageAuditFilter === "unreg") return !!(c.unregisteredRisk || c.tagged || c.trackerKind);
      if (garageAuditFilter === "damaged") return !!(c.damaged || (c.repairCost || 0) > 0);
      if (garageAuditFilter === "dup") return !!c.isDuplicate;
      return true;
    });

    const pillsHtml = `<div class="sm-filter-bar" style="margin-bottom:8px;">${filterDefs.map(([k, lbl]) =>
      `<button class="sm-pill${garageAuditFilter === k ? " active" : ""}" data-gaf="${k}">${lbl}</button>`
    ).join("")}</div>`;

    const garHtml = filteredCars.map(car => {
      const isRare = !!(car.standout || car.isChameleon);
      const locText = car.propertyLabel
        ? `${car.propertyLabel}${car.spot ? ` · ${car.spot}号位` : ""}`
        : `${car.where || car.storage || "车库"}${car.storage && car.storage !== car.where ? ` (${car.storage})` : ""}`;
      const locHtml = car.propertyLandmarkId
        ? `<button type="button" class="ga-loc-link" data-galm="${car.propertyLandmarkId}" data-gacid="${car.propertyCatalogId || 10291}" title="${car.propertyEnLabel ? `${car.propertyEnLabel} · ` : ""}点击在地图定位此车库">${lineIco("pin", "sm")}<span>${locText}</span></button>`
        : locText;
      const p = car.perf || {};
      const perfParts = [];
      if (p.engine) perfParts.push(`引擎 Lv.${p.engine}`);
      if (p.transmission) perfParts.push(`变速箱 Lv.${p.transmission}`);
      if (car.paintFinish && !car.isChameleon) perfParts.push(car.paintFinish);
      if (car.fuelPct != null) perfParts.push(`油量 ${car.fuelPct}%`);
      if (car.dirtPct != null && car.dirtPct >= 30) perfParts.push(`污渍 ${car.dirtPct}%`);
      if (car.trunkCount) perfParts.push(`后备箱 ${car.trunkCount} 件`);

      const badges = [];
      if (car.standout) badges.push(`<span class="ga-pill rare">★ ${car.standout.cnName} (${car.standout.ratio}%)</span>`);
      if (car.isChameleon) badges.push(`<span class="ga-pill cham">${car.paintFinish || "变色龙稀有漆"}</span>`);
      if (p.induction) badges.push(`<span class="ga-pill perf">${p.induction}</span>`);
      if (p.boost) badges.push(`<span class="ga-pill perf">${p.boost}</span>`);
      if (car.protection && car.protection.length) badges.push(`<span class="ga-pill safe">${car.protection.join(" / ")}</span>`);
      if (car.activeInWorld) badges.push(`<span class="ga-pill safe">当前出库使用中</span>`);
      for (const rk of (car.risks || [])) badges.push(`<span class="ga-pill risk">${rk}</span>`);

      return `<div class="sm-row sm-media-row${isRare ? " ga-rare-card" : ""}" style="align-items:flex-start;">
        ${car.image ? `<img class="sm-thumb car" src="${car.image}" alt="" loading="lazy" decoding="async" />` : `<div class="sm-thumb car" style="display:flex;align-items:center;justify-content:center;">${svgIcon("car", 26)}</div>`}
        <div class="sm-flex1">
          <div class="sm-row-top" style="margin-bottom:3px;">
            <span class="sm-row-name" style="display:inline-flex;align-items:center;gap:6px;flex-wrap:wrap;">
              <span>${car.label}${car.appName ? `「${car.appName}」` : ""}</span>
              ${car.plate ? `<span class="ga-plate">${car.plate}</span>` : ""}
            </span>
            <span class="sm-tag">${car.owner}</span>
          </div>
          <div class="sm-row-sub" style="margin-top:0;">停放：${locHtml}${perfParts.length ? " · " + perfParts.join(" · ") : ""}</div>
          ${badges.length ? `<div style="margin-top:4px;display:flex;flex-wrap:wrap;">${badges.join("")}</div>` : ""}
        </div>
      </div>`;
    }).join("");

    const discTags = (vNow.discoveredNames || []).slice(0, 120).map(n => `<span class="sm-tag">${n}</span>`).join("");
    smBody.innerHTML = `
      ${auditBannerHtml}
      ${alertsHtml}
      <div class="sm-sec-title"><span>车库实有载具体检清单 (${filteredCars.length}/${cars.length})</span></div>
      ${pillsHtml}
      <div class="sm-grid">${garHtml || "<div class='sm-row-sub'>当前筛选条件下暂无车辆</div>"}</div>
      ${propsHtml}
      ${unownedHtml}
      <div class="sm-sec-title">已发现载具图鉴 (展示前 120 项 · 总计 ${(vNow.discoveredNames || []).length})</div>
      <div>${discTags || "暂无"}</div>
    `;
    smBody.querySelectorAll("button[data-gaf]").forEach(b => {
      b.onclick = () => { garageAuditFilter = b.dataset.gaf; renderGarageAuditTab(rep, smBody); };
    });
    smBody.querySelectorAll("button[data-gacat]").forEach(b => {
      b.onclick = () => jumpToSaveTarget({ catIds: [Number(b.dataset.gacat)] }, "车库资产");
    });
    smBody.querySelectorAll("button[data-galm]").forEach(b => {
      b.onclick = () => locateLandmarkFromSave(Number(b.dataset.galm), Number(b.dataset.gacid || 10291));
    });
    const fgBtn = document.getElementById("gaFindGaragesBtn");
    if (fgBtn) fgBtn.onclick = () => jumpToSaveTarget({ catIds: [10291] }, "车库资产");
    const uoBtn = document.getElementById("gaToggleUnownedBtn");
    if (uoBtn) uoBtn.onclick = () => { garageUnownedExpanded = !garageUnownedExpanded; renderGarageAuditTab(rep, smBody); };
  }

  async function loadSaveHistory() {
    try {
      const r = await fetch("/api/save-history", { cache: "no-store" });
      const d = await r.json();
      saveHistory = (d && Array.isArray(d.snapshots)) ? d.snapshots : [];
    } catch {
      saveHistory = [];
    }
  }

  async function loadSaveReport() {
    try {
      const [r] = await Promise.all([fetch("/api/save-report", { cache: "no-store" }), loadSaveHistory()]);
      const rep = await r.json();
      if (rep && rep.slot) {
        saveReport = rep;
        categoryFloors = rep.categoryFloors || {};
      }
    } catch {
      saveReport = null;
      categoryFloors = {};
    }
  }

  // ============ 存档同步「进度变化战报」& 历史折线图渲染 ============
  function buildSessionDiffHtml(rep) {
    const d = rep && rep.sessionDiff;
    const snaps = Array.isArray(saveHistory) ? saveHistory : [];
    if (!d && !snaps.length) return "";

    const fmtDelta = (n, suffix = "") => {
      const v = Number(n || 0);
      if (Math.abs(v) < 0.01) return null;
      return `${v > 0 ? "+" : ""}${Number.isInteger(v) ? v : v.toFixed(2)}${suffix}`;
    };

    let kpiHtml = "";
    let detailHtml = "";
    let headSub = "首次存档基线已记录，下次同步存档将自动生成增量战报";

    if (d && d.hasPrev) {
      headSub = `对比上次同步：${d.prevSlot || ""}${d.prevTitle ? `「${d.prevTitle}」` : ""} (${d.prevParsedAt || ""})`;
      if (d.hasAnyChange) {
        const pills = [];
        const ov = fmtDelta(d.overallDelta, "%");
        if (ov) pills.push(`<span class="diff-pill gold">总完成度 ${ov}</span>`);
        const st = fmtDelta(d.storyDelta, "%");
        if (st) pills.push(`<span class="diff-pill">主线 ${st}</span>`);
        if (d.chapterCur && d.chapterPrev && d.chapterCur !== d.chapterPrev) {
          pills.push(`<span class="diff-pill gold">章节 第${d.chapterPrev}章 → 第${d.chapterCur}章</span>`);
        }
        if (d.newLandmarks && d.newLandmarks.length) {
          pills.push(`<span class="diff-pill">新增地图标点 +${d.newLandmarks.length}</span>`);
        }
        if (d.newTrophies && d.newTrophies.length) {
          pills.push(`<span class="diff-pill gold">新解锁成就 +${d.newTrophies.length}</span>`);
        }
        const cc = d.compendiumDelta || {};
        const ccParts = [];
        if (cc.vehicles) ccParts.push(`载具 ${cc.vehicles > 0 ? "+" : ""}${cc.vehicles}`);
        if (cc.weapons) ccParts.push(`武器 ${cc.weapons > 0 ? "+" : ""}${cc.weapons}`);
        if (cc.animals) ccParts.push(`动物 ${cc.animals > 0 ? "+" : ""}${cc.animals}`);
        if (ccParts.length) pills.push(`<span class="diff-pill">图鉴 ${ccParts.join(" · ")}</span>`);
        const pt = fmtDelta(d.playtimeDelta, "h");
        if (pt) pills.push(`<span class="diff-pill">游玩时长 ${pt}</span>`);
        kpiHtml = pills.length ? `<div class="diff-kpis">${pills.join("")}</div>` : "";

        const chunks = [];
        if (d.newTrophies && d.newTrophies.length) {
          chunks.push(`<div style="font-size:11.5px;color:var(--muted);margin-bottom:4px;">新解锁成就：${d.newTrophies.map(t => `<span class="sm-tag partial">${t.name}</span>`).join("")}</div>`);
        }
        if (d.newLandmarks && d.newLandmarks.length) {
          chunks.push(`<div style="font-size:11.5px;color:var(--muted);margin-bottom:4px;">新增同步标点（点击定位）：${d.newLandmarks.slice(0, 10).map(l => `<button class="sm-jump-btn" style="margin:2px 3px 2px 0;" data-difflm="${l.id}">${l.name}</button>`).join("")}</div>`);
        }
        if (d.checklistDeltas && d.checklistDeltas.length) {
          chunks.push(`<div style="font-size:11.5px;color:var(--muted);">清单变动：${d.checklistDeltas.slice(0, 6).map(c => `<span class="sm-tag done">${c.label} ${c.delta > 0 ? "+" : ""}${c.delta}</span>`).join("")}</div>`);
        }
        detailHtml = chunks.join("");
      } else {
        detailHtml = `<div style="font-size:12px;color:var(--muted);">与上次同步快照进度一致（暂无新增点位或成就变动）。</div>`;
      }
    }

    // 历史完成度迷你折线图（>=2 条快照时展示趋势曲线，1 条时展示当前基线）
    let sparkHtml = "";
    if (snaps.length >= 2) {
      const pts = snaps.slice(-14);
      const vals = pts.map(s => Number(s.overallPercent || 0));
      const minV = Math.max(0, Math.min(...vals) - 2);
      const maxV = Math.min(100, Math.max(...vals, minV + 5) + 2);
      const W = 520, H = 56, pad = 8;
      const coords = pts.map((s, i) => {
        const x = pad + (i / Math.max(1, pts.length - 1)) * (W - pad * 2);
        const y = H - pad - ((Number(s.overallPercent || 0) - minV) / Math.max(1, maxV - minV)) * (H - pad * 2);
        return [x, y, s];
      });
      const poly = coords.map(c => `${c[0].toFixed(1)},${c[1].toFixed(1)}`).join(" ");
      const area = `${coords[0][0].toFixed(1)},${H - pad} ${poly} ${coords[coords.length - 1][0].toFixed(1)},${H - pad}`;
      const dots = coords.map(c => `<circle cx="${c[0].toFixed(1)}" cy="${c[1].toFixed(1)}" r="3" fill="var(--gold)"><title>${c[2].parsedAt} · ${c[2].overallPercent}% (第${c[2].chapter || "-"}章)</title></circle>`).join("");
      sparkHtml = `
        <div class="diff-spark-wrap">
          <div style="display:flex;justify-content:space-between;font-size:11px;color:var(--muted);margin-bottom:3px;">
            <span>历史完成度曲线（最近 ${pts.length} 次快照）</span>
            <span>${vals[0].toFixed(1)}% → <b style="color:var(--gold);">${vals[vals.length - 1].toFixed(1)}%</b></span>
          </div>
          <svg viewBox="0 0 ${W} ${H}" style="width:100%;height:54px;display:block;">
            <polygon points="${area}" fill="var(--active-bg)" opacity="0.55" />
            <polyline points="${poly}" fill="none" stroke="var(--gold)" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" />
            ${dots}
          </svg>
        </div>`;
    }

    return `
      <div class="ov-panel${d && d.hasAnyChange ? " diff" : ""}">
        <div class="ov-panel-head">
          <span class="ov-panel-title">${lineIco("zap", "sm")}本次存档同步战报</span>
          <span style="font-size:11px;color:var(--muted);">${headSub}</span>
        </div>
        ${kpiHtml}${detailHtml}${sparkHtml}
      </div>`;
  }

  // ============ 主线章节进度 & 易错过内容（Missable）预警 ============
  const CURATED_MISSABLES = [
    {
      minCh: 1, maxCh: 4,
      title: "第 1–4 章限定易错过收集（服饰 / 收藏卡 / 武器）",
      desc: "马西索雪茄、章节限定收藏卡、露西娅/唐尼太阳镜、安迪夹克、锈锚服饰与唐尼手枪等仅在对应章节任务内可获取，推进主线前建议核对。",
      guideId: "chapter_missables", stepIdx: 0,
    },
    {
      minCh: 2, maxCh: 4,
      title: "「失踪人口」支线最终阶段务必单人前往",
      desc: "触发步骤 7 时切勿双人同行，否则同伴会直接阻止绑架导致任务提前结束并错过后续奖励。",
      guideId: "missing_persons", stepIdx: 6,
    },
    {
      minCh: 2, maxCh: 5,
      title: "无追踪器隐藏超跑（皇家红宝石艾梅鲁斯等）",
      desc: "第一章带追踪器不可存车库，从第 2 章起追踪器拆除，可直接开回车库永久入库。",
      guideId: "no_tracker_hidden_vehicles", stepIdx: 0,
    },
    {
      minCh: 3, maxCh: 5,
      title: "第 3 章切割工具解锁：19 辆集装箱隐藏载具",
      desc: "进入第 3 章获得切割工具后即可全岛开启 19 个隐藏集装箱收集稀有载具。",
      guideId: "container_hidden_vehicles_19", stepIdx: 0,
    },
    {
      minCh: 5, maxCh: 5,
      title: "第 5 章通关后解锁内容与终局奖励",
      desc: "通关后解锁 100% 完成度收尾、作弊码、感情锁定与布雷特终局车库等奖励。",
      guideId: "postgame_unlocks_garage", stepIdx: 0,
    },
  ];

  function buildChapterMissableHtml(rep) {
    const prof = (rep && rep.profile) || {};
    const curCh = Number(prof.chapter || 0);
    const chapters = Array.isArray(prof.chapters) && prof.chapters.length
      ? prof.chapters
      : [1, 2, 3, 4, 5].map(n => ({ n, done: 0, of: 0, optionalDone: 0, optionalOf: 0 }));

    const nodesHtml = chapters.map(ch => {
      const isDone = ch.of > 0 && ch.done >= ch.of;
      const isCur = ch.n === curCh || (!isDone && ch.done > 0);
      const cls = isDone ? "done" : (isCur ? "cur" : "");
      const optMiss = (ch.optionalOf || 0) > (ch.optionalDone || 0);
      const optHtml = ch.optionalOf > 0
        ? `<div class="ch-node-opt" style="color:${optMiss ? "#ff8590" : "var(--green)"};">可选 ${ch.optionalDone}/${ch.optionalOf}</div>`
        : `<div class="ch-node-sub">无可选支线</div>`;
      return `<div class="ch-node ${cls}">
        <div class="ch-node-num">第 ${ch.n} 章${isDone ? " ✓" : (isCur ? " · 进行中" : "")}</div>
        <div class="ch-node-sub">主线 ${ch.done}/${ch.of || "-"}</div>
        ${optHtml}
      </div>`;
    }).join("");

    const alerts = [];
    // 1. 直接检测当前存档各章节中尚未完成的可选支线任务
    for (const ch of chapters) {
      const remOpt = (ch.optionalOf || 0) - (ch.optionalDone || 0);
      if (remOpt > 0 && ch.n <= Math.max(curCh, 1)) {
        const isPast = curCh > ch.n;
        alerts.push({
          urgent: true,
          tag: isPast ? `第${ch.n}章遗漏` : `第${ch.n}章待清`,
          tagCls: "urgent",
          title: `第 ${ch.n} 章仍有 ${remOpt} 个未完成可选任务`,
          desc: isPast ? "该章节主线已推进，若已错过可在通关后或读旧档补全。" : "建议在推进至下一章前优先清理当前章节的可选任务，避免错过！",
          guideId: "chapter_missables",
          stepIdx: 0,
        });
      }
    }
    // 2. 结合当前章节匹配核心易错过与阶段解锁攻略
    for (const m of CURATED_MISSABLES) {
      let tag = "留意", tagCls = "ok", urgent = false;
      if (curCh > 0) {
        if (curCh < m.minCh) { tag = `第${m.minCh}章解锁`; tagCls = "later"; }
        else if (curCh <= m.maxCh && m.maxCh <= 4) { tag = "易错过预警"; tagCls = "urgent"; urgent = true; }
        else { tag = "当前可做"; tagCls = "ok"; }
      }
      alerts.push({ ...m, tag, tagCls, urgent });
    }

    const alertsHtml = alerts.map(a => `
      <div class="miss-row${a.urgent ? " urgent" : ""}">
        <div style="min-width:0;flex:1;">
          <div style="font-size:12px;font-weight:700;color:var(--text-strong);margin-bottom:2px;">
            <span class="miss-tag ${a.tagCls}">${a.tag}</span>${a.title}
          </div>
          <div style="font-size:11px;color:var(--muted);line-height:1.45;">${a.desc}</div>
        </div>
        ${a.guideId ? `<button class="sm-jump-btn" data-missguide="${a.guideId}" data-missstep="${a.stepIdx || 0}">${lineIco("route", "sm")}看攻略</button>` : ""}
      </div>`).join("");

    return `
      <div class="ov-panel warn">
        <div class="ov-panel-head">
          <span class="ov-panel-title">${lineIco("warn", "sm")}主线章节进度 & 易错过内容预警</span>
          <span style="font-size:11px;color:var(--gold);font-weight:700;">当前：第 ${curCh || "-"} 章</span>
        </div>
        <div class="ch-stepper">${nodesHtml}</div>
        <div class="miss-list">${alertsHtml}</div>
      </div>`;
  }

