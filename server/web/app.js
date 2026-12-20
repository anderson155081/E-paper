"use strict";

const $ = (s, r = document) => r.querySelector(s);
const view = $("#view");
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const PAGE_NAMES = { photo: "相框", weather: "天氣", stocks: "股票", test: "測試圖", quiet: "不刷新" };
const PAGE_COLORS = { photo: "var(--p-yellow)", weather: "var(--p-blue)", stocks: "var(--p-red)", quiet: "var(--ink)" };
const MARKETS = { tw: "台股", us: "美股", crypto: "加密貨幣" };
const DAY = "一二三四五六日";

/* ---------------- api ---------------- */
class AuthError extends Error { constructor() { super("請先登入"); } }

async function api(path, opts = {}) {
  const init = { ...opts, headers: { ...(opts.body && !(opts.body instanceof FormData) ? { "content-type": "application/json" } : {}), ...opts.headers } };
  if (init.body && !(init.body instanceof FormData) && typeof init.body !== "string") init.body = JSON.stringify(init.body);
  let r;
  try { r = await fetch("/api/app" + path, init); }
  catch { throw new Error("連不上伺服器，請確認網路連線，或伺服器是否開著"); }
  if (r.status === 401 && path !== "/login") { showLogin(); throw new AuthError(); }
  if (!r.ok) {
    let msg = `發生錯誤（${r.status}）`;
    try { const j = await r.json(); if (typeof j.detail === "string") msg = j.detail; else if (j.detail?.[0]?.msg) msg = j.detail[0].msg.replace(/^Value error, /, ""); } catch {}
    throw new Error(msg);
  }
  if (r.status === 204) return null;
  return r.headers.get("content-type")?.includes("json") ? r.json() : r;
}

/* ---------------- ui helpers ---------------- */
let toastTimer;
function toast(msg, err = false) {
  const t = $("#toast");
  t.textContent = msg; t.className = "toast" + (err ? " err" : ""); t.hidden = false;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => (t.hidden = true), 3200);
}
function openSheet(html, onMount) {
  const s = $("#sheet"), b = $("#sheet-backdrop");
  s.innerHTML = `<div class="grab"></div>${html}`; s.hidden = false; b.hidden = false;
  b.onclick = closeSheet;
  onMount?.(s);
  s.querySelector("input,button:not(.grab)")?.focus({ preventScroll: true });
}
function closeSheet() { $("#sheet").hidden = true; $("#sheet-backdrop").hidden = true; }
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeSheet(); });

function ago(iso) {
  if (!iso) return "從未";
  const s = Math.max(0, (Date.now() - new Date(iso)) / 1000);
  if (s < 60) return "剛剛";
  if (s < 3600) return `${Math.floor(s / 60)} 分鐘前`;
  if (s < 86400) return `${Math.floor(s / 3600)} 小時前`;
  return `${Math.floor(s / 86400)} 天前`;
}
const fmt = (n) => Number(n).toLocaleString("zh-TW", { maximumFractionDigits: 4 });
async function guard(fn) { try { return await fn(); } catch (e) { if (!(e instanceof AuthError)) toast(e.message, true); } }

/* ---------------- router ---------------- */
const screens = { wall, photos, stocks, schedule, settings };
let current = "wall", pollTimer;
function go(tab) {
  document.body.classList.remove("locked");
  current = tab;
  clearInterval(pollTimer);
  document.querySelectorAll(".tab").forEach((b) => b.setAttribute("aria-current", b.dataset.tab === tab ? "page" : "false"));
  try { localStorage.setItem("tab", tab); } catch {}
  window.scrollTo(0, 0);
  screens[tab]();
}
document.querySelectorAll(".tab").forEach((b) => (b.onclick = () => go(b.dataset.tab)));

/* ---------------- 登入 ---------------- */
function showLogin() {
  if (document.body.classList.contains("locked")) return;
  clearInterval(pollTimer);
  closeSheet();
  document.body.classList.add("locked");
  const back = current;
  view.innerHTML = `
    <form class="login" id="login" autocomplete="on">
      <img src="icon.png" alt="" class="login-icon">
      <h1>牆面</h1>
      <p class="sub">輸入密碼來控制牆上的電子紙</p>
      <input type="text" name="username" value="elec-paper" autocomplete="username" hidden>
      <label class="field"><span>密碼</span>
        <input class="input" type="password" id="pw" name="password" autocomplete="current-password" required></label>
      <p class="login-err" id="login-err" role="alert"></p>
      <button class="btn blue wide" id="login-btn">登入</button>
      <p class="hint">密碼在伺服器的 server/.env 裡（APP_PASSWORD）</p>
    </form>`;
  $("#pw").focus();
  $("#login").onsubmit = async (e) => {
    e.preventDefault();
    const btn = $("#login-btn"); btn.disabled = true; $("#login-err").textContent = "";
    try {
      await api("/login", { method: "POST", body: { password: $("#pw").value } });
      go(screens[back] ? back : "wall");
    } catch (err) {
      $("#login-err").textContent = err.message;
      $("#pw").select();
    }
    btn.disabled = false;
  };
}

/* ---------------- 牆面 ---------------- */
let orientation = "portrait", lastHash = null, pendingSince = 0;
async function wall() {
  view.innerHTML = `
    <header class="top">
      <div><h1>牆面</h1><div class="sub">家裡牆上的電子紙</div></div>
      <span class="pill" id="online"><span class="dot"></span><span>連線中…</span></span>
    </header>
    <div class="wall"><div class="frame ${orientation}" id="frame"><span class="hook"></span><div class="mat"><div class="empty">讀取中…</div></div></div></div>
    <div class="caption"><div class="now" id="now">　</div><div class="when" id="when">　</div></div>
    <div class="section"><h2>推送到牆上</h2><span class="aside">約 30 秒後開始刷新</span></div>
    <div class="tiles">
      ${tile("photo", "g-yellow", "相框", "換下一張", '<rect x="4" y="5" width="16" height="14" rx="2"/><path d="M5 17l4.5-4 3.5 3 2.5-2 3.5 3"/>')}
      ${tile("weather", "g-blue", "天氣", "天氣與空品", '<path d="M7 17h10a3.5 3.5 0 0 0 0-7 5 5 0 0 0-9.6-1A4 4 0 0 0 7 17z"/>')}
      ${tile("stocks", "g-red", "股票", "報價與損益", '<path d="M4 16l5-5 3.5 3.5L20 7"/><path d="M15 7h5v5"/>')}
    </div>
    <div class="section"><h2>板子狀態</h2></div>
    <div class="facts">
      <div class="fact"><div class="v" id="f-seen">—</div><div class="k">上次連線</div></div>
      <div class="fact"><div class="v" id="f-rssi">—</div><div class="k">WiFi 訊號</div></div>
      <div class="fact"><div class="v" id="f-ms">—</div><div class="k">刷新耗時</div></div>
    </div>`;
  view.querySelectorAll(".tile").forEach((t) => (t.onclick = () => push(t.dataset.page, t)));
  const s = await guard(() => api("/settings"));
  if (s) { orientation = s.orientation; $("#frame").className = `frame ${orientation}`; }
  lastHash = null;
  await refreshWall();
  pollTimer = setInterval(refreshWall, 5000);
}
function tile(page, cls, name, hint, path) {
  return `<button class="tile" data-page="${page}"><span class="glyph ${cls}"><svg viewBox="0 0 24 24">${path}</svg></span><span><b>${name}</b><small>${hint}</small></span></button>`;
}
async function refreshWall() {
  if (current !== "wall") return;
  let s;
  try { s = await api("/status"); } catch (e) { setOnline(false, "伺服器離線"); return; }
  setOnline(s.device.online, s.device.online ? "牆面在線" : "板子離線");
  const frame = $("#frame");
  if (!frame) return;
  if (s.current && s.current.hash !== lastHash) {
    lastHash = s.current.hash;
    const img = new Image();
    img.alt = `牆上目前的畫面：${PAGE_NAMES[s.current.page] || s.current.page}`;
    img.onload = () => { const m = frame.querySelector(".mat"); m.replaceChildren(img); };
    img.src = `/api/app/preview.png?h=${s.current.hash}`;
  } else if (!s.current) {
    frame.querySelector(".mat").innerHTML = '<div class="empty">還沒有畫面</div>';
  }
  frame.classList.toggle("refreshing", Date.now() - pendingSince < 40000);
  $("#now").textContent = s.current ? `現在顯示：${PAGE_NAMES[s.current.page] || s.current.page}` : "牆上還沒有畫面";
  $("#when").textContent = s.current ? `${ago(s.current.created_at)}更新` : "按下方按鈕推送第一個畫面";
  $("#f-seen").textContent = s.device.seen_at ? ago(s.device.seen_at) : "—";
  $("#f-rssi").textContent = s.device.rssi ? `${s.device.rssi}` : "—";
  $("#f-rssi").title = "dBm，越接近 0 越好";
  $("#f-ms").textContent = s.device.last_refresh_ms ? `${Math.round(s.device.last_refresh_ms / 1000)} 秒` : "—";
}
function setOnline(on, label) {
  const p = $("#online"); if (!p) return;
  p.querySelector(".dot").className = "dot" + (on ? " on" : "");
  p.lastElementChild.textContent = label;
}
async function push(page, el) {
  if (el) el.setAttribute("aria-busy", "true");
  await guard(async () => {
    await api("/push", { method: "POST", body: { page } });
    pendingSince = Date.now();
    toast(`已送出「${PAGE_NAMES[page]}」，牆面會在 30 秒內開始刷新`);
    lastHash = null;
    await refreshWall();
  });
  if (el) el.removeAttribute("aria-busy");
}

/* ---------------- 相片 ---------------- */
let wallPhotoId = null;
async function photos() {
  view.innerHTML = `
    <header class="top">
      <div><h1>相片</h1><div class="sub" id="pcount">　</div></div>
      <button class="btn blue" id="add">加入照片</button>
    </header>
    <div id="pgrid"></div>`;
  $("#add").onclick = () => $("#file").click();
  const s = await guard(() => api("/settings"));
  if (s) orientation = s.orientation;
  await drawPhotos();
}
let previewVersion = Date.now();
async function drawPhotos(busy = 0) {
  const list = await guard(() => api("/photos"));
  if (!list) return;
  $("#pcount").textContent = list.length ? `${list.length} 張，依順序輪播` : "還沒有照片";
  const g = $("#pgrid");
  if (!list.length && !busy) {
    g.innerHTML = `<div class="list"><div class="empty-note"><b>從手機相簿挑幾張作品</b>上傳後會自動轉成電子紙的六色，在牆上輪流顯示。</div></div>`;
    return;
  }
  g.className = "grid";
  g.innerHTML = Array.from({ length: busy }, () => `<div class="ph busy">轉換中…</div>`).join("") +
    list.map((p) => `<button class="ph" data-id="${p.id}" aria-label="${esc(p.filename)}">
      <img loading="lazy" src="/api/app/photos/${p.id}/preview.png?v=${previewVersion}" alt="">
    </button>`).join("");
  g.querySelectorAll(".ph[data-id]").forEach((b) => (b.onclick = () => photoSheet(Number(b.dataset.id), list)));
}
$("#file").onchange = async (e) => {
  const files = [...e.target.files]; e.target.value = "";
  if (!files.length) return;
  if (current !== "photos") go("photos");
  await drawPhotos(files.length);
  const fd = new FormData(); files.forEach((f) => fd.append("files", f, f.name));
  const r = await guard(() => api("/photos", { method: "POST", body: fd }));
  if (r) toast(`已加入 ${r.added.length} 張照片`);
  await drawPhotos();
};
function photoSheet(id, list) {
  const i = list.findIndex((p) => p.id === id);
  openSheet(`
    <h3>照片</h3>
    <div class="big-preview"><img src="/api/app/photos/${id}/preview.png?v=${previewVersion}" alt="六色轉換後的預覽"></div>
    <div class="actions">
      <button class="btn blue wide" data-a="push">推送到牆上</button>
      <button class="btn ghost wide" data-a="focus">調整顯示範圍</button>
      <div class="two">
        <button class="btn ghost" data-a="up" ${i === 0 ? "disabled" : ""}>往前移</button>
        <button class="btn ghost" data-a="down" ${i === list.length - 1 ? "disabled" : ""}>往後移</button>
      </div>
      <button class="btn danger wide" data-a="del">刪除照片</button>
    </div>`, (s) => {
    s.querySelectorAll("[data-a]").forEach((b) => (b.onclick = async () => {
      const a = b.dataset.a;
      if (a === "focus") { focusEditor(list[i]); return; }
      if (a === "push") {
        await guard(async () => { await api(`/photos/${id}/push`, { method: "POST" }); toast("已推送，牆面會在 30 秒內開始刷新"); });
        closeSheet(); return;
      }
      if (a === "del") {
        if (!confirm("確定要刪除這張照片？")) return;
        await guard(() => api(`/photos/${id}`, { method: "DELETE" })); toast("已刪除照片");
      } else {
        const ids = list.map((p) => p.id), j = a === "up" ? i - 1 : i + 1;
        [ids[i], ids[j]] = [ids[j], ids[i]];
        await guard(() => api("/photos/order", { method: "POST", body: { ids } }));
      }
      closeSheet(); drawPhotos();
    }));
  });
}

// Drag the photo inside a wall-shaped window to choose which part shows when it's cropped.
// focus_x / focus_y (0–1) behave exactly like CSS object-position, which is how the server crops.
function focusEditor(p) {
  let fx = p.focus_x ?? 0.5, fy = p.focus_y ?? 0.5, axis = "x", over = 0;
  const land = orientation === "landscape";
  openSheet(`
    <h3>調整顯示範圍</h3>
    <p class="sub" id="fhint" style="color:var(--muted);margin:-8px 0 14px">拖曳照片，選擇牆上要顯示的部分</p>
    <div class="crop${land ? " land" : ""}" id="crop"><img id="cimg" src="/api/app/photos/${p.id}/image.jpg" alt="" draggable="false"></div>
    <div class="nudge">
      <button class="btn ghost" data-n="-1" aria-label="往前移">◀</button>
      <button class="btn ghost" data-n="0">置中</button>
      <button class="btn ghost" data-n="1" aria-label="往後移">▶</button>
    </div>
    <div class="actions">
      <button class="btn blue wide" id="fpush">儲存並推送到牆上</button>
      <button class="btn ghost wide" id="fsave">儲存</button>
    </div>`, (sh) => {
    const crop = $("#crop"), img = $("#cimg");
    const apply = () => { img.style.objectPosition = `${fx * 100}% ${fy * 100}%`; };
    const clamp = (v) => Math.min(1, Math.max(0, v));
    img.onload = () => {
      const cw = crop.clientWidth, ch = crop.clientHeight, s = Math.max(cw / img.naturalWidth, ch / img.naturalHeight);
      const ox = img.naturalWidth * s - cw, oy = img.naturalHeight * s - ch;
      axis = ox >= oy ? "x" : "y"; over = Math.max(ox, oy);
      if (over < 2) $("#fhint").textContent = "這張照片的比例跟牆面一樣，不需要調整";
      else if (axis === "y") {
        $("#fhint").textContent = "上下拖曳照片，選擇牆上要顯示的部分";
        sh.querySelector('[data-n="-1"]').textContent = "▲"; sh.querySelector('[data-n="1"]').textContent = "▼";
      }
      apply();
    };
    let start = null;
    crop.onpointerdown = (e) => { if (over < 2) return; crop.setPointerCapture(e.pointerId); crop.classList.add("dragging");
      start = { x: e.clientX, y: e.clientY, fx, fy }; };
    crop.onpointermove = (e) => {
      if (!start) return;
      if (axis === "x") fx = clamp(start.fx - (e.clientX - start.x) / over);
      else fy = clamp(start.fy - (e.clientY - start.y) / over);
      apply();
    };
    crop.onpointerup = crop.onpointercancel = () => { start = null; crop.classList.remove("dragging"); };
    sh.querySelectorAll("[data-n]").forEach((b) => (b.onclick = () => {
      const n = Number(b.dataset.n);
      if (n === 0) { fx = 0.5; fy = 0.5; }
      else if (axis === "x") fx = clamp(fx + n * 0.1); else fy = clamp(fy + n * 0.1);
      apply();
    }));
    const save = async (andPush) => {
      const ok = await guard(async () => {
        await api(`/photos/${p.id}`, { method: "PATCH", body: { focus_x: fx, focus_y: fy } });
        if (andPush) await api(`/photos/${p.id}/push`, { method: "POST" });
        return true;
      });
      if (!ok) return;
      previewVersion = Date.now();
      toast(andPush ? "已儲存並推送，牆面會在 30 秒內開始刷新" : "已儲存顯示範圍");
      closeSheet(); drawPhotos();
    };
    $("#fsave").onclick = () => save(false);
    $("#fpush").onclick = () => save(true);
  });
}

/* ---------------- 股票 ---------------- */
let symbols = [];
async function stocks() {
  view.innerHTML = `
    <header class="top">
      <div><h1>股票</h1><div class="sub">持股只記數量，不記成本</div></div>
      <button class="btn blue" id="addsym">新增</button>
    </header>
    <div id="symlist"></div>`;
  $("#addsym").onclick = () => symbolSheet(null);
  symbols = (await guard(() => api("/symbols"))) || [];
  drawSymbols();
}
function drawSymbols() {
  const el = $("#symlist");
  if (!symbols.length) {
    el.innerHTML = `<div class="list"><div class="empty-note"><b>還沒有自選股</b>按「新增」加入台股、美股或比特幣。</div></div>`;
    return;
  }
  el.innerHTML = Object.entries(MARKETS).map(([m, label]) => {
    const rows = symbols.map((s, i) => ({ ...s, i })).filter((s) => s.market === m);
    if (!rows.length) return "";
    return `<div class="section"><h2>${label}</h2></div><div class="list">` + rows.map((s) => `
      <button class="row" data-i="${s.i}">
        <span class="badge" style="background:${m === "tw" ? "var(--p-red)" : m === "us" ? "var(--p-blue)" : "var(--p-yellow)"}">${esc(s.code.slice(0, 4))}</span>
        <span class="main"><span class="title">${esc(s.name)}</span><br><span class="meta">${esc(s.code)}</span></span>
        <span class="end ${s.quantity ? "has" : ""}">${s.quantity ? `${fmt(s.quantity)} ${m === "crypto" ? "顆" : "股"}` : "未持有"}</span>
        <span class="chev"></span>
      </button>`).join("") + `</div>`;
  }).join("");
  el.querySelectorAll(".row").forEach((b) => (b.onclick = () => symbolSheet(Number(b.dataset.i))));
}
function symbolSheet(i) {
  const s = i === null ? { market: "tw", code: "", name: "", quantity: 0 } : { ...symbols[i] };
  openSheet(`
    <h3>${i === null ? "新增自選股" : esc(s.name)}</h3>
    <div class="field"><span>市場</span><div class="seg-ctl" id="mk">
      ${Object.entries(MARKETS).map(([m, l]) => `<button type="button" data-m="${m}" aria-pressed="${s.market === m}">${l}</button>`).join("")}
    </div></div>
    <label class="field"><span id="code-l">代號</span><input class="input" id="code" value="${esc(s.code)}" autocapitalize="characters" autocomplete="off"></label>
    <label class="field"><span>顯示名稱</span><input class="input" id="name" value="${esc(s.name)}" placeholder="例如 台積電"></label>
    <label class="field"><span id="qty-l">持有數量</span><input class="input" id="qty" inputmode="decimal" value="${s.quantity || ""}" placeholder="0 表示只看報價"></label>
    <div class="actions">
      <button class="btn blue wide" id="save">儲存</button>
      ${i === null ? "" : '<button class="btn danger wide" id="del">移除</button>'}
    </div>`, (sh) => {
    const setM = (m) => {
      s.market = m;
      sh.querySelectorAll("#mk button").forEach((b) => b.setAttribute("aria-pressed", b.dataset.m === m));
      $("#code-l").textContent = m === "tw" ? "股票代號（例如 2330）" : m === "us" ? "美股代號（例如 AAPL）" : "幣別";
      $("#qty-l").textContent = m === "crypto" ? "持有數量（顆）" : "持有股數";
      if (m === "crypto") { $("#code").value = "BTC"; if (!$("#name").value) $("#name").value = "比特幣"; }
    };
    sh.querySelectorAll("#mk button").forEach((b) => (b.onclick = () => setM(b.dataset.m)));
    setM(s.market);
    $("#save").onclick = async () => {
      const code = $("#code").value.trim(), name = $("#name").value.trim() || code;
      const quantity = Number($("#qty").value || 0);
      if (!code) return toast("請輸入代號", true);
      if (!(quantity >= 0)) return toast("數量要是 0 或正數", true);
      const next = [...symbols]; const item = { market: s.market, code, name, quantity };
      if (i === null) next.push(item); else next[i] = item;
      if (await guard(() => api("/symbols", { method: "PUT", body: next })) !== undefined) {
        symbols = next; closeSheet(); drawSymbols(); toast("已儲存，下次刷新股票頁時生效");
      }
    };
    if (i !== null) $("#del").onclick = async () => {
      const next = symbols.filter((_, j) => j !== i);
      if (await guard(() => api("/symbols", { method: "PUT", body: next })) !== undefined) { symbols = next; closeSheet(); drawSymbols(); }
    };
  });
}

/* ---------------- 排程 ---------------- */
let slots = [];
async function schedule() {
  view.innerHTML = `
    <header class="top">
      <div><h1>排程</h1><div class="sub">沒有排到的時間會顯示相框</div></div>
      <button class="btn blue" id="addslot">新增</button>
    </header>
    <div id="ribbon-wrap"></div>
    <div class="section"><h2>時段</h2></div>
    <div id="slotlist"></div>`;
  $("#addslot").onclick = () => slotSheet(null);
  slots = (await guard(() => api("/schedule"))) || [];
  drawSlots();
}
const mins = (t) => { const [h, m] = t.split(":").map(Number); return h * 60 + m; };
function drawSlots() {
  const now = new Date(), wd = (now.getDay() + 6) % 7, nowM = now.getHours() * 60 + now.getMinutes();
  const segs = [];
  slots.forEach((s) => {
    const a = mins(s.start), b = mins(s.end);
    if (a < b) { if (s.weekdays.includes(wd)) segs.push([a, b, s.page]); }
    else {
      if (s.weekdays.includes(wd)) segs.push([a, 1440, s.page]);
      if (s.weekdays.includes((wd + 6) % 7)) segs.push([0, b, s.page]);
    }
  });
  $("#ribbon-wrap").innerHTML = `
    <div class="section" style="margin-top:4px"><h2>今天，星期${DAY[wd]}</h2></div>
    <div class="ribbon" role="img" aria-label="今天的排程時間軸">
      ${segs.map(([a, b, p]) => `<span class="seg" style="left:${a / 14.4}%;width:${(b - a) / 14.4}%;background:${PAGE_COLORS[p]}"></span>`).join("")}
      <span class="nowline" style="left:${nowM / 14.4}%"></span>
    </div>
    <div class="ticks"><span>0</span><span>6</span><span>12</span><span>18</span><span>24</span></div>
    <div class="legend">${["photo", "weather", "stocks", "quiet"].map((p) => `<span><i style="background:${PAGE_COLORS[p]}"></i>${PAGE_NAMES[p]}</span>`).join("")}</div>`;
  const el = $("#slotlist");
  if (!slots.length) { el.innerHTML = `<div class="list"><div class="empty-note"><b>沒有任何時段</b>整天都會輪播相框。</div></div>`; return; }
  el.innerHTML = `<div class="list">` + slots.map((s, i) => `
    <button class="row" data-i="${i}">
      <span class="badge" style="background:${PAGE_COLORS[s.page]}"></span>
      <span class="main"><span class="title">${PAGE_NAMES[s.page]}</span><br><span class="meta">${dayLabel(s.weekdays)}</span></span>
      <span class="end has">${s.start}–${s.end}</span><span class="chev"></span>
    </button>`).join("") + `</div>`;
  el.querySelectorAll(".row").forEach((b) => (b.onclick = () => slotSheet(Number(b.dataset.i))));
}
function dayLabel(d) {
  const k = d.join(",");
  if (k === "0,1,2,3,4,5,6") return "每天";
  if (k === "0,1,2,3,4") return "週一到週五";
  if (k === "5,6") return "週末";
  return d.map((x) => "週" + DAY[x]).join("、");
}
function slotSheet(i) {
  const s = i === null ? { start: "07:00", end: "09:00", weekdays: [0, 1, 2, 3, 4, 5, 6], page: "weather" } : { ...slots[i], weekdays: [...slots[i].weekdays] };
  openSheet(`
    <h3>${i === null ? "新增時段" : "編輯時段"}</h3>
    <div class="field"><span>顯示</span><div class="seg-ctl" id="pg">
      ${["weather", "stocks", "photo", "quiet"].map((p) => `<button type="button" data-p="${p}" aria-pressed="${s.page === p}">${PAGE_NAMES[p]}</button>`).join("")}
    </div></div>
    <div class="two">
      <label class="field"><span>開始</span><input class="input" type="time" id="st" value="${s.start}"></label>
      <label class="field"><span>結束</span><input class="input" type="time" id="en" value="${s.end}"></label>
    </div>
    <div class="field"><span>星期</span><div class="days" id="dw">
      ${[...DAY].map((c, d) => `<button type="button" data-d="${d}" aria-pressed="${s.weekdays.includes(d)}" aria-label="星期${c}">${c}</button>`).join("")}
    </div></div>
    <div class="actions">
      <button class="btn blue wide" id="save">儲存</button>
      ${i === null ? "" : '<button class="btn danger wide" id="del">刪除時段</button>'}
    </div>`, (sh) => {
    sh.querySelectorAll("#pg button").forEach((b) => (b.onclick = () => {
      s.page = b.dataset.p; sh.querySelectorAll("#pg button").forEach((x) => x.setAttribute("aria-pressed", x === b));
    }));
    sh.querySelectorAll("#dw button").forEach((b) => (b.onclick = () => {
      const d = Number(b.dataset.d);
      s.weekdays = s.weekdays.includes(d) ? s.weekdays.filter((x) => x !== d) : [...s.weekdays, d].sort();
      b.setAttribute("aria-pressed", s.weekdays.includes(d));
    }));
    const save = async (next) => {
      if (await guard(() => api("/schedule", { method: "PUT", body: next })) !== undefined) {
        slots = next; closeSheet(); drawSlots(); toast("排程已更新");
      }
    };
    $("#save").onclick = () => {
      const item = { page: s.page, start: $("#st").value, end: $("#en").value, weekdays: s.weekdays };
      if (!item.weekdays.length) return toast("至少選一天", true);
      if (item.start === item.end) return toast("開始和結束不能一樣", true);
      const next = [...slots]; if (i === null) next.push(item); else next[i] = item; save(next);
    };
    if (i !== null) $("#del").onclick = () => save(slots.filter((_, j) => j !== i));
  });
}

/* ---------------- 設定 ---------------- */
async function settings() {
  const s = await guard(() => api("/settings"));
  if (!s) return;
  view.innerHTML = `
    <header class="top"><div><h1>設定</h1><div class="sub">改完立即儲存</div></div></header>
    <div class="section" style="margin-top:4px"><h2>擺放方向</h2></div>
    <div class="orient" id="or">
      <button data-o="portrait" aria-pressed="${s.orientation === "portrait"}"><i style="width:30px;height:40px"></i>直式</button>
      <button data-o="landscape" aria-pressed="${s.orientation === "landscape"}"><i style="width:40px;height:30px"></i>橫式</button>
    </div>
    <div class="section"><h2>相框</h2></div>
    <div class="list">
      <label class="switch-row"><span>換下一張照片</span>
        <select class="select" id="pi">${[1, 2, 3, 4, 6, 12, 24].map((h) => `<option value="${h}" ${s.photo_interval_hours == h ? "selected" : ""}>每 ${h} 小時</option>`).join("")}</select></label>
      <label class="switch-row"><span>右下角顯示日期</span><span class="switch"><input type="checkbox" id="sd" ${s.show_date ? "checked" : ""}></span></label>
    </div>
    <div class="section"><h2>刷新</h2><span class="aside">牆面每次刷新會閃約 30 秒</span></div>
    <div class="list">
      <label class="switch-row"><span>自動刷新最短間隔</span>
        <select class="select" id="mg">${[30, 60, 90, 120, 180].map((m) => `<option value="${m}" ${s.min_gap_minutes == m ? "selected" : ""}>${m} 分鐘</option>`).join("")}</select></label>
      <label class="switch-row"><span>手動推送後維持</span>
        <select class="select" id="mh">${[[30, "30 分鐘"], [60, "1 小時"], [120, "2 小時"], [0, "到下一個排程時段"]].map(([m, l]) => `<option value="${m}" ${s.manual_hold_minutes == m ? "selected" : ""}>${l}</option>`).join("")}</select></label>
      <button class="row" id="test"><span class="main"><span class="title">顯示測試圖</span><br><span class="meta">檢查六種顏色和方向是否正確</span></span><span class="chev"></span></button>
    </div>
    <div class="actions" style="margin-top:28px"><button class="btn danger wide" id="logout">登出</button></div>
    <p class="sub" style="color:var(--muted);font-size:13px;margin-top:18px;text-align:center">伺服器 ${esc(location.host)}</p>`;
  const save = async (patch) => {
    Object.assign(s, patch);
    if (await guard(() => api("/settings", { method: "PUT", body: s })) !== undefined) toast("已儲存，下次刷新時套用");
  };
  view.querySelectorAll("#or button").forEach((b) => (b.onclick = () => {
    view.querySelectorAll("#or button").forEach((x) => x.setAttribute("aria-pressed", x === b));
    orientation = b.dataset.o; save({ orientation });
  }));
  $("#pi").onchange = (e) => save({ photo_interval_hours: Number(e.target.value) });
  $("#mg").onchange = (e) => save({ min_gap_minutes: Number(e.target.value) });
  $("#mh").onchange = (e) => save({ manual_hold_minutes: Number(e.target.value) });
  $("#sd").onchange = (e) => save({ show_date: e.target.checked });
  $("#test").onclick = () => push("test");
  $("#logout").onclick = async () => { await guard(() => api("/logout", { method: "POST" })); showLogin(); };
}

/* ---------------- boot ---------------- */
let start = "wall";
try { start = localStorage.getItem("tab") || "wall"; } catch {}
go(screens[start] ? start : "wall");
