  // ============ 存档总览清单 & 成就/奖杯 → 地图分类「一键清剩余点」映射 ============
  const CARD_CAT_IDS = [10375,10376,10377,10378,10379,10380,10381,10382,10383,10384,10385,10386,10387,10388,10389,10390,10391,10392];
  const SCAN_CAT_IDS = [10292, 10294, 10293, 10368, 10373];
  const ACTIVITY_CAT_IDS = [10313, 10314, 10315, 10317, 10318, 10319, 10322, 10323, 10369, 10370];

  const CHECKLIST_JUMP_MAP = {
    "可选任务/支线完成": { catIds: [10359, 10360] },
    "帮派作业点清除": { catIds: [10285] },
    "银行差事全清": { catIds: [10286, 10287] },
    "银行金库攻破": { catIds: [10286, 10287] },
    "发薪日贷款差事": { catIds: [10288] },
    "珠宝/典当行差事": { catIds: [10289, 10336] },
    "便利店/小店打劫": { catIds: [10346] },
    "肯顿宝藏套装": { catIds: [10298, 10393] },
    "收藏卡套装集齐": { catIds: CARD_CAT_IDS },
    "AI 爽窥扫描": { catIds: SCAN_CAT_IDS },
    "水下发现": { catIds: [10295] },
    "杂志/书籍/漫画": { catIds: [10299, 10300] },
    "冥想点完成": { catIds: [10302] },
    "火烈鸟摧毁 / 独特歌单 (1)": { catIds: [10303] },
    "火烈鸟摧毁 / 独特歌单 (2)": { catIds: [10367] },
    "造型/手表发现": { catIds: [10304] },
    "独特竞速赛获胜": { catIds: [10313] },
    "竞速挑战金牌": { catIds: [10313] },
    "靶场挑战金牌": { catIds: [10314] },
    "街机电子游戏体验": { catIds: [10370] },
    "台球对手击败": { catIds: [10369] },
    "迷你高尔夫场地体验": { catIds: [10319] },
    "篮球框投篮": { catIds: [10310] },
    "无人机计时赛": { catIds: [10315] },
    "特技跳跃": { catIds: [10316, 10312] },
    "布雷特目标牌组": { catIds: [10374] },
    "基础载具图鉴": { compendiumTab: "vehicles" },
    "标准武器图鉴": { compendiumTab: "weapons" },
    "动物图鉴": { compendiumTab: "animals" },
  };

  const TROPHY_JUMP_MAP = {
    stick_fiddler: { catIds: [10370] },
    fair_game: { catIds: [10374] },
    whip_it_good: { compendiumTab: "vehicles" },
    cunning_stunts: { catIds: [10316, 10312] },
    top_fun: { catIds: [10315] },
    earn_cash_not_kudos: { catIds: [10313] },
    positive_mental_attitude: { catIds: [10302] },
    maximum_withdrawal: { catIds: [10286, 10287] },
    the_shootist: { catIds: [10314] },
    baited_my_tackle: { catIds: [10322] },
    this_was_no_boat_accident: { catIds: [10298] },
    strangers_and_freaks: { catIds: [10360, 10359] },
    supply_and_demand: { catIds: [10282] },
    dont_touch_my_deck: { catIds: CARD_CAT_IDS },
    you_wainker: { catIds: SCAN_CAT_IDS },
    retail_therapy: { catIds: [10346] },
    sneakthief: { catIds: [10289] },
    pest_control: { catIds: [10285] },
    little_boxes: { catIds: [10291] },
    master_of_none: { catIds: ACTIVITY_CAT_IDS },
    the_truth_is_out_there: { catIds: [10362] },
  };

  function jumpToSaveTarget(target, label) {
    if (!target) return;
    if (target.compendiumTab) {
      closeAnimated(saveModal);
      openCompendiumModal(target.compendiumTab);
      return;
    }
    const validIds = new Set();
    if (mapData && mapData.groups) {
      for (const g of mapData.groups) for (const c of g.catalogs) validIds.add(c.id);
    }
    const cats = (target.catIds || []).filter(id => validIds.has(id));
    if (!cats.length) {
      showHotkeyToast("地图暂无该项对应的分类点位");
      return;
    }
    closeAnimated(saveModal);
    closeAnimated(detailPopup);
    searchHighlightIds = null;
    selectedCats.clear();
    for (const id of cats) selectedCats.add(id);
    saveSelectedCats();
    statusFilter = "todo";
    document.querySelectorAll("#statusSeg .seg-btn").forEach(b => b.classList.toggle("active", b.dataset.mode === "todo"));
    renderCatalogSidebar();
    const todoList = allLandmarks.filter(lm => selectedCats.has(lm.cid) && !collected.has(lm.id));
    const allInCats = allLandmarks.filter(lm => selectedCats.has(lm.cid));
    if (todoList.length) {
      fitLandmarks(todoList);
      showHotkeyToast(`已切至「${label}」剩余 ${todoList.length} 点 · 按 P 可规划扫图路线`);
    } else if (allInCats.length) {
      statusFilter = "all";
      document.querySelectorAll("#statusSeg .seg-btn").forEach(b => b.classList.toggle("active", b.dataset.mode === "all"));
      fitLandmarks(allInCats);
      showHotkeyToast(`「${label}」地图标点已全部完成（共 ${allInCats.length} 点）`);
    }
    needsRender = true;
  }

  function svgIcon(kind, size = 16) {
    const map = {
      xbox: `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="currentColor"><path d="M12 2a10 10 0 1 0 10 10A10 10 0 0 0 12 2zm4.8 4.4c1.3 1.4 2.1 3.3 2.1 5.4 0 1.4-.4 2.8-1 3.9-.6-1.9-2.2-4.6-4.2-6.7 1.1-1.1 2.2-2 3.1-2.6zM12 4.1c1.3 0 2.5.3 3.6.9-.9.6-2 1.5-3.6 3-1.6-1.5-2.7-2.4-3.6-3 1.1-.6 2.3-.9 3.6-.9zM7.2 6.4c.9.6 2 1.5 3.1 2.6-2 2.1-3.6 4.8-4.2 6.7-.6-1.1-1-2.5-1-3.9 0-2.1.8-4 2.1-5.4zM12 19.9c-1.8 0-3.4-.6-4.7-1.6.7-2 2.5-4.8 4.7-6.8 2.2 2 4 4.8 4.7 6.8-1.3 1-2.9 1.6-4.7 1.6z"/></svg>`,
      trophy: `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="currentColor"><path d="M19 5h-2V3H7v2H5c-1.1 0-2 .9-2 2v1c0 2.55 1.92 4.63 4.39 4.94.63 1.5 1.98 2.63 3.61 2.96V19H7v2h10v-2h-4v-3.1c1.63-.33 2.98-1.46 3.61-2.96C19.08 12.63 21 10.55 21 8V7c0-1.1-.9-2-2-2zM5 8V7h2v3.82C5.84 10.4 5 9.3 5 8zm14 0c0 1.3-.84 2.4-2 2.82V7h2v1z"/></svg>`,
      health: `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="#ff6b81"><path d="M12 21.35l-1.45-1.32C5.4 15.36 2 12.28 2 8.5 2 5.42 4.42 3 7.5 3c1.74 0 3.41.81 4.5 2.09C13.09 3.81 14.76 3 16.5 3 19.58 3 22 5.42 22 8.5c0 3.78-3.4 6.86-8.55 11.54L12 21.35z"/></svg>`,
      stamina: `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="#f5c542"><path d="M7 2v11h3v9l7-12h-4l4-8z"/></svg>`,
      focus: `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="#70e1f5"><path d="M12 4.5C7 4.5 2.73 7.61 1 12c1.73 4.39 6 7.5 11 7.5s9.27-3.11 11-7.5c-1.73-4.39-6-7.5-11-7.5zM12 17a5 5 0 1 1 0-10 5 5 0 0 1 0 10zm0-8a3 3 0 1 0 0 6 3 3 0 0 0 0-6z"/></svg>`,
      workout: `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="#ffa94d"><path d="M20.57 14.86L22 13.43 20.57 12 17 15.57 8.43 7 12 3.43 10.57 2 9.14 3.43 7.71 2 5.57 4.14 4.14 2.71 2.71 4.14l1.43 1.43L2 7.71l1.43 1.43L2 10.57 3.43 12 7 8.43 15.57 17 12 20.57 13.43 22l1.43-1.43L16.29 22l2.14-2.14 1.43 1.43 1.43-1.43-1.43-1.43L22 16.29z"/></svg>`,
      meditate: `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="#a29bfe"><path d="M12 4a2 2 0 1 0 0 4 2 2 0 0 0 0-4zm7 12c-1.5 0-2.8-.6-3.8-1.5L13.5 13H15v-2h-6v2h1.5l-1.7 1.5C7.8 15.4 6.5 16 5 16v2c2.1 0 4-.9 5.3-2.3L12 14.2l1.7 1.5C15 17.1 16.9 18 19 18v-2z"/></svg>`,
      money: `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="#6ad391"><path d="M11.8 10.9c-2.27-.59-3-1.2-3-2.15 0-1.09 1.01-1.85 2.7-1.85 1.78 0 2.44.85 2.5 2.1h2.21c-.07-1.72-1.12-3.3-3.21-3.81V3h-3v2.16c-1.94.42-3.5 1.68-3.5 3.61 0 2.31 1.91 3.46 4.7 4.13 2.5.6 3 1.48 3 2.41 0 .69-.49 1.79-2.7 1.79-2.06 0-2.87-.92-2.98-2.1h-2.2c.12 2.19 1.76 3.42 3.68 3.83V21h3v-2.15c1.95-.37 3.5-1.5 3.5-3.55 0-2.84-2.43-3.81-4.7-4.4z"/></svg>`,
      weapon: `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="#b8c0d2"><path d="M2 7h15l2 2h3v3h-3l-2 1h-4l-1.5 5H8l1.2-5H6l-1 2H2V7z"/></svg>`,
      car: `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="#f0c05a"><path d="M18.92 6.01C18.72 5.42 18.16 5 17.5 5h-11c-.66 0-1.21.42-1.42 1.01L3 12v8a1 1 0 0 0 1 1h1a1 1 0 0 0 1-1v-1h12v1a1 1 0 0 0 1 1h1a1 1 0 0 0 1-1v-8l-2.08-5.99zM6.5 16a1.5 1.5 0 1 1 0-3 1.5 1.5 0 0 1 0 3zm11 0a1.5 1.5 0 1 1 0-3 1.5 1.5 0 0 1 0 3zM5 11l1.5-4.5h11L19 11H5z"/></svg>`,
    };
    return map[kind] || map.trophy;
  }

  function skillIconKey(id) {
    if (id.includes("health")) return "health";
    if (id.includes("stamina")) return "stamina";
    if (id.includes("focus")) return "focus";
    if (id.includes("workout")) return "workout";
    return "meditate";
  }

  function renderSaveModalBody() {
    const smBody = document.getElementById("smBody");
    const rep = saveReport;

    // 无论是否已有存档，先更新顶部标题，并优先响应「提取与导入」页签
    if (!rep || !rep.slot) {
      document.getElementById("smTitle").textContent = "存档档案";
      document.getElementById("smSub").textContent = "尚未导入主机存档";
    } else {
      const isXboxHdr = (rep.platform || "xbox") === "xbox";
      document.getElementById("smTitle").textContent = `${isXboxHdr ? "Xbox" : "PS5"} 存档档案：${rep.slot}「${rep.title}」`;
      document.getElementById("smSub").textContent =
        `官方总完成度 ${rep.overallPercent}% | 主线 ${rep.storyPercent}% | 精准点位 ${rep.mappedToMapCount} 个 + 保底计数 ${Object.keys(rep.categoryFloors || {}).length} 类 | ${rep.parsedAt}`;
    }

    if (activeSaveTab === "extract") {
      renderExtractTab();
      return;
    }

    if (!rep || !rep.slot) {
      smBody.innerHTML = `
        <div style="text-align:center;padding:36px 16px;">
          <div style="font-size:15px;font-weight:600;color:var(--text-strong);margin-bottom:8px;">尚未导入主机存档</div>
          <div style="color:var(--muted);font-size:13px;margin-bottom:18px;">
            导入 Xbox / PS5 存档后，即可查看官方总完成度、角色金钱属性、成就奖杯、武器、载具与衣柜，并自动同步地图点位进度。
          </div>
          <button class="sm-btn-xbox" id="btnGotoExtract" style="max-width:260px;margin:0 auto;">${lineIco("cloudDown", "sm")}<span>前往提取与导入存档</span></button>
        </div>`;
      const goBtn = document.getElementById("btnGotoExtract");
      if (goBtn) goBtn.onclick = () => openSaveModal("extract");
      return;
    }
    const isXbox = (rep.platform || "xbox") === "xbox";

    if (activeSaveTab === "overview") {
      const diffHtml = buildSessionDiffHtml(rep);
      const chapterMissHtml = buildChapterMissableHtml(rep);
      const checklist = rep.checklist || [];
      const rows = checklist.map((row, idx) => {
        const valStr = row.unit === "percent" ? `${Number(row.value).toFixed(1)}%` : (row.of ? `${row.value} / ${row.of}` : `${row.value}`);
        const jmp = CHECKLIST_JUMP_MAP[row.label];
        const jmpHtml = (!row.done && jmp)
          ? `<button class="sm-jump-btn" data-ovjmp="${idx}" title="${jmp.compendiumTab ? "前往对应图鉴查看缺项" : "关闭弹窗并仅展示该项未完成地图点位"}">${jmp.compendiumTab ? lineIco("book", "sm") + "看图鉴" : lineIco("pin", "sm") + "清剩余点"}</button>`
          : "";
        return `<div class="sm-row${row.done ? " done" : ""}">
          <div class="sm-row-top">
            <span class="sm-row-name">${row.label}</span>
            <span style="display:inline-flex;align-items:center;gap:6px;flex-shrink:0;">
              <span class="sm-row-val">${valStr} (${row.percent}%)</span>
              ${jmpHtml}
            </span>
          </div>
          <div class="prog-track thin" style="margin:0;"><div class="prog-fill" style="width:${Math.min(100, row.percent)}%"></div></div>
        </div>`;
      }).join("");
      smBody.innerHTML = `${diffHtml}${chapterMissHtml}<div class="sm-sec-title"><span>官方 100% 完成度清单</span></div><div class="sm-grid">${rows}</div>`;
      smBody.querySelectorAll("button[data-ovjmp]").forEach(btn => {
        btn.onclick = (ev) => {
          ev.stopPropagation();
          const row = checklist[Number(btn.dataset.ovjmp)];
          if (row) jumpToSaveTarget(CHECKLIST_JUMP_MAP[row.label], row.label);
        };
      });
      smBody.querySelectorAll("button[data-missguide]").forEach(btn => {
        btn.onclick = async (ev) => {
          ev.stopPropagation();
          const gid = btn.dataset.missguide;
          const stepIdx = Number(btn.dataset.missstep || 0);
          closeAnimated(saveModal);
          await openGuideDrawer();
          const g = guidesCatalog.find(x => x.id === gid);
          if (g) {
            openSpecificGuide(g, stepIdx <= 0);
            if (stepIdx > 0) selectGuideStep(stepIdx, true);
          }
        };
      });
      smBody.querySelectorAll("button[data-difflm]").forEach(btn => {
        btn.onclick = (ev) => {
          ev.stopPropagation();
          const lid = Number(btn.dataset.difflm);
          const lm = allLandmarks.find(x => x.id === lid);
          if (!lm) return;
          closeAnimated(saveModal);
          selectedCats.add(lm.cid);
          saveSelectedCats();
          renderCatalogSidebar();
          openDetail(lm, true);
        };
      });
      return;
    }

    if (activeSaveTab === "character") {
      const p = rep.profile || {};
      const pt = p.playtimeHours || {};
      const charsHtml = `<div class="sm-grid" style="margin-bottom:10px;">
        <div class="sm-char-banner">
          <img class="sm-avatar" src="/api/sg-art/lucia-avatar-256.webp" alt="露西亚" />
          <div class="sm-flex1">
            <div class="sm-row-name" style="font-size:14px;">露西亚 (Lucia)</div>
            <div class="sm-row-sub">游玩时长：<b>${pt.lucia || 0} 小时</b> · 衣柜：${(rep.wardrobe && rep.wardrobe.lucia && rep.wardrobe.lucia.ownedClothing) || 0} 件</div>
          </div>
        </div>
        <div class="sm-char-banner">
          <img class="sm-avatar" src="/api/sg-art/jason-avatar-256.webp" alt="杰森" />
          <div class="sm-flex1">
            <div class="sm-row-name" style="font-size:14px;">杰森 (Jason)</div>
            <div class="sm-row-sub">游玩时长：<b>${pt.jason || 0} 小时</b> · 衣柜：${(rep.wardrobe && rep.wardrobe.jason && rep.wardrobe.jason.ownedClothing) || 0} 件</div>
          </div>
        </div>
      </div>`;
      const kpis = `<div class="sm-grid-3">
        <div class="sm-kpi"><div class="sm-kpi-num">${pt.total || 0} 小时</div><div class="sm-kpi-lbl">累计游玩时长</div></div>
        <div class="sm-kpi"><div class="sm-kpi-num">${p.distanceKm || 0} km</div><div class="sm-kpi-lbl">累计行程距离</div></div>
        <div class="sm-kpi"><div class="sm-kpi-num">第 ${p.chapter || "-"} 章</div><div class="sm-kpi-lbl">已销赃载具 ${p.vehiclesFencedCount || 0} 辆</div></div>
      </div>`;
      const earnHtml = (p.earnings || []).map(e => `
        <div class="sm-row sm-media-row">
          <div class="sm-svg-ico">${svgIcon("money", 18)}</div>
          <div class="sm-flex1">
            <div class="sm-row-top"><span class="sm-row-name">${e.label}</span><span class="sm-row-val">${fmtMoney(e.total)}</span></div>
            <div class="sm-row-sub">露西亚 ${fmtMoney(e.lucia)} &nbsp;|&nbsp; 杰森 ${fmtMoney(e.jason)}</div>
          </div>
        </div>`).join("");
      const fenceHtml = (p.fenced || []).map(f => `
        <div class="sm-row${f.total >= f.target && f.target > 0 ? " done" : ""}">
          <div class="sm-row-top"><span class="sm-row-name">${f.label}</span><span class="sm-row-val">${fmtMoney(f.total)} / ${fmtMoney(f.target)}</span></div>
          <div class="sm-row-sub">露西亚 ${fmtMoney(f.lucia)} &nbsp;|&nbsp; 杰森 ${fmtMoney(f.jason)}</div>
        </div>`).join("");
      const renderSkillList = (whoKey) => (p.skills || []).map(s => `
        <div class="sm-row sm-media-row">
          <div class="sm-svg-ico">${svgIcon(skillIconKey(s.id), 17)}</div>
          <div class="sm-flex1">
            <div class="sm-row-top" style="margin:0;"><span class="sm-row-name">${s.label}</span><span class="sm-row-val">${s[whoKey] ?? 0}</span></div>
          </div>
        </div>`).join("");
      const splitSkillsHtml = `
        <div class="sm-grid" style="align-items:start;">
          <div>
            <div class="sm-char-banner" style="margin-bottom:8px;padding:7px 10px;">
              <img class="sm-avatar" style="width:30px;height:30px;" src="/api/sg-art/lucia-avatar-256.webp" alt="露西亚" />
              <div class="sm-row-name">露西亚 (Lucia) 属性与训练</div>
            </div>
            <div style="display:flex;flex-direction:column;gap:8px;">${renderSkillList("lucia")}</div>
          </div>
          <div>
            <div class="sm-char-banner" style="margin-bottom:8px;padding:7px 10px;">
              <img class="sm-avatar" style="width:30px;height:30px;" src="/api/sg-art/jason-avatar-256.webp" alt="杰森" />
              <div class="sm-row-name">杰森 (Jason) 属性与训练</div>
            </div>
            <div style="display:flex;flex-direction:column;gap:8px;">${renderSkillList("jason")}</div>
          </div>
        </div>`;
      smBody.innerHTML = `${charsHtml}${kpis}<div class="sm-sec-title">金钱收入统计</div><div class="sm-grid">${earnHtml}</div><div class="sm-sec-title">黑市销赃进度</div><div class="sm-grid">${fenceHtml}</div><div class="sm-sec-title">角色属性与训练（双主角分开展示）</div>${splitSkillsHtml}`;
      return;
    }

    if (activeSaveTab === "trophies") {
      const tr = rep.trophies || { summary: {}, items: [] };
      const gradeCN = { platinum: "白金", gold: "黄金", silver: "白银", bronze: "青铜" };
      const gradeColor = { platinum: "#9be7ff", gold: "#f5c542", silver: "#d5dce8", bronze: "#e09c69" };
      const stateCN = { done: "已解锁", partial: "进行中", none: "未开始", untracked: isXbox ? "Xbox 主机统计" : "PS5 主机统计" };

      let pills = "";
      let filtered = tr.items;
      if (isXbox) {
        const filters = [
          ["all", `全部成就 (${tr.items.length})`],
          ["done", `已解锁 (${tr.items.filter(x => x.state === "done").length})`],
          ["partial", `进行中 (${tr.items.filter(x => x.state === "partial").length})`],
          ["none", "未开始"],
        ];
        if (!filters.some(f => f[0] === trophyGradeFilter)) trophyGradeFilter = "all";
        pills = filters.map(([k, lbl]) =>
          `<button class="sm-pill${trophyGradeFilter === k ? " active" : ""}" data-g="${k}">${lbl}</button>`
        ).join("");
        filtered = tr.items.filter(t => trophyGradeFilter === "all" || t.state === trophyGradeFilter);
      } else {
        pills = ["all", "platinum", "gold", "silver", "bronze"].map(g =>
          `<button class="sm-pill${trophyGradeFilter === g ? " active" : ""}" data-g="${g}">${g === "all" ? `全部奖杯 (${tr.items.length})` : gradeCN[g]}</button>`
        ).join("");
        filtered = tr.items.filter(t => trophyGradeFilter === "all" || t.grade === trophyGradeFilter);
      }

      const list = filtered.map(t => {
        const d = t.detail;
        const pct = d && d.of ? Math.min(100, (d.value / d.of) * 100) : (t.state === "done" ? 100 : 0);
        const detailStr = d ? `${d.unit === "percent" ? Number(d.value).toFixed(1) + "%" : d.value + " / " + d.of}` : stateCN[t.state] || t.state;
        const cls = t.state === "done" ? "done" : (t.state === "partial" ? "partial" : "");
        const icoHtml = t.icon
          ? `<img class="sm-trophy-ico" src="${t.icon}" alt="" loading="lazy" decoding="async" />`
          : (isXbox
              ? `<div class="sm-svg-ico ${t.state === "done" ? "done" : "xbox"}">${svgIcon("xbox", 16)}</div>`
              : `<div class="sm-svg-ico" style="color:${gradeColor[t.grade] || "#ccc"};">${svgIcon("trophy", 16)}</div>`);
        const badgePrefix = isXbox
          ? `<span class="sm-gscore">${t.gamerScore || 0}G</span>`
          : `<span class="sm-tag" style="color:${gradeColor[t.grade] || "#ccc"};">${gradeCN[t.grade] || t.grade}</span>`;
        const rateText = t.earnedRate ? ` · 全球达成率 ${t.earnedRate}` : "";
        const tJmp = TROPHY_JUMP_MAP[t.id];
        const tJmpHtml = (t.state !== "done" && tJmp)
          ? `<button class="sm-jump-btn" data-trjmp="${t.id}" title="${tJmp.compendiumTab ? "前往对应图鉴查看缺项" : "前往地图筛出该成就对应未完成点位"}">${tJmp.compendiumTab ? lineIco("book", "sm") + "看图鉴" : lineIco("pin", "sm") + "去清图"}</button>`
          : "";
        return `<div class="sm-row${t.state === "done" ? " done" : ""} sm-media-row">
          ${icoHtml}
          <div class="sm-flex1">
            <div class="sm-row-top">
              <span class="sm-row-name">${badgePrefix}${t.name}</span>
              <span style="display:inline-flex;align-items:center;gap:6px;flex-shrink:0;">
                ${tJmpHtml}
                <span class="sm-tag ${cls}">${detailStr}</span>
              </span>
            </div>
            <div class="sm-row-sub">${t.req}${rateText}</div>
            ${d ? `<div class="prog-track thin" style="margin:6px 0 0;"><div class="prog-fill" style="width:${pct.toFixed(1)}%"></div></div>` : ""}
          </div>
        </div>`;
      }).join("");
      smBody.innerHTML = `<div class="sm-filter-bar">${pills}</div><div class="sm-grid">${list}</div>`;
      smBody.querySelectorAll(".sm-pill").forEach(b => {
        b.onclick = () => { trophyGradeFilter = b.dataset.g; renderSaveModalBody(); };
      });
      smBody.querySelectorAll("button[data-trjmp]").forEach(btn => {
        btn.onclick = (ev) => {
          ev.stopPropagation();
          const tid = btn.dataset.trjmp;
          const item = filtered.find(x => x.id === tid);
          jumpToSaveTarget(TROPHY_JUMP_MAP[tid], item ? item.name : tid);
        };
      });
      return;
    }

    if (activeSaveTab === "weapons") {
      const w = rep.weapons || {};
      const ownedHtml = (w.owned || []).map(item => `
        <div class="sm-row sm-media-row">
          ${item.image ? `<img class="sm-thumb" src="${item.image}" alt="" />` : `<div class="sm-thumb" style="display:flex;align-items:center;justify-content:center;">${svgIcon("weapon", 26)}</div>`}
          <div class="sm-flex1">
            <div class="sm-row-top"><span class="sm-row-name">${item.label}</span><span class="sm-tag">${item.owner}</span></div>
            <div class="sm-row-sub">${item.kind || item.type || "装备 / 武器"}</div>
          </div>
        </div>`).join("");
      const discTags = (w.discoveredNames || []).map(n => `<span class="sm-tag done">${n}</span>`).join("");
      smBody.innerHTML = `
        <div class="sm-grid"><div class="sm-kpi"><div class="sm-kpi-num">${w.ownedCount || 0}</div><div class="sm-kpi-lbl">角色当前持有武器</div></div>
        <div class="sm-kpi"><div class="sm-kpi-num">${w.compendiumDiscovered || 0} / ${w.compendiumTotal || 0}</div><div class="sm-kpi-lbl">武器图鉴已发现</div></div></div>
        <div class="sm-sec-title">当前持有武器清单</div><div class="sm-grid">${ownedHtml}</div>
        <div class="sm-sec-title">已解锁武器图鉴 (${(w.discoveredNames || []).length})</div><div>${discTags || "暂无"}</div>`;
      return;
    }

    if (activeSaveTab === "vehicles") {
      renderGarageAuditTab(rep, smBody);
      return;
    }

    if (activeSaveTab === "wardrobe") {
      const wd = rep.wardrobe || {};
      const lu = wd.lucia || {};
      const ja = wd.jason || {};
      const renderChar = (name, avatar, obj) => {
        const cats = (obj.categories || []).map(([k, cnt]) => `<span class="sm-tag">${k} ${cnt}</span>`).join("");
        return `<div class="sm-row">
          <div class="sm-media-row" style="margin-bottom:8px;">
            <img class="sm-avatar" src="${avatar}" alt="${name}" />
            <div class="sm-flex1">
              <div class="sm-row-top"><span class="sm-row-name">${name} 衣柜</span><span class="sm-row-val">${obj.ownedClothing || 0} 件服饰</span></div>
              <div class="sm-row-sub">背包物品总数 ${obj.totalInventoryItems || 0}</div>
            </div>
          </div>
          <div>${cats}</div>
        </div>`;
      };
      const brands = Object.entries(wd.watchBrands || {}).map(([b, cnt]) => `<span class="sm-tag partial">${b}：${cnt}</span>`).join("");
      smBody.innerHTML = `
        <div class="sm-grid-3">
          <div class="sm-kpi"><div class="sm-kpi-num">${lu.ownedClothing || 0}</div><div class="sm-kpi-lbl">露西亚已拥有服装</div></div>
          <div class="sm-kpi"><div class="sm-kpi-num">${ja.ownedClothing || 0}</div><div class="sm-kpi-lbl">杰森已拥有服装</div></div>
          <div class="sm-kpi"><div class="sm-kpi-num">${wd.watchesFound || 0} / ${wd.watchesTotal || 34}</div><div class="sm-kpi-lbl">奢侈手表发现</div></div>
        </div>
        <div class="sm-sec-title">角色衣柜明细 (总目录 ${wd.catalogTotal || 0} 件)</div>
        <div class="sm-grid">${renderChar("露西亚", "/api/sg-art/lucia-avatar-256.webp", lu)}${renderChar("杰森", "/api/sg-art/jason-avatar-256.webp", ja)}</div>
        <div class="sm-sec-title">奢侈手表品牌</div><div>${brands || "暂无"}</div>`;
      return;
    }

    if (activeSaveTab === "extract") {
      renderExtractTab();
    }
  }

  let extractPollTimer = null;

  async function renderExtractTab() {
    const smBody = document.getElementById("smBody");
    const desktopCardsHtml = isAndroid
      ? `<div class="sm-action-card xbox">
          <div class="sm-row-top" style="margin:0;">
            <span class="sm-row-name" style="color:var(--green);display:flex;align-items:center;gap:6px;">${lineIco("phone", "sm")} 手机离线存档解析${peerConfig.peerUrl ? " · 已连电脑" : ""}</span>
            <span class="sm-tag" id="xboxKeyBadge">检测密钥...</span>
          </div>
          <div class="sm-row-sub" style="margin:0;">支持纯离线解析导入的 .zip 迁移包、Xbox（.asav / SARC*）与 PS5（.jsav / memory.dat）存档${peerConfig.peerUrl ? "，也可直接从已连接的电脑端一键拉取存档。" : "。"}</div>
          <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:4px;">
            ${peerConfig.peerUrl ? `<button class="sm-btn-ps5" id="btnExPeerPull" style="flex:1;">${lineIco("download", "sm")}<span class="btn-lbl">拉取电脑最新存档</span></button><button class="dp-mini-btn" id="btnExPeerList" style="color:var(--gold);border-color:var(--active-border);">${lineIco("list", "sm")}<span class="btn-lbl">选择电脑存档</span></button>` : ""}
            <button class="dp-mini-btn" id="btnFetchKeys" style="display:none;">${lineIco("key", "sm")}<span class="btn-lbl">联网获取 Xbox 解密密钥</span></button>
          </div>
          <div id="exPeerSaveList" style="display:none;max-height:170px;overflow-y:auto;flex-direction:column;gap:6px;margin-top:6px;"></div>
        </div>`
      : `<div class="sm-grid">
          <div class="sm-action-card xbox">
            <div class="sm-row-top" style="margin:0;">
              <span class="sm-row-name" style="color:#7ae868;display:flex;align-items:center;gap:6px;">${svgIcon("xbox", 16)} Xbox 云端一键提取</span>
              <span class="sm-tag" id="xboxKeyBadge">检测密钥...</span>
            </div>
            <div class="sm-row-sub" style="margin:0;">调用 save-garage 引擎通过本机 Xbox 应用认证，拉取最新云存档并自动解析同步至地图。</div>
            <div style="display:flex;gap:6px;">
              <button class="sm-btn-xbox" id="btnXboxExtract" style="flex:1;">${lineIco("cloudDown", "sm")}<span>从 Xbox 云端提取最新存档</span></button>
              <button class="dp-mini-btn" id="btnFetchKeys" title="联网获取一次 Xbox 解密密钥并缓存在本地 saves/keys.json" style="display:none;">${lineIco("key", "sm")}<span class="btn-lbl">获取密钥</span></button>
            </div>
          </div>
          <div class="sm-action-card ps5">
            <div class="sm-row-top" style="margin:0;">
              <span class="sm-row-name" style="color:#7ab8ff;display:flex;align-items:center;gap:6px;">${lineIco("gamepad", "sm")} PS5 内置提取与解密（无需装 Save Garage）</span>
              <span class="sm-tag" id="ps5AuthBadge">检测中...</span>
            </div>
            <div class="sm-row-sub" style="margin:0;">① 登录 GarlicSaves 账号 → ② 局域网配对 PS5 → ③ 拉取并云端解密自动同步。</div>
            <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:4px;">
              <button class="dp-mini-btn" id="btnPs5Signin" style="color:#8ec0ff;border-color:rgba(122,184,255,0.4);">① 登录 GarlicSaves</button>
              <button class="dp-mini-btn" id="btnPs5Discover">${lineIco("search", "sm")}<span class="btn-lbl">搜索 PS5</span></button>
              <button class="dp-mini-btn" id="btnPs5Pair">② 配对 PS5</button>
            </div>
            <div style="display:flex;gap:6px;margin-top:4px;">
              <input id="ps5IpInput" type="text" placeholder="PS5 局域网 IP（如 192.168.1.50）" class="sm-input" />
            </div>
            <button class="sm-btn-ps5" id="btnPs5Download" style="margin-top:4px;">${lineIco("download", "sm")}<span>③ 从 PS5 拉取并解密最新存档</span></button>
            <div id="ps5CodeBox" style="display:none;margin-top:6px;padding:8px 10px;background:var(--surface-sub);border:1px solid var(--active-border);border-radius:8px;font-size:12px;"></div>
          </div>
        </div>`;

    smBody.innerHTML = `
      ${desktopCardsHtml}

      <div id="extractStatusBox" style="display:none;margin-top:10px;">
        <div class="sm-row-top" style="margin-bottom:4px;">
          <span class="sm-row-name" id="exStatusTitle">提取状态</span>
          <span class="sm-tag partial" id="exStatusBadge">运行中</span>
        </div>
        <div class="sm-logbox" id="exLogBox"></div>
      </div>

      <div class="sm-sec-title">本地拖拽 / 选择存档或 .zip 迁移包直接解析（支持 .zip / Xbox ASAV / PS5 JSAV）</div>
      <div class="sm-dropzone" id="saveDropzone">
        ${lineIco("upload", "sm")}
        <span>点击选择或拖入 .zip 存档压缩包（含密钥与进度）或单个 Xbox / PS5 存档文件</span>
        <input type="file" id="saveFileInput" accept=".zip,.asav,.jsav,.slayer,.dat,*" style="display:none;" />
      </div>

      <div class="sm-sec-title">
        <span>已发现的本地存档槽位</span>
        <div style="display:flex;gap:12px;align-items:center;flex-wrap:wrap;">
          <button class="text-link" id="btnExportBundleZip" style="display:inline-flex;align-items:center;gap:4px;" title="打包当前最新存档 + Xbox 密钥 + 手动打卡进度为一个 .zip，方便直接传到手机或另一台电脑">${lineIco("pkg", "sm")}导出迁移包 (.zip)</button>
          <button class="text-link" id="btnReimportLatest" style="display:inline-flex;align-items:center;gap:4px;" title="自动查找并重新解析最新的一份本地存档">${lineIco("sync", "sm")}重新导入最新存档</button>
          ${isAndroid ? "" : `<button class="text-link" id="btnOpenSavesDir" style="display:inline-flex;align-items:center;gap:4px;" title="在资源管理器中打开 saves 存档目录">${lineIco("folder", "sm")}打开本地目录</button>`}
          <button class="text-link muted" id="btnClearSaves" style="display:inline-flex;align-items:center;gap:4px;" title="清空已拉取/导入的本地存档文件（保留 Xbox 密钥 keys.json）">${lineIco("trash", "sm")}清空存档</button>
          <button class="text-link" id="btnRefreshSaves" style="display:inline-flex;align-items:center;gap:4px;">${lineIco("sync", "sm")}刷新列表</button>
        </div>
      </div>
      <div id="discoveredSavesList" class="sm-grid"><div class="sm-row-sub">正在扫描本地存档...</div></div>
    `;

    // 绑定上传 / 拖拽
    const dz = document.getElementById("saveDropzone");
    const fi = document.getElementById("saveFileInput");
    const doUpload = async (file) => {
      if (!file) return;
      dz.textContent = `正在解析「${file.name}」...`;
      try {
        const buf = await file.arrayBuffer();
        const r = await fetch(`/api/saves/upload?filename=${encodeURIComponent(file.name)}`, {
          method: "POST",
          headers: { "Content-Type": "application/octet-stream" },
          body: buf,
        });
        const res = await r.json();
        if (!res.ok) throw new Error(res.error || "解析失败");
        await Promise.all([loadProgress(), loadSaveReport()]);
        renderCatalogSidebar();
        needsRender = true;
        const extras = [];
        if (res.importedKeys) extras.push("已导入 Xbox 密钥");
        if (res.mergedProgressCount > 0) extras.push(`已合并手动进度（共 ${res.mergedProgressCount} 项）`);
        if (res.extractedSlotCount > 1) extras.push(`共解压 ${res.extractedSlotCount} 个槽位`);
        const extraStr = extras.length ? `\n附加操作：${extras.join(" · ")}` : "";
        alert(`解析成功！[${res.platform.toUpperCase()}] ${res.slot}（总完成度 ${res.overallPercent}%）已同步到地图。${extraStr}`);
        openSaveModal("overview");
      } catch (err) {
        alert("上传解析失败：" + err.message);
        renderExtractTab();
      }
    };
    dz.onclick = () => fi.click();
    fi.onchange = () => doUpload(fi.files[0]);
    dz.ondragover = (e) => { e.preventDefault(); dz.classList.add("over"); };
    dz.ondragleave = () => dz.classList.remove("over");
    dz.ondrop = (e) => { e.preventDefault(); dz.classList.remove("over"); doUpload(e.dataTransfer.files[0]); };

    const btnExPeerPull = document.getElementById("btnExPeerPull");
    if (btnExPeerPull) {
      btnExPeerPull.onclick = async (e) => {
        await pullSaveFromPeer(peerConfig.peerUrl, "", e.currentTarget);
        loadDiscoveredSavesList();
      };
    }
    const btnExPeerList = document.getElementById("btnExPeerList");
    if (btnExPeerList) {
      btnExPeerList.onclick = async (e) => {
        const b = e.currentTarget;
        const bLbl = b.querySelector(".btn-lbl") || b;
        const box = document.getElementById("exPeerSaveList");
        bLbl.textContent = "读取中..."; b.disabled = true;
        box.style.display = "flex";
        box.innerHTML = "<div class='sm-row-sub'>正在读取电脑端存档列表...</div>";
        try {
          const r = await fetch("/api/peer/list-saves", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ peerUrl: peerConfig.peerUrl }),
          });
          const data = await r.json();
          if (!data.ok) throw new Error(data.error || "读取失败");
          const saves = data.saves || [];
          if (!saves.length) { box.innerHTML = "<div class='sm-row-sub'>电脑端暂无存档。</div>"; return; }
          box.innerHTML = "";
          for (const s of saves) {
            const row = document.createElement("div");
            row.className = "sm-row";
            row.style.padding = "7px 9px";
            row.innerHTML = `
              <div class="sm-row-top" style="margin:0;gap:6px;">
                <span class="sm-row-name" style="font-size:12px;">[${(s.platform || "xbox").toUpperCase()}] ${s.slot} · ${s.title}</span>
                <button class="dp-mini-btn" style="font-size:11px;flex-shrink:0;color:var(--gold);">${lineIco("download", "sm")}<span class="btn-lbl">拉取</span></button>
              </div>`;
            row.querySelector("button").onclick = async (ev) => {
              await pullSaveFromPeer(peerConfig.peerUrl, s.path, ev.currentTarget);
              loadDiscoveredSavesList();
            };
            box.appendChild(row);
          }
        } catch (err) {
          box.innerHTML = `<div class='sm-row-sub' style='color:#ff7b86;'>读取失败：${err.message}</div>`;
        } finally {
          bLbl.textContent = "选择电脑存档"; b.disabled = false;
        }
      };
    }

    // 绑定 Xbox & PS5 提取按钮（桌面端存在）
    const btnXbox = document.getElementById("btnXboxExtract");
    if (btnXbox) {
      btnXbox.onclick = async () => {
        const r = await fetch("/api/extract/xbox", { method: "POST" });
        const res = await r.json();
        if (!res.ok) alert(res.error || res.message);
        pollExtractStatus();
      };
    }
    const btnKeys = document.getElementById("btnFetchKeys");
    if (btnKeys) {
      btnKeys.onclick = async (e) => {
        const b = e.currentTarget;
        const bLbl = b.querySelector(".btn-lbl") || b;
        bLbl.textContent = "获取中..."; b.disabled = true;
        try {
          const r = await fetch("/api/xbox/fetch-keys", { method: "POST" });
          const res = await r.json();
          if (!res.ok) throw new Error(res.error || "获取失败");
          alert("已成功下载并校验 Xbox 解密密钥至本地 saves/keys.json！");
          loadDiscoveredSavesList();
        } catch (err) {
          alert("获取 Xbox 密钥失败：" + err.message);
          bLbl.textContent = "获取密钥"; b.disabled = false;
        }
      };
    }
    const btnPs5Signin = document.getElementById("btnPs5Signin");
    const btnPs5Discover = document.getElementById("btnPs5Discover");
    const btnPs5Pair = document.getElementById("btnPs5Pair");
    const btnPs5Download = document.getElementById("btnPs5Download");
    const ps5IpInput = document.getElementById("ps5IpInput");
    let discoveredPs5Meta = {};

    if (btnPs5Signin) {
      btnPs5Signin.onclick = async () => {
        const r = await fetch("/api/ps5/signin", { method: "POST" });
        const res = await r.json();
        if (!res.ok) alert(res.error || res.message);
        pollPs5Status();
      };
    }
    if (btnPs5Discover) {
      btnPs5Discover.onclick = async (e) => {
        const b = e.currentTarget;
        const bLbl = b.querySelector(".btn-lbl") || b;
        bLbl.textContent = "搜索中..."; b.disabled = true;
        try {
          const r = await fetch("/api/ps5/discover");
          const data = await r.json();
          const list = data.consoles || [];
          if (!list.length) {
            alert("未自动搜到 PS5，请确认 PS5 已开机并处于同一局域网，或手动输入 PS5 IP。");
          } else {
            const c = list[0];
            discoveredPs5Meta = c;
            if (ps5IpInput) ps5IpInput.value = c.host || "";
            alert(`已发现 PS5：${c.name || "PS5"} (${c.host})，可直接点击「② 配对 PS5」。`);
          }
        } catch (err) {
          alert("搜索 PS5 失败：" + err.message);
        } finally {
          bLbl.textContent = "搜索 PS5"; b.disabled = false;
        }
      };
    }
    if (btnPs5Pair) {
      btnPs5Pair.onclick = async () => {
        const ip = (ps5IpInput ? ps5IpInput.value : "").trim();
        if (!ip) { alert("请先输入 PS5 局域网 IP 或点击「搜索 PS5」"); return; }
        const r = await fetch("/api/ps5/pair", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            ps5Ip: ip,
            hostId: discoveredPs5Meta.host === ip ? (discoveredPs5Meta.hostId || "") : "",
            firmware: discoveredPs5Meta.host === ip ? (discoveredPs5Meta.firmware || "") : "",
            name: discoveredPs5Meta.host === ip ? (discoveredPs5Meta.name || "PS5") : "PS5",
          }),
        });
        const res = await r.json();
        if (!res.ok) alert(res.error || res.message);
        pollPs5Status();
      };
    }
    if (btnPs5Download) {
      btnPs5Download.onclick = async () => {
        const r = await fetch("/api/ps5/download", { method: "POST" });
        const res = await r.json();
        if (!res.ok) alert(res.error || res.message);
        pollPs5Status();
      };
    }
    document.getElementById("btnExportBundleZip").onclick = () => {
      window.location.href = "/api/saves/export-zip?bundle=1";
    };
    document.getElementById("btnReimportLatest").onclick = async (e) => {
      const b = e.currentTarget;
      const old = b.textContent;
      b.textContent = "导入中..."; b.disabled = true;
      try {
        const r = await fetch("/api/import-save", { method: "POST" });
        const res = await r.json();
        if (!res.ok) throw new Error(res.error || "未找到可导入的本地存档");
        await Promise.all([loadProgress(), loadSaveReport()]);
        renderCatalogSidebar();
        needsRender = true;
        alert(`重新导入成功！总完成度 ${saveReport ? saveReport.overallPercent + "%" : ""}`);
        openSaveModal("overview");
      } catch (err) {
        alert("导入失败：" + err.message);
        b.textContent = old; b.disabled = false;
      }
    };
    document.getElementById("btnClearSaves").onclick = async () => {
      if (!confirm("确定清空本地 saves 目录内所有已拉取/导入的存档文件吗？（不会删除 Xbox 密钥 keys.json 与手动打卡进度）")) return;
      try {
        const r = await fetch("/api/saves/delete", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ all: true }),
        });
        const res = await r.json();
        if (!res.ok) throw new Error(res.error || "清理失败");
        saveReport = null;
        categoryFloors = {};
        renderCatalogSidebar();
        loadDiscoveredSavesList();
        needsRender = true;
        alert(`已清理 ${res.removed || 0} 项本地存档文件。`);
      } catch (err) {
        alert("清理失败：" + err.message);
      }
    };
    document.getElementById("btnRefreshSaves").onclick = loadDiscoveredSavesList;
    const btnOpenDir = document.getElementById("btnOpenSavesDir");
    if (btnOpenDir) {
      btnOpenDir.onclick = async () => {
        try {
          const r = await fetch("/api/open-folder", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ target: "saves" }),
          });
          const res = await r.json();
          if (!res.ok) alert("打开目录失败：" + (res.error || ""));
        } catch (err) {
          alert("打开目录失败：" + err.message);
        }
      };
    }

    loadDiscoveredSavesList();
    pollExtractStatus(true);
    if (!isAndroid) pollPs5Status(true);
  }

  let ps5PollTimer = null;
  async function pollPs5Status(silentIfIdle = false) {
    if (ps5PollTimer) { clearTimeout(ps5PollTimer); ps5PollTimer = null; }
    const badge = document.getElementById("ps5AuthBadge");
    const codeBox = document.getElementById("ps5CodeBox");
    const ipIn = document.getElementById("ps5IpInput");
    const box = document.getElementById("extractStatusBox");
    if (!badge) return;
    try {
      const r = await fetch("/api/ps5/status");
      const st = await r.json();
      const ps = st.ps5State || {};
      if (ps.signedIn && ps.paired) {
        badge.textContent = `✓ 已就绪 (${(ps.console && ps.console.host) || "PS5"})`;
        badge.className = "sm-tag done";
      } else if (ps.signedIn) {
        badge.textContent = `已登录${ps.username ? " " + ps.username : ""} · 待配对`;
        badge.className = "sm-tag partial";
      } else {
        badge.textContent = "未登录 GarlicSaves";
        badge.className = "sm-tag";
      }
      if (ipIn && !ipIn.value && ps.console && ps.console.host) {
        ipIn.value = ps.console.host;
      }
      if (codeBox) {
        if (st.userCode && st.verifyUrl) {
          codeBox.style.display = "block";
          codeBox.innerHTML = `请在浏览器打开 <a class="text-link" href="${st.verifyUrl}" target="_blank" rel="noopener">${st.verifyUrl}</a> 输入授权码：<b style="color:var(--gold);font-size:15px;letter-spacing:1px;">${st.userCode}</b>`;
        } else {
          codeBox.style.display = "none";
        }
      }
      if (!silentIfIdle || st.running || st.stage === "error") {
        if (box) {
          box.style.display = "block";
          document.getElementById("exStatusTitle").textContent = `PS5 任务：${st.message || ""}`;
          const exB = document.getElementById("exStatusBadge");
          exB.textContent = st.running ? "进行中" : (st.stage === "done" ? "已完成" : (st.stage === "error" ? "失败" : st.stage));
          exB.className = "sm-tag " + (st.stage === "done" ? "done" : (st.running ? "partial" : ""));
          document.getElementById("exLogBox").textContent = (st.logs || []).join("\n") || st.error || "";
        }
      }
      if (st.running) {
        ps5PollTimer = setTimeout(() => pollPs5Status(false), 1500);
      } else if (st.stage === "done" && st.action === "download") {
        await Promise.all([loadProgress(), loadSaveReport()]);
        renderCatalogSidebar();
        loadDiscoveredSavesList();
        needsRender = true;
      }
    } catch {}
  }

  async function loadDiscoveredSavesList() {
    const box = document.getElementById("discoveredSavesList");
    if (!box) return;
    try {
      const r = await fetch("/api/saves");
      const data = await r.json();
      const keyBadge = document.getElementById("xboxKeyBadge");
      const keyBtn = document.getElementById("btnFetchKeys");
      if (keyBadge && keyBtn) {
        if (data.hasXboxKeys) {
          keyBadge.innerHTML = `${lineIco("key", "sm")}<span>密钥已就绪</span>`;
          keyBadge.className = "sm-tag done";
          keyBtn.style.display = "none";
        } else {
          keyBadge.textContent = "缺少密钥";
          keyBadge.className = "sm-tag partial";
          keyBtn.style.display = "inline-flex";
        }
      }
      const saves = data.saves || [];
      if (!saves.length) {
        box.innerHTML = "<div class='sm-row-sub'>暂未扫描到已下载的 GTA 6 故事模式存档。</div>";
        return;
      }
      box.innerHTML = "";
      for (const s of saves) {
        const isCur = saveReport && saveReport.savePath === s.path;
        const div = document.createElement("div");
        div.className = "sm-row" + (isCur ? " done" : "");
        const platTag = s.platform === "xbox"
          ? `<span class="sm-gscore">Xbox</span>`
          : `<span class="sm-tag" style="background:rgba(0,80,200,0.3);color:#8ec0ff;">PS5</span>`;
        const pctStr = s.storyPercent != null ? `主线 ${s.storyPercent}%` : "PS5 存档";
        div.innerHTML = `
          <div class="sm-row-top">
            <span class="sm-row-name">${platTag}${s.slot} · ${s.title}</span>
            <div style="display:flex;gap:6px;flex-shrink:0;">
              <button class="dp-mini-btn btn-slot-zip" style="font-size:11px;" title="导出此槽位 + 密钥 + 进度为 .zip">${lineIco("pkg", "sm")}.zip</button>
              <button class="dp-mini-btn btn-slot-parse" style="font-size:11px;">${isCur ? "✓ 当前使用" : "解析此槽位"}</button>
              <button class="dp-mini-btn btn-slot-del" style="font-size:11px;color:#ff8a93;" title="删除此本地存档文件">${lineIco("trash", "sm")}</button>
            </div>
          </div>
          <div class="sm-row-sub">${pctStr} · ${s.source}</div>
        `;
        div.querySelector(".btn-slot-zip").onclick = () => {
          window.location.href = `/api/saves/export-zip?path=${encodeURIComponent(s.path)}&bundle=1`;
        };
        div.querySelector(".btn-slot-del").onclick = async () => {
          if (!confirm(`确定删除本地存档「${s.slot} · ${s.title}」吗？`)) return;
          try {
            const dr = await fetch("/api/saves/delete", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ path: s.path }),
            });
            const dres = await dr.json();
            if (!dres.ok) throw new Error(dres.error || "删除失败");
            if (isCur) { saveReport = null; categoryFloors = {}; renderCatalogSidebar(); }
            loadDiscoveredSavesList();
          } catch (err) {
            alert("删除失败：" + err.message);
          }
        };
        div.querySelector(".btn-slot-parse").onclick = async (e) => {
          const b = e.currentTarget;
          b.textContent = "解析中..."; b.disabled = true;
          try {
            const pr = await fetch("/api/saves/parse", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ path: s.path, overwrite: false }),
            });
            const pres = await pr.json();
            if (!pres.ok) throw new Error(pres.error || "解析失败");
            await Promise.all([loadProgress(), loadSaveReport()]);
            renderCatalogSidebar();
            needsRender = true;
            openSaveModal("overview");
          } catch (err) {
            alert("解析失败：" + err.message);
            b.textContent = "解析此槽位"; b.disabled = false;
          }
        };
        box.appendChild(div);
      }
    } catch (err) {
      box.innerHTML = `<div class='sm-row-sub' style='color:#ff7b86;'>扫描失败：${err.message}</div>`;
    }
  }

  async function pollExtractStatus(silentIfIdle = false) {
    if (extractPollTimer) { clearTimeout(extractPollTimer); extractPollTimer = null; }
    const box = document.getElementById("extractStatusBox");
    if (!box) return;
    try {
      const r = await fetch("/api/extract/status");
      const st = await r.json();
      if (silentIfIdle && !st.running && st.stage === "idle") return;
      box.style.display = "block";
      document.getElementById("exStatusTitle").textContent = `${(st.platform || "").toUpperCase()} 提取任务：${st.message || ""}`;
      const badge = document.getElementById("exStatusBadge");
      badge.textContent = st.running ? "进行中" : (st.stage === "done" ? "已完成" : (st.stage === "error" ? "失败" : st.stage));
      badge.className = "sm-tag " + (st.stage === "done" ? "done" : (st.running ? "partial" : ""));
      document.getElementById("exLogBox").textContent = (st.logs || []).join("\n") || st.error || "";
      if (st.running) {
        extractPollTimer = setTimeout(() => pollExtractStatus(false), 1200);
      } else if (st.stage === "done") {
        await Promise.all([loadProgress(), loadSaveReport()]);
        renderCatalogSidebar();
        loadDiscoveredSavesList();
        needsRender = true;
      }
    } catch {}
  }

  function openSaveModal(tab = "overview") {
    const wasOpen = saveModal.style.display === "flex" && !saveModal.classList.contains("is-closing");
    activeSaveTab = tab;
    document.querySelectorAll("#smTabs .sm-tab").forEach(b => b.classList.toggle("active", b.dataset.tab === tab));
    const exBtn = document.getElementById("smExtractBtn");
    if (exBtn) {
      exBtn.style.borderColor = tab === "extract" ? "var(--gold)" : "";
      exBtn.style.color = tab === "extract" ? "var(--gold)" : "";
    }
    openAnimated(saveModal, "flex");
    renderSaveModalBody();
    if (wasOpen) flashSubView(document.getElementById("smBody"));
  }

  document.querySelectorAll("#smTabs .sm-tab").forEach(btn => {
    btn.onclick = () => openSaveModal(btn.dataset.tab);
  });
  document.getElementById("smExtractBtn").onclick = () => openSaveModal("extract");
  document.getElementById("saveModalBtn").onclick = () => openSaveModal(saveReport && saveReport.slot ? "overview" : "extract");
  document.getElementById("trophyStrip").onclick = () => openSaveModal(saveReport && saveReport.slot ? "trophies" : "extract");

  // 局域网手机副屏二维码弹窗
  const lanModal = document.getElementById("lanModal");
  document.getElementById("lanClose").onclick = () => { closeAnimated(lanModal); };
  lanModal.onclick = (e) => { if (e.target === lanModal) closeAnimated(lanModal); };
  document.getElementById("lanModalBtn").onclick = async () => {
    openAnimated(lanModal, "flex");
    const qrBox = document.getElementById("lanQrBox");
    const urlText = document.getElementById("lanUrlText");
    try {
      const r = await fetch("/api/lan-info");
      const info = await r.json();
      urlText.textContent = info.lanUrl || info.url || "";
      qrBox.innerHTML = info.qrSvg || "<span style='color:#333;font-size:12px;'>二维码生成失败</span>";
    } catch (err) {
      urlText.textContent = "获取失败: " + err.message;
    }
  };
  document.getElementById("lanCopyBtn").onclick = async (e) => {
    const txt = document.getElementById("lanUrlText").textContent;
    const lbl = e.currentTarget.querySelector(".btn-lbl") || e.currentTarget;
    try {
      await navigator.clipboard.writeText(txt);
      lbl.textContent = "已复制";
      setTimeout(() => { lbl.textContent = "复制"; }, 1500);
    } catch {
      prompt("请手动复制地址：", txt);
    }
  };
  // Android App 同步电脑弹窗逻辑
  const peerModal = document.getElementById("peerModal");
  const peerUrlInput = document.getElementById("peerUrlInput");
  document.getElementById("peerClose").onclick = () => { closeAnimated(peerModal); };
  peerModal.onclick = (e) => { if (e.target === peerModal) closeAnimated(peerModal); };
  document.getElementById("peerSyncBtn").onclick = () => {
    peerUrlInput.value = peerConfig.peerUrl || "";
    updatePeerUiState();
    openAnimated(peerModal, "flex");
  };
  document.getElementById("peerSaveBtn").onclick = async () => {
    const url = peerUrlInput.value.trim();
    const r = await fetch("/api/peer/config", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ peerUrl: url, autoSync: true }),
    });
    const res = await r.json();
    peerConfig = { peerUrl: res.peerUrl || "", autoSync: true };
    peerUrlInput.value = peerConfig.peerUrl;
    peerConnected = false;
    updatePeerUiState();
    if (peerConfig.peerUrl) await runPeerSync(false);
  };
  document.getElementById("peerClearBtn").onclick = async () => {
    await fetch("/api/peer/config", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ peerUrl: "", autoSync: true }),
    });
    peerConfig = { peerUrl: "", autoSync: true };
    peerConnected = false;
    peerUrlInput.value = "";
    updatePeerUiState();
  };
  document.getElementById("peerDiscoverBtn").onclick = async (e) => {
    const b = e.currentTarget;
    const bLbl = b.querySelector(".btn-lbl") || b;
    const listBox = document.getElementById("peerDiscoverList");
    bLbl.textContent = "正在搜索同一 Wi-Fi 下的电脑..."; b.disabled = true;
    listBox.innerHTML = "";
    try {
      const r = await fetch("/api/peer/discover");
      const data = await r.json();
      const peers = data.peers || [];
      if (!peers.length) {
        listBox.innerHTML = "<div class='sm-row-sub'>未自动搜到电脑，请确认电脑端已启动并在同一 Wi-Fi，或直接手动输入电脑「手机副屏」里的地址。</div>";
      } else {
        for (const p of peers) {
          const item = document.createElement("button");
          item.className = "dp-mini-btn";
          item.style.cssText = "text-align:left;padding:7px 10px;display:flex;justify-content:space-between;align-items:center;";
          item.innerHTML = `<span style="display:inline-flex;align-items:center;gap:6px;">${lineIco("monitor", "sm")}<span>${p.name || "电脑"}</span></span><span style="color:var(--gold);">${p.url}</span>`;
          item.onclick = () => {
            peerUrlInput.value = p.url;
            document.getElementById("peerSaveBtn").click();
          };
          listBox.appendChild(item);
        }
      }
    } catch (err) {
      listBox.innerHTML = `<div class='sm-row-sub' style='color:#ff7b86;'>搜索失败：${err.message}</div>`;
    } finally {
      bLbl.textContent = "自动搜索局域网电脑"; b.disabled = false;
    }
  };
  document.getElementById("peerSyncNowBtn").onclick = () => runPeerSync(false);
  async function pullSaveFromPeer(url, savePath = "", triggerBtn = null) {
    const lbl = triggerBtn ? (triggerBtn.querySelector(".btn-lbl") || triggerBtn) : null;
    const oldText = lbl ? lbl.textContent : "";
    if (triggerBtn && lbl) { lbl.textContent = "拉取中..."; triggerBtn.disabled = true; }
    try {
      const r = await fetch("/api/peer/pull-save", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ peerUrl: url, savePath }),
      });
      const res = await r.json();
      if (!res.ok) throw new Error(res.error || "拉取失败");
      await Promise.all([loadProgress(), loadSaveReport()]);
      renderCatalogSidebar();
      needsRender = true;
      closeAnimated(peerModal);
      alert(`同步成功！已从电脑拉取 [${res.platform.toUpperCase()}] ${res.slot}（总完成度 ${res.overallPercent}%）${res.importedKeys ? " 及 Xbox 密钥" : ""}。`);
    } catch (err) {
      alert("从电脑拉取存档失败：" + err.message);
    } finally {
      if (triggerBtn && lbl) { lbl.textContent = oldText; triggerBtn.disabled = false; }
    }
  }

  document.getElementById("peerPullSaveBtn").onclick = (e) => {
    const url = (peerUrlInput.value || peerConfig.peerUrl || "").trim();
    if (!url) { alert("请先连接或输入电脑端地址"); return; }
    pullSaveFromPeer(url, "", e.currentTarget);
  };

  document.getElementById("peerListSavesBtn").onclick = async (e) => {
    const url = (peerUrlInput.value || peerConfig.peerUrl || "").trim();
    if (!url) { alert("请先连接或输入电脑端地址"); return; }
    const b = e.currentTarget;
    const bLbl = b.querySelector(".btn-lbl") || b;
    const box = document.getElementById("peerSaveList");
    bLbl.textContent = "读取中..."; b.disabled = true;
    box.style.display = "flex";
    box.innerHTML = "<div class='sm-row-sub'>正在读取电脑端存档列表...</div>";
    try {
      const r = await fetch("/api/peer/list-saves", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ peerUrl: url }),
      });
      const data = await r.json();
      if (!data.ok) throw new Error(data.error || "读取失败");
      const saves = data.saves || [];
      if (!saves.length) {
        box.innerHTML = "<div class='sm-row-sub'>电脑端 saves 目录中暂无存档。</div>";
        return;
      }
      box.innerHTML = "";
      for (const s of saves) {
        const row = document.createElement("div");
        row.className = "sm-row";
        row.style.padding = "7px 9px";
        const pct = s.storyPercent != null ? `主线 ${s.storyPercent}%` : "PS5";
        row.innerHTML = `
          <div class="sm-row-top" style="margin:0;gap:6px;">
            <span class="sm-row-name" style="font-size:12px;">[${(s.platform || "xbox").toUpperCase()}] ${s.slot} · ${s.title}</span>
            <button class="dp-mini-btn" style="font-size:11px;flex-shrink:0;color:var(--gold);">${lineIco("download", "sm")}<span class="btn-lbl">拉取</span></button>
          </div>
          <div class="sm-row-sub" style="margin-top:2px;">${pct}</div>
        `;
        row.querySelector("button").onclick = (ev) => pullSaveFromPeer(url, s.path, ev.currentTarget);
        box.appendChild(row);
      }
    } catch (err) {
      box.innerHTML = `<div class='sm-row-sub' style='color:#ff7b86;'>读取电脑存档失败：${err.message}</div>`;
    } finally {
      bLbl.textContent = "选择存档"; b.disabled = false;
    }
  };

  // 检查 GitHub 最新版本弹窗
  const updateModal = document.getElementById("updateModal");
  document.getElementById("updClose").onclick = () => { closeAnimated(updateModal); };
  updateModal.onclick = (e) => { if (e.target === updateModal) closeAnimated(updateModal); };

  async function checkAppUpdate(openDialog = true) {
    const btn = document.getElementById("checkUpdateBtn");
    const body = document.getElementById("updBody");
    const title = document.getElementById("updTitle");
    if (openDialog) {
      title.textContent = "检查软件更新";
      body.innerHTML = "<div style='color:var(--muted);'>正在连接 GitHub 查询最新 Release...</div>";
      openAnimated(updateModal, "flex");
    }
    try {
      const r = await fetch("/api/check-update", { cache: "no-store" });
      const info = await r.json();
      if (info.currentVersion) {
        const vl = document.getElementById("appVerLabel");
        if (vl) vl.textContent = `版本 ${info.currentVersion}`;
      }
      if (!info.ok) throw new Error(info.error || "无法连接 GitHub");
      if (info.hasUpdate && btn) {
        const lbl = btn.querySelector(".btn-lbl") || btn;
        lbl.textContent = `新版 ${info.latestVersion}`;
        btn.style.color = "var(--gold)";
      }
      if (!openDialog) return;
      const badge = info.hasUpdate
        ? `<span class="sm-tag partial">发现新版本 ${info.latestVersion}</span>`
        : `<span class="sm-tag done">已是最新版本</span>`;
      const sizeStr = info.assetSizeMb ? ` (${info.assetSizeMb} MB)` : "";
      const notesHtml = info.notes
        ? `<div class="sm-logbox" style="max-height:180px;margin:10px 0;font-family:inherit;line-height:1.6;">${info.notes.replace(/</g, "&lt;")}</div>`
        : "";
      const tipHtml = info.hasUpdate
        ? (info.isAndroid
            ? "支持应用内下载并直接拉起系统安装覆盖升级，已缓存的地图、存档与进度均会保留。"
            : (info.canAutoInstall
                ? "支持一键下载、自动覆盖程序文件并重启，本地 app/saves 与 app/data 完整保留。"
                : "下载新版便携压缩包后解压覆盖程序文件，保留原 app/data 与 app/saves 即可继承全部进度。"))
        : "当前已是最新版本，无需下载更新。";
      const hasAndroidBridge = !!(window.AndroidApp && typeof window.AndroidApp.installApk === "function");
      const canAuto = !!(info.canAutoInstall && (!info.isAndroid || hasAndroidBridge));
      const autoBtnHtml = info.isAndroid
        ? `${lineIco("rocket", "sm")}<span class="btn-lbl">应用内下载并覆盖安装${sizeStr}</span>`
        : `${lineIco("rocket", "sm")}<span class="btn-lbl">一键下载并自动更新${sizeStr}</span>`;
      const dlBtns = (info.hasUpdate && info.downloadUrl)
        ? `<div style="display:flex;flex-direction:column;gap:8px;margin-top:10px;">
            ${canAuto ? `<button class="sm-btn-xbox" id="updAutoBtn" style="width:100%;font-size:13px;">${autoBtnHtml}</button>` : ""}
            <div id="updProgWrap" style="display:none;background:var(--card);border:1px solid var(--border);border-radius:10px;padding:10px;">
              <div id="updProgMsg" style="font-size:12px;color:var(--text-strong);margin-bottom:6px;">准备下载...</div>
              <div class="prog-track" style="height:6px;"><div class="prog-fill" id="updProgFill" style="width:0%;transition:width 0.2s;"></div></div>
              <div id="updProgErr" style="font-size:11.5px;color:var(--danger);margin-top:6px;display:none;"></div>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;">
              <a class="${canAuto ? "bulk-btn" : "sm-btn-xbox"}" href="${info.mirrorUrl}" target="_blank" rel="noopener" style="flex:1;text-align:center;text-decoration:none;display:inline-flex;align-items:center;justify-content:center;gap:5px;">${lineIco("zap", "sm")}<span>国内镜像手动下载${canAuto ? "" : " " + (info.assetName || "") + sizeStr}</span></a>
              <a class="${canAuto ? "bulk-btn" : "sm-btn-ps5"}" href="${info.downloadUrl}" target="_blank" rel="noopener" style="flex:1;text-align:center;text-decoration:none;display:inline-flex;align-items:center;justify-content:center;gap:5px;">${lineIco("download", "sm")}<span>GitHub 原链下载</span></a>
            </div>
          </div>`
        : "";
      body.innerHTML = `
        <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:8px;">
          <span>当前：<b>${info.currentVersion}</b> → 最新：<b>${info.latestVersion}</b></span>
          ${badge}
        </div>
        ${notesHtml}
        ${dlBtns}
        <div style="margin-top:10px;display:flex;justify-content:space-between;align-items:center;">
          <span style="font-size:11px;color:var(--muted);">${tipHtml}</span>
          <a class="text-link" href="${info.releaseUrl}" target="_blank" rel="noopener" style="flex-shrink:0;margin-left:8px;display:inline-flex;align-items:center;gap:4px;">${lineIco("file", "sm")}Release 页</a>
        </div>`;

      if (canAuto && info.hasUpdate) {
        const autoBtn = document.getElementById("updAutoBtn");
        if (autoBtn) {
          autoBtn.onclick = () => startAutoUpdate(info);
        }
        // 若后台已在下载或已就绪，打开弹窗时自动续接显示进度
        try {
          const sr = await fetch("/api/update/status", { cache: "no-store" });
          const st = await sr.json();
          if (st && (st.state === "downloading" || st.state === "verifying" || st.state === "ready")) {
            renderUpdateProgress(st, info);
            if (st.state === "downloading" || st.state === "verifying") pollUpdateProgress(info);
          }
        } catch {}
      }
    } catch (err) {
      if (openDialog) {
        body.innerHTML = `<div style="color:var(--danger);margin-bottom:10px;">检查更新失败：${err.message}</div>
          <a class="text-link" href="https://github.com/chl38513/gta6-map-companion/releases" target="_blank" rel="noopener">手动前往 GitHub Releases 查看</a>`;
      }
    }
  }

  let updPollTimer = null;
  function renderUpdateProgress(st, info) {
    const wrap = document.getElementById("updProgWrap");
    const msg = document.getElementById("updProgMsg");
    const fill = document.getElementById("updProgFill");
    const err = document.getElementById("updProgErr");
    const btn = document.getElementById("updAutoBtn");
    if (!wrap || !msg || !fill) return;
    wrap.style.display = "block";
    msg.textContent = st.message || "处理中...";
    fill.style.width = `${Math.max(0, Math.min(100, Number(st.percent) || 0))}%`;
    if (st.error) {
      err.style.display = "block";
      err.textContent = "失败原因：" + st.error;
    } else {
      err.style.display = "none";
    }
    if (btn) {
      const lbl = btn.querySelector(".btn-lbl") || btn;
      if (st.state === "downloading" || st.state === "verifying" || st.state === "applying") {
        btn.disabled = true;
        lbl.textContent = st.state === "verifying" ? "正在校验安装包..." : (st.state === "applying" ? "正在安装并重启..." : `下载中 ${st.percent || 0}%...`);
      } else if (st.state === "ready") {
        btn.disabled = false;
        lbl.textContent = info && info.isAndroid ? "立即拉起系统安装界面" : "立即覆盖安装并重启";
        btn.onclick = () => triggerApplyUpdate(info);
      } else if (st.state === "error") {
        btn.disabled = false;
        lbl.textContent = "重试一键下载更新";
        btn.onclick = () => startAutoUpdate(info);
      }
    }
  }

  async function triggerApplyUpdate(info) {
    const btn = document.getElementById("updAutoBtn");
    const lbl = btn ? (btn.querySelector(".btn-lbl") || btn) : null;
    const msg = document.getElementById("updProgMsg");
    const err = document.getElementById("updProgErr");
    if (btn && lbl) { btn.disabled = true; lbl.textContent = "正在启动安装..."; }
    try {
      const r = await fetch("/api/update/apply", { method: "POST" });
      const res = await r.json();
      if (!r.ok || !res.ok) throw new Error(res.error || "启动安装失败");
      if (res.mode === "android_apk") {
        if (msg) msg.textContent = "已拉起系统安装界面，请点击「更新」完成覆盖安装（数据完整保留）";
        if (window.AndroidApp && typeof window.AndroidApp.installApk === "function") {
          window.AndroidApp.installApk(res.filePath);
        }
        if (btn && lbl) {
          btn.disabled = false;
          lbl.textContent = "重新拉起系统安装界面";
        }
      } else {
        if (msg) msg.textContent = "校验通过！正在自动关闭并覆盖更新，几秒后将自动重新打开新版客户端...";
        if (btn && lbl) lbl.textContent = "正在重启至新版本...";
      }
    } catch (e) {
      if (err) { err.style.display = "block"; err.textContent = "安装失败：" + e.message; }
      if (btn && lbl) { btn.disabled = false; lbl.textContent = "重试安装"; }
    }
  }

  async function pollUpdateProgress(info) {
    if (updPollTimer) { clearTimeout(updPollTimer); updPollTimer = null; }
    try {
      const r = await fetch("/api/update/status", { cache: "no-store" });
      const st = await r.json();
      renderUpdateProgress(st, info);
      if (st.state === "downloading" || st.state === "verifying") {
        updPollTimer = setTimeout(() => pollUpdateProgress(info), 500);
      } else if (st.state === "ready") {
        // 下载校验完成后自动触发安装流程
        await triggerApplyUpdate(info);
      }
    } catch {
      updPollTimer = setTimeout(() => pollUpdateProgress(info), 1200);
    }
  }

  async function startAutoUpdate(info) {
    renderUpdateProgress({ state: "downloading", percent: 1, message: "正在启动后台下载..." }, info);
    try {
      const r = await fetch("/api/update/download", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          downloadUrl: info.downloadUrl,
          mirrorUrl: info.mirrorUrl,
          version: info.latestVersion,
          assetName: info.assetName,
        }),
      });
      const res = await r.json();
      if (!r.ok || !res.ok) throw new Error(res.error || "启动下载失败");
      pollUpdateProgress(info);
    } catch (e) {
      renderUpdateProgress({ state: "error", percent: 0, message: "启动下载失败", error: e.message }, info);
    }
  }

  document.getElementById("checkUpdateBtn").onclick = () => checkAppUpdate(true);

