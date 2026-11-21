// PRTS archive text is published independently of Story and media recovery.
(() => {
  const W = window.WebUI, esc = W.escapeHtml;
  const ui = (en, zh) => String(window.WEBUI_UI_LOCALE || "zh").startsWith("zh") ? zh : en;
  const state = {data: null, language: "", token: 0, detailToken: 0, shards: new Map()};
  const root = () => document.getElementById("gameplay-archives-app");
  const active = () => document.body.dataset.activeView === "gameplay" && W.gameplayTabs?.kind === "archive";
  const plain = value => String(value || "").replace(/<[^>]*>/g, "");
  const normalized = value => plain(value).normalize("NFKC").toLocaleLowerCase();
  const currentLanguage = () => String(document.getElementById("language")?.value || "CN").toUpperCase();
  async function json(url) {
    const response = await fetch(url, {cache: "no-cache"});
    if (!response.ok) throw new Error(`HTTP ${response.status}: ${url}`);
    return response.json();
  }
  const prefix = () => `data/lang/${encodeURIComponent(state.language)}/gameplay/archives/`;
  function sourceList(sources) {
    return `<ul>${sources.map(s => `<li><code>${esc(s.table)} · ${esc(s.row)}${s.field ? ` · ${esc(s.field)}` : ""}</code></li>`).join("")}</ul>`;
  }
  function syncUrl() {
    const url = new URL(location.href);
    for (const [key, value] of [["archiveQ", root().querySelector("#archive-search").value], ["archiveCategory", root().querySelector("#archive-category").value]]) {
      if (value) url.searchParams.set(key, value); else url.searchParams.delete(key);
    }
    history.replaceState(history.state, "", url);
  }
  function renderList() {
    const r = root(), query = normalized(r.querySelector("#archive-search").value).trim();
    const category = r.querySelector("#archive-category").value;
    const selected = new URLSearchParams(location.search).get("archive");
    const rows = state.data.archives.filter(row => (!category || row.category === category) && (!query ||
      normalized([row.title, row.id, ...row.aliases, row.searchText].join("\n")).includes(query)));
    r.querySelector("#archive-count").textContent = `${rows.length} / ${state.data.archives.length} ${ui("archives", "份檔案")}`;
    r.querySelector("#archive-list").innerHTML = rows.length ? rows.map(row => `<button class="archive-row" type="button" data-archive-id="${esc(row.id)}" aria-current="${row.id === selected ? "true" : "false"}"><strong>${esc(row.title)}</strong><span>${esc(row.category)} · ${row.entryCount} ${ui("sections", "篇")}</span></button>`).join("") : `<p class="archive-message">${ui("No matching archives. Try a title, ID or text excerpt.", "沒有符合的檔案。試試名稱、ID 或正文片段。")}</p>`;
  }
  async function select(id, updateUrl = true) {
    const token = ++state.detailToken, language = state.language;
    const panel = root().querySelector("#archive-detail");
    const row = state.data.archives.find(row => row.id === id || row.aliases.includes(id));
    if (!row) {panel.textContent = id ? ui("Archive not found in this publication.", "這份資料中找不到指定檔案。") : ui("Select an archive to read its original text.", "選擇檔案，閱讀原文與來源。"); return;}
    if (updateUrl) {
      const url = new URL(location.href); url.searchParams.set("archive", row.id);
      history.pushState(history.state, "", url); renderList();
    }
    panel.textContent = ui("Loading archive…", "正在讀取檔案…");
    try {
      if (!/^archives\/[a-f0-9]+\.json$/.test(row.detail)) throw new Error("Invalid archive detail path");
      if (!state.shards.has(row.detail)) state.shards.set(row.detail, json(prefix() + row.detail).catch(error => {state.shards.delete(row.detail);throw error;}));
      const shard = await state.shards.get(row.detail);
      if (token !== state.detailToken || language !== state.language) return;
      if (shard.schema !== state.data.schema || shard.language !== language || !shard.records?.[row.id]) throw new Error("Invalid archive record");
      const record = shard.records[row.id];
      panel.innerHTML = `<header><h2>${esc(record.title)}</h2><p class="archive-meta">${esc(record.pages.map(p => p.title).join(" / "))} · ${esc(record.category.title)}</p></header>
        <p class="archive-note">${ui("Original game text. Images, audio playback and acquisition locations are not verified here.", "以下為遊戲原文；圖片、實際音訊與取得地點尚未查核。")}</p>
        ${record.entries.map(entry => `<section class="archive-entry">${record.entries.length>1||entry.title!==record.title?`<h3>${esc(entry.title || entry.contentTitle || entry.id)}</h3>`:""}
          ${entry.description ? `<p class="archive-description">${esc(plain(entry.description))}</p>` : ""}
          ${entry.contentTitle && entry.contentTitle !== entry.title ? `<p class="archive-meta">${ui("Original heading: ", "原文標題：")}${esc(plain(entry.contentTitle))}</p>` : ""}
          ${entry.contentKind === "radio_transcript" ? `<p class="archive-note">${ui("Radio transcript", "錄音文字稿")}</p>` : ""}
          ${entry.paragraphs.length ? entry.paragraphs.map(p => `<p class="archive-text">${p.speaker ? `<strong>${esc(p.speaker)}：</strong>` : ""}${esc(plain(p.text))}</p>`).join("") : `<p>${ui("No supported text was found for this entry.", "此篇尚未找到可讀取的正文。")}</p>`}
          <details class="archive-sources"><summary>${ui("Text sources", "正文資料來源")}</summary>${sourceList([...entry.sources, ...entry.contentTitleSources, ...entry.paragraphs.flatMap(p => p.sources)])}</details>
        </section>`).join("")}
        ${record.gaps.length ? `<details class="archive-sources"><summary>${ui("Unresolved references", "尚未對應的資料")} (${record.gaps.length})</summary><ul>${record.gaps.map(g => `<li>${esc(g)}</li>`).join("")}</ul></details>` : ""}
        <details class="archive-sources"><summary>${ui("Classification and publication", "分類來源與資料版本")}</summary>${sourceList([...record.titleSources, ...record.category.sources, ...record.pages.flatMap(p => p.sources), ...record.sources])}<p>${esc(state.data.generatedAt)}</p><a href="${esc(prefix() + row.detail)}" target="_blank" rel="noopener">${ui("Open source JSON", "開啟檔案 JSON")}</a><pre>${esc(JSON.stringify(state.data.inputs, null, 2))}</pre></details>`;
      panel.scrollTop = 0;
      if(updateUrl&&matchMedia('(max-width:760px)').matches)panel.scrollIntoView({block:'start'});
    } catch (error) {
      if (token !== state.detailToken) return;
      panel.innerHTML = `<p>${esc(error.message)}</p><button type="button" data-archive-id="${esc(row.id)}">${ui("Retry", "重試")}</button>`;
    }
  }
  function renderShell() {
    const params = new URLSearchParams(location.search), r = root();
    const categories = [...new Set(state.data.archives.map(row => row.category))].filter(Boolean).sort();
    r.innerHTML = `<div class="archives-layout"><aside class="archives-sidebar" aria-label="${ui("Archive search", "搜尋檔案")}"><div class="archives-filters">
      <label for="archive-search">${ui("Search title, ID or original text", "搜尋名稱、ID 或正文")}</label><input id="archive-search" type="search" value="${esc(params.get("archiveQ") || "")}">
      <label for="archive-category">${ui("Category", "類型")}</label><select id="archive-category"><option value="">${ui("All categories", "所有類型")}</option>${categories.map(c => `<option value="${esc(c)}">${esc(c)}</option>`).join("")}</select>
      <p id="archive-count" role="status"></p></div><nav id="archive-list" aria-label="${ui("Archive results", "檔案搜尋結果")}"></nav></aside><article id="archive-detail" tabindex="-1" aria-live="polite"></article></div>`;
    r.querySelector("#archive-category").value = params.get("archiveCategory") || "";
    r.querySelector("#archive-search").oninput = () => {syncUrl();renderList();};
    r.querySelector("#archive-category").onchange = () => {syncUrl();renderList();};
    r.onclick = event => {const button = event.target.closest("[data-archive-id]"); if (button) void select(button.dataset.archiveId);};
    renderList();
    const selected=r.querySelector('[aria-current="true"]'), list=r.querySelector('#archive-list');
    if(selected)list.scrollTop=selected.offsetTop-list.offsetTop;
    void select(params.get("archive") || "", false);
  }
  async function load(force = false) {
    if (!root()) return;
    const language = currentLanguage(), token = ++state.token; ++state.detailToken;
    try {
      if (!state.data || language !== state.language || force) {
        state.data = null; root().textContent = ui("Loading archives…", "正在讀取檔案庫…");
        const data = await json(`data/lang/${encodeURIComponent(language)}/gameplay/archives/index.json`);
        if (token !== state.token) return;
        if (data.schema !== "endfield.gameplay-archives.v1" || data.language !== language || !Array.isArray(data.archives)) throw new Error("Invalid archive catalog");
        state.data = data; state.language = language; state.shards.clear();
      }
      if (active()) renderShell(); W.gameplayTabs?.render();
    } catch (error) {
      if (token !== state.token) return;
      root().innerHTML = `<div class="archive-message"><p>${ui("Archives could not be loaded. Run the archive refresh tool, then retry.", "無法讀取檔案庫。請執行桌面的 Refresh-Endfield-Archives.cmd 後重試。")}</p><p>${esc(error.message)}</p><button type="button">${ui("Retry", "重試")}</button></div>`;
      root().querySelector("button").onclick = () => void load(true);
    }
  }
  W.gameplayArchives = {load, count: () => state.language === currentLanguage() ? state.data?.archives.length : null};
  window.addEventListener("webui:ui-locale-changed", () => {if (active() && state.data) renderShell();});
})();
