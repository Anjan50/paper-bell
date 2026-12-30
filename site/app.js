import { candles, equityChart, clearCharts } from "./charts.js";
const REPO = "Anjan50/paper-bell", q = new URLSearchParams(location.search);
const BASE = q.get("data") && location.hostname === "localhost" ? q.get("data") : location.hostname.endsWith("github.io") ? `https://raw.githubusercontent.com/${REPO}/main/data/` : "../data/";
const $ = id => document.getElementById(id), main = $("main");
let D = null, pick = null, span = "5m", tab = "positions", draw = 0;
const store = new Map();

/* ---------- words and numbers ---------- */
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const safe = u => /^https?:\/\//.test(u) ? esc(u) : "#";
const num = (x, d = 2) => Number(x).toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
const usd = (x, d = 2) => "$" + num(Math.abs(x), d), px = x => usd(x);
const tone = x => x >= 0 ? "up" : "down", sgn = x => x >= 0 ? "+" : "−";
const gain = (x, d = 2) => `<span class="${tone(x)}">${sgn(x)}${usd(x, d)}</span>`;
const pct = (x, d = 2) => `<span class="${tone(x)}">${sgn(x)}${num(Math.abs(x), d)}%</span>`;
const clock = t => new Date(t * 1000).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
const day = iso => iso === "start" ? "Start" : new Date(iso + "T12:00").toLocaleDateString([], { weekday: "short", month: "short", day: "numeric" });
const when = t => new Date(t * 1000).toLocaleDateString([], { month: "short", day: "numeric" }) + ", " + clock(t);
const plural = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;
function ny(iso, hhmm) {
  const g = new Date(`${iso}T${hhmm}:00Z`), as = z => new Date(g.toLocaleString("en-US", { timeZone: z }));
  return (g.getTime() + (as("UTC") - as("America/New_York"))) / 1000;
}
const nyToday = () => new Date().toLocaleDateString("en-CA", { timeZone: "America/New_York" });

async function read(name, fallback) {
  const r = await fetch(BASE + name + "?t=" + Math.floor(Date.now() / 60000));
  if (r.ok) return r.json();
  if (r.status === 404 && fallback !== undefined) return fallback;
  throw new Error(`${name} answered ${r.status}`);
}
const file = s => s.replace("^", "");
async function rowsFor(name) {
  const key = name + D.state.updated;
  if (!store.has(key)) store.set(key, await read(`candles/${name}.json`, null).catch(() => null));
  return store.get(key);
}

/* ---------- frame ---------- */
function session() {
  const s = D.state, now = Date.now() / 1000, t = nyToday(), next = t < s.first_day ? s.first_day : t === s.day && !s.close_day?.startsWith(t) ? t : s.next_day > t ? s.next_day : t;
  const open = ny(next, "09:30"), close = ny(next, "16:00");
  if (t > s.last_day) return ["The experiment has ended", false];
  const left = x => { const m = Math.max(1, Math.round((x - now) / 60)); return m < 60 ? `${m} min` : m < 1440 ? `${Math.floor(m / 60)} h ${m % 60} min` : plural(Math.round(m / 1440), "day"); };
  return now >= open && now < close ? [`Open, closes in ${left(close)}`, true] : now < open ? [`Closed, opens in ${left(open)}`, false] : ["Market closed", false];
}
function frame() {
  const s = D.state, all = s.equity - s.start_cash, today = s.equity - s.day_start, inv = s.equity - s.cash, e = D.equity;
  const sp = e.length > 1 && e[0].sp ? (e.at(-1).sp / e[0].sp - 1) * 100 : null, wins = D.trades.filter(t => t.pnl > 0).length;
  const [text, open] = session();
  $("bell").textContent = text; $("bell").className = open ? "open" : "";
  $("theme").textContent = document.documentElement.dataset.theme === "dark" ? "Light" : "Dark";
  const mins = Math.round((Date.now() / 1000 - s.updated) / 60);
  $("account").innerHTML = `<div class="main"><span>Account value</span><b>${usd(s.equity)}</b></div>
    <div><span>${s.day === nyToday() ? "Today" : "Last trading day"}</span><b>${gain(today)}</b></div><div><span>Since the start</span><b>${gain(all)} (${pct(all / s.start_cash * 100)})</b></div>
    ${sp === null ? "" : `<div><span>S&P 500, same time</span><b>${pct(sp)}</b></div>`}<div><span>Cash</span><b>${usd(s.cash, 0)}</b></div><div><span>In stocks</span><b>${usd(inv, 0)}</b></div>
    <div><span>Finished trades won</span><b>${D.trades.length ? `${wins} of ${D.trades.length}` : "None yet"}</b></div>
    <div class="checked">${s.day_number ? `Day ${s.day_number} of ${s.days_total}` : `Starts ${day(s.first_day)}`}<br>Prices checked ${mins < 2 ? "just now" : mins < 90 ? mins + " min ago" : when(s.updated)}</div>`;
}
function spark(points, up) {
  if (!points || points.length < 2) return "<span></span>";
  const lo = Math.min(...points), hi = Math.max(...points);
  return `<svg viewBox="0 0 58 24" aria-hidden="true"><path d="M${points.map((p, i) => (i / (points.length - 1) * 56 + 1).toFixed(1) + " " + (22 - (p - lo) / (hi - lo || 1) * 20).toFixed(1)).join("L")}" fill="none" stroke="var(--${up ? "up" : "down"})" stroke-width="1.6"/></svg>`;
}

/* ---------- trading screen ---------- */
function shelf() {
  const s = D.state, own = new Set([...s.positions, ...s.orders].map(x => x.symbol)), out = [];
  const add = (group, items) => items.length && out.push([group, items]);
  add("I own", s.positions.map(p => ({ id: p.symbol, kind: "position", x: p, name: p.name, price: p.last, change: (p.last / p.entry - 1) * 100, pts: p.path.map(a => a[1]) })));
  add("Orders waiting", s.orders.map(o => ({ id: o.symbol, kind: "order", x: o, name: o.name, price: o.limit, note: "limit", pts: s.ideas.find(i => i.symbol === o.symbol)?.chart })));
  const todays = D.trades.filter(t => t.sold_day === s.day).reverse();
  add("Sold today", todays.map(t => ({ id: "sold-" + t.id, kind: "trade", x: t, name: t.name, price: t.exit, change: (t.exit / t.entry - 1) * 100, pts: t.path.map(a => a[1]) })));
  const seen = new Set(own);
  add("Ideas", s.ideas.slice(0, 14).filter(i => !seen.has(i.symbol) && seen.add(i.symbol)).map(i => ({ id: i.symbol, kind: "idea", x: i, name: i.name, price: i.limit, note: i.confidence + "% sure", pts: i.chart })));
  add("Seen and skipped", (s.skipped || []).slice(0, 8).filter(i => !seen.has(i.symbol) && seen.add(i.symbol)).map(i => ({ id: i.symbol, kind: "skipped", x: i, name: i.name, price: i.limit, note: i.confidence + "% sure" })));
  add("Market", (s.market.indexes || []).filter(i => i.symbol !== "^VIX").map(i => ({ id: i.symbol, kind: "index", x: i, name: i.name, label: i.name, price: i.price, change: i.change, pts: i.points.map(a => a[1]) })));
  return out;
}
function chosen() {
  const all = shelf().flatMap(g => g[1]);
  if (pick?.startsWith("trade/")) { const t = D.trades.find(t => t.id === pick.slice(6)); if (t) return { id: "sold-" + t.id, kind: "trade", x: t, name: t.name, price: t.exit, change: (t.exit / t.entry - 1) * 100 }; }
  return all.find(i => i.id === pick) || all[0];
}
const TAG = { position: ["buy", "Holding"], order: ["wait", "Order waiting"], idea: ["", "On my list"], skipped: ["", "Skipped"], trade: ["sell", "Sold"], index: ["", "Index"] };
function levels(c) {
  const x = c.x;
  if (c.kind === "index") return [];
  const L = [{ price: x.entry ?? x.limit, title: x.entry ? "Bought" : "Would buy", color: "--blue", solid: true }, { price: x.stop, title: "Stop", color: "--down" }, { price: x.target, title: "Target", color: "--up" }];
  if (x.exit) L.push({ price: x.exit, title: "Sold", color: "--gold", solid: true });
  return L;
}
function ticket(c) {
  const x = c.x;
  if (c.kind === "index") {
    const v = D.state.market.indexes.find(i => i.symbol === "^VIX"), up = D.state.market.mood > 0;
    return `<div><h2>What this tells me</h2><p>${{ "^GSPC": "The S&P 500 follows about 500 of the biggest American companies. It is the number I try to beat.", "^IXIC": "The Nasdaq holds more technology companies, so it swings more.", "^DJI": "The Dow follows 30 large, older companies." }[c.id] || ""}</p>
      <ul class="kv"><li><span>Trend of 50 days</span><b class="${up ? "up" : "down"}">${up ? "Rising" : "Falling"}</b></li><li><span>Effect on my trades</span><b>${up ? "+3" : "−3"} points of confidence</b></li>${v ? `<li><span>Fear index (VIX)</span><b>${num(v.price)}, ${v.price < 20 ? "calm" : v.price < 30 ? "nervous" : "worried"}</b></li>` : ""}</ul></div>`;
  }
  const entry = x.entry ?? x.limit, qty = x.qty || 0, risk = (entry - x.stop) * qty, win = x.target ? (x.target - entry) * qty : null, st = D.strat[x.strategy];
  const [cls, word] = TAG[c.kind], result = c.kind === "trade" ? x.pnl : c.kind === "position" ? (x.last - x.entry) * x.qty : null;
  const ratio = win ? Math.min(80, Math.max(25, win / (win + risk) * 100)) : 0;
  return `<div><span class="tag ${cls}">${c.kind === "idea" && x.ordered ? "Order expired" : word}</span>
    ${result === null ? "" : `<p style="font-size:1.6rem;font-weight:700;margin:.4rem 0 0">${gain(result)}</p>`}
    <ul class="kv"><li><span>Strategy</span><b>${esc(st.name)}</b></li>${qty ? `<li><span>Shares</span><b>${num(qty, 0)}</b></li><li><span>Money used</span><b>${usd(entry * qty, 0)}</b></li>` : ""}
      <li><span>${x.entry ? "Bought at" : "Buy at or below"}</span><b>${px(entry)}</b></li><li><span>Stop, where I give up</span><b>${px(x.stop)}</b></li><li><span>Target</span><b>${x.target ? px(x.target) : "When the bounce is done"}</b></li>
      ${x.exit ? `<li><span>Sold at</span><b>${px(x.exit)}</b></li><li><span>Held</span><b>${when(x.bought)} to ${x.day === x.sold_day ? clock(x.sold) : when(x.sold)}</b></li>` : ""}</ul>
    ${qty ? `<div class="risk"><span class="l" style="flex:${win ? 100 - ratio : 100}">Risk ${usd(risk, 0)}</span>${win ? `<span class="w" style="flex:${ratio}">Reward ${usd(win, 0)}</span>` : ""}</div>` : ""}</div>
    <div><h3>${x.confidence}% confident it makes money</h3><div class="meter"><i style="width:${x.confidence}%"></i></div>
    <ul class="kv">${(x.parts || []).map(([k, v], i) => `<li><span>${esc(k)}</span><b>${i ? sgn(v) + Math.abs(v) : v + "%"}</b></li>`).join("")}</ul></div>
    ${x.news?.length ? `<div><h3>News on ${esc(x.symbol)}</h3><ul class="heads">${x.news.slice(0, 3).map(n => `<li><a href="${safe(n.link)}" target="_blank" rel="noopener">${esc(n.title)}</a> <span class="soft">${esc(n.source)}</span></li>`).join("")}</ul></div>` : ""}`;
}
function reason(c) {
  const x = c.x;
  if (c.kind === "index") return `<h2>${D.state.market.mood > 0 ? "The wind is behind most stocks" : "The market is a headwind"}</h2><p>${D.state.market.mood > 0 ? "The S&P 500 is above its 50-day average." : "The S&P 500 is below its 50-day average, so I trust new trades a little less."}</p>`;
  const no = c.kind === "idea" && !x.ordered && x.no, exit = x.exit_note;
  return `<h2>${c.kind === "trade" || c.kind === "position" ? "Why I bought it" : "Why it caught my eye"}</h2><p>${esc(x.why)}</p>
    ${exit ? `<h2 style="margin-top:.7rem">Why I sold it</h2><p>${esc(exit)}</p>` : ""}${no || (c.kind === "skipped" && x.no) ? `<h2 style="margin-top:.7rem">Why I did not buy it</h2><p>${esc(x.no)} I still follow it on paper, so I can learn if skipping was right.</p>` : ""}
    ${c.kind === "order" ? "<p class='soft'>The order only fills at my price or lower. If the price does not come to me today, I cancel it.</p>" : ""}${c.kind === "idea" && !no && !x.ordered ? "<p class='soft'>Orders go in just before the opening bell. The two best ideas get one.</p>" : ""}`;
}
function dock() {
  const s = D.state, ev = D.events.filter(e => e.t >= ny(s.day || s.first_day, "00:00")).reverse();
  const T = { positions: [`Positions (${s.positions.length})`, s.positions.length ? `<table><tr><th>Stock</th><th>Shares</th><th>Bought at</th><th>Now</th><th>Stop</th><th>Target</th><th>Profit or loss</th><th>Change</th></tr>${s.positions.map(p => `<tr data-go="${esc(p.symbol)}"><td><button class="link">${esc(p.symbol)}</button> <span class="soft">${esc(p.name)}</span></td><td>${num(p.qty, 0)}</td><td>${px(p.entry)}</td><td>${px(p.last)}</td><td>${px(p.stop)}</td><td>${p.target ? px(p.target) : "Bounce"}</td><td>${gain((p.last - p.entry) * p.qty)}</td><td>${pct((p.last / p.entry - 1) * 100)}</td></tr>`).join("")}</table>` : `<p class="empty">No open positions. All ${usd(s.cash, 0)} is in cash.</p>`],
    orders: [`Orders (${s.orders.length})`, s.orders.length ? `<table><tr><th>Stock</th><th>Type</th><th>Shares</th><th>Limit price</th><th>Stop</th><th>Target</th><th>Confidence</th></tr>${s.orders.map(o => `<tr data-go="${esc(o.symbol)}"><td><button class="link">${esc(o.symbol)}</button> <span class="soft">${esc(o.name)}</span></td><td>Buy limit, today only</td><td>${num(o.qty, 0)}</td><td>${px(o.limit)}</td><td>${px(o.stop)}</td><td>${o.target ? px(o.target) : "Bounce"}</td><td>${o.confidence}%</td></tr>`).join("")}</table>` : `<p class="empty">No orders waiting. Limit orders go in just before the opening bell.</p>`],
    trades: [`Finished trades (${D.trades.length})`, D.trades.length ? tradeTable(D.trades) : `<p class="empty">No finished trades yet.</p>`],
    activity: ["Activity", ev.length ? `<table><tr><th>Time</th><th class="t">What I did</th></tr>${ev.map(e => `<tr><td>${clock(e.t)}</td><td class="t">${esc(e.text)}</td></tr>`).join("")}</table>` : `<p class="empty">Nothing yet. This fills up once the trading day starts.</p>`],
    plan: ["Daily schedule", `<table><tr><th>Your time</th><th class="t">What happens</th></tr>${[["08:00", "Scan all 503 stocks and read the news"], ["09:20", "Place up to two limit orders"], ["09:30", "Opening bell. Look for day trades until 11:30 am New York time"], ["15:50", "Sell every day trade"], ["16:05", "Count the money, relearn from the day, then make the video"]].map(r => `<tr><td>${clock(ny(nyToday(), r[0]))}</td><td class="t">${r[1]}</td></tr>`).join("")}</table>`] };
  return `<div class="tabs" role="tablist">${Object.entries(T).map(([k, v]) => `<button role="tab" aria-selected="${k === tab}" data-tab="${k}">${v[0]}</button>`).join("")}</div><div class="scroll" role="tabpanel">${T[tab][1]}</div>`;
}
const tradeTable = list => `<table><tr><th>Stock</th><th>Strategy</th><th>Sold</th><th>Shares</th><th>Bought at</th><th>Sold at</th><th>Profit or loss</th><th>Confidence</th><th>Ended by</th></tr>${[...list].reverse().map(t => `<tr data-go="trade/${esc(t.id)}"><td><button class="link">${esc(t.symbol)}</button> <span class="soft">${esc(t.name)}</span></td><td>${esc(D.strat[t.strategy].name)}</td><td>${when(t.sold)}</td><td>${num(t.qty, 0)}</td><td>${px(t.entry)}</td><td>${px(t.exit)}</td><td>${gain(t.pnl)}</td><td>${t.confidence}%</td><td>${{ stop: "Stop", target: "Target", time: "Time" }[t.exit_reason]}</td></tr>`).join("")}</table>`;
function trade() {
  const c = chosen();
  return `${D.state.health ? `<p class="alert">${esc(D.state.health)}</p>` : ""}<div class="desk"><div class="list">${shelf().map(([g, items]) => `<h2>${g}</h2>${items.map(i => `<button class="item" data-pick="${esc(i.id)}" aria-pressed="${i.id === c.id}"><span><b>${esc(i.label || i.x.symbol)}</b><small>${esc(i.label ? i.id.slice(1) : i.name)}</small></span>${spark(i.pts, i.change === undefined ? i.pts?.at(-1) >= i.pts?.[0] : i.change >= 0)}<span class="num"><b>${num(i.price)}</b>${i.change === undefined ? `<small>${esc(i.note)}</small>` : `<small class="${tone(i.change)}">${sgn(i.change)}${num(Math.abs(i.change))}%</small>`}</span></button>`).join("")}`).join("")}</div>
    <div class="stage"><div class="quote"><h1>${esc(c.name)}</h1>${c.kind === "index" ? "" : `<span class="soft">${esc(c.x.symbol)}</span>`}<span class="px" id="px"></span></div>
      <div class="tools"><div class="seg" role="group" aria-label="Candle size"><button data-span="5m" aria-pressed="${span === "5m"}">5 minutes</button><button data-span="1d" aria-pressed="${span === "1d"}">1 day</button></div>
        <span class="key">${span === "5m" ? `<i style="background:var(--gold)"></i>Average price of the day` : `<i style="background:var(--gold)"></i>20-day average<i style="background:var(--blue)"></i>50-day average`}</span></div>
      <div class="ohlc" id="ohlc" style="padding:0 1rem .3rem"></div><div class="chart" id="chart" role="img" aria-label="Candlestick chart of ${esc(c.name)}"></div><div class="why">${reason(c)}</div></div>
    <aside class="ticket">${ticket(c)}</aside></div><div class="dock" id="dock">${dock()}</div>`;
}
async function drawTrade() {
  const c = chosen(), mine = ++draw, x = c.x, sym = file(c.kind === "index" ? c.id : x.symbol);
  let rows = span === "1d" ? await rowsFor(c.kind === "trade" ? `trades/${x.id}.day` : sym + ".day") : await rowsFor(c.kind === "trade" ? "trades/" + x.id : sym);
  if (mine !== draw || !$("chart")) return;
  if (!rows?.length) { $("chart").innerHTML = `<p class="empty">${span === "1d" ? "Daily candles are kept while a stock is on the list. Try 5 minutes." : "No 5-minute candles saved for this stock yet. Try 1 day."}</p>`; $("px").textContent = px(c.price); return; }
  if (c.kind === "trade" && span === "5m") { const from = ny(x.day, "09:30"), cut = rows.filter(r => r[0] >= from); if (cut.length > 5) rows = cut; }
  if (c.kind === "position" && span === "5m" && innerWidth < 761) rows = rows.slice(-156);
  const last = rows.at(-1)[4];
  const marks = x.bought ? [{ t: x.bought, buy: true, text: "Buy" }, ...(x.sold ? [{ t: x.sold, text: "Sell" }] : [])] : [];
  candles($("chart"), $("ohlc"), rows, { intraday: span === "5m", levels: levels(c), marks, volume: c.kind !== "index" });
  if (c.kind === "index") $("px").innerHTML = `${num(x.price)} ${pct(x.change)}`;
  else { const d = await rowsFor(sym + ".day"), prev = d?.filter(r => new Date(r[0] * 1000).toLocaleDateString("en-CA", { timeZone: "America/New_York" }) < new Date(rows.at(-1)[0] * 1000).toLocaleDateString("en-CA", { timeZone: "America/New_York" })).at(-1)?.[4]; if (mine === draw && $("px")) $("px").innerHTML = `${px(c.kind === "trade" ? x.exit : last)} ${prev && c.kind !== "trade" && span === "5m" ? pct((last / prev - 1) * 100) : ""}`; }
}

/* ---------- other pages ---------- */
function portfolio() {
  const t = D.trades, w = t.filter(x => x.pnl > 0), l = t.filter(x => x.pnl <= 0), sum = a => a.reduce((s, x) => s + x.pnl, 0);
  let peak = D.state.start_cash, fall = 0; for (const e of [...D.equity.map(e => e.equity), D.state.equity]) { peak = Math.max(peak, e); fall = Math.max(fall, (peak - e) / peak * 100); }
  return `<div class="page"><h1>Portfolio</h1><p>${usd(D.state.start_cash, 0)} of pretend money, measured against simply owning the S&P 500.</p>
    <div class="panel"><div class="legend"><span><i style="background:var(--blue)"></i>My account</span>${D.equity.length > 1 ? `<span><i style="background:var(--gold)"></i>Same money in the S&P 500</span>` : ""}</div><div class="chart equity" id="equity" role="img" aria-label="Account value over time"></div></div>
    <div class="stats" style="margin-top:1rem"><div><span>Trades won</span><b>${t.length ? Math.round(w.length / t.length * 100) + "%" : "No trades yet"}</b></div><div><span>Average win</span><b>${w.length ? gain(sum(w) / w.length) : "None yet"}</b></div><div><span>Average loss</span><b>${l.length ? gain(sum(l) / l.length) : "None yet"}</b></div>
      <div><span>Won for each $1 lost</span><b>${l.length && sum(l) ? usd(sum(w) / sum(l)) : "Too early"}</b></div><div><span>Biggest fall from a high</span><b>${num(fall)}%</b></div></div>
    ${D.equity.length > 1 ? `<h2>Day by day</h2><div class="panel scroll"><table><tr><th>Day</th><th>Account</th><th>Change</th><th>S&P 500 that day</th></tr>${D.equity.map((e, i) => i ? `<tr><td>${day(e.date)}</td><td>${usd(e.equity)}</td><td>${gain(e.equity - D.equity[i - 1].equity)}</td><td>${e.sp && D.equity[i - 1].sp ? pct((e.sp / D.equity[i - 1].sp - 1) * 100) : ""}</td></tr>` : "").reverse().join("")}</table></div>` : ""}
    <h2>Every finished trade</h2><div class="panel scroll">${t.length ? tradeTable(t) : `<p class="empty">The first one appears here with its full story. Click any row to see it on the chart.</p>`}</div></div>`;
}
function drawPortfolio() {
  const e = D.equity, s = D.state, sec = d => new Date(d + "T21:00Z").getTime() / 1000;
  if (e.length > 1) {
    const d0 = sec(e[1].date) - 86400, t = (x, i) => i ? sec(x.date) : d0;
    equityChart($("equity"), e.map((x, i) => ({ time: t(x, i), value: x.equity })), e[0].sp ? e.filter(x => x.sp).map(x => ({ time: t(x, e.indexOf(x)), value: x.sp / e[0].sp * s.start_cash })) : null, false);
  } else if (s.curve.length > 1) equityChart($("equity"), s.curve.map(([time, value]) => ({ time, value })), null, true);
  else $("equity").innerHTML = `<p class="empty">The line starts at the first opening bell, ${day(s.first_day)}.</p>`;
}
/* little candle drawings that show what each setup looks like */
const SHAPE = { orb: { c: [[50, 54], [54, 51], [51, 53], [53, 52], [52, 57], [57, 60], [60, 59], [59, 64]], line: 55, name: "15-minute high", buy: 4 }, gap: { c: [[40, 41], [41, 40], [54, 56], [56, 55], [55, 58], [58, 57], [57, 62], [62, 66]], line: 41.5, name: "Yesterday's close", buy: 5 },
  dip: { c: [[52, 57], [57, 61], [61, 65], [65, 61], [61, 56], [56, 53], [53, 58], [58, 62]], line: 50, name: "200-day average", buy: 5 }, breakout: { c: [[50, 55], [55, 52], [52, 56], [56, 53], [53, 55], [55, 61], [61, 60], [60, 65]], line: 57.5, name: "Highest in 20 days", buy: 5 }, leader: { c: [[42, 48], [48, 55], [55, 62], [62, 60], [60, 57], [57, 56], [56, 61], [61, 67]], line: 55, name: "20-day average", buy: 5 } };
function shape(k) {
  const d = SHAPE[k], all = d.c.flat(), lo = Math.min(...all, d.line) - 4, hi = Math.max(...all) + 4, Y = v => 10 + (hi - v) / (hi - lo) * 130, X = i => 22 + i * 34;
  return `<svg viewBox="0 0 300 160" role="img" aria-label="Drawing of the ${esc(D.strat[k].name)} setup"><line x1="4" x2="296" y1="${Y(d.line)}" y2="${Y(d.line)}" stroke="var(--gold)" stroke-dasharray="4 4"/>
    ${d.c.map(([o, c], i) => `<g fill="var(--${c >= o ? "up" : "down"})"><rect x="${X(i) - 1}" y="${Y(Math.max(o, c) + 2)}" width="2" height="${Y(Math.min(o, c) - 2) - Y(Math.max(o, c) + 2)}"/><rect x="${X(i) - 9}" y="${Y(Math.max(o, c))}" width="18" height="${Math.max(3, Math.abs(Y(o) - Y(c)))}"/></g>`).join("")}
    <path d="M${X(d.buy)} ${Y(Math.min(...d.c[d.buy]) - 3)}l-6 10h12z" fill="var(--blue)"/><text x="${X(d.buy)}" y="${Y(Math.min(...d.c[d.buy]) - 3) + 24}" text-anchor="middle" style="fill:var(--ink)">Buy</text></svg><figcaption><i></i>${d.name}. A drawing, not real prices.</figcaption>`;
}
function strategies() {
  const S = { full: ["buy", "Full size"], half: ["wait", "Half size"], paused: ["sell", "Paused"] };
  return `<div class="page"><h1>Strategies</h1><p>Five fixed setups. Each evening my own results decide how much money each one gets.</p>
    ${Object.entries(D.strat).map(([k, s]) => `<article class="panel strat"><div class="pad"><h2>${esc(s.name)}</h2><span class="tag ${S[s.status][0]}">${S[s.status][1]}</span><p>${esc(s.idea)}</p>
      <dl><dt>When I buy</dt><dd>${esc(s.buy)}</dd><dt>Stop</dt><dd>${esc(s.stop)}</dd><dt>When I sell</dt><dd>${esc(s.exit)}</dd><dt>Tip</dt><dd>${esc(s.tip)}</dd></dl></div>
      <figure class="pad">${shape(k)}</figure><aside class="pad"><ul class="kv"><li><span>Expected to win</span><b>${Math.round(s.win_chance * 100)}%</b></li><li><span>Average per $100 at risk</span><b>${Math.abs(s.avg_r) < .005 ? "About $0" : gain(s.avg_r * 100, 0)}</b></li><li><span>Real trades</span><b>${s.live.trades ? `${s.live.wins} of ${s.live.trades} won, ${gain(s.live.pnl, 0)}` : "None yet"}</b></li>
      <li><span>Practice setups</span><b>${s.practice.trades ? `${s.practice.wins} of ${s.practice.trades} won` : "None yet"}</b></li><li><span>Belief from my own days</span><b>${Math.round(s.own * 100)}%</b></li></ul><div class="meter" title="How much of this belief comes from my own days"><i style="width:${s.own * 100}%"></i></div></aside></article>`).join("")}
    <p class="soft">On day one these numbers come from past prices: 60 days for day trades and about two years for the others, with trading costs. That test uses today's S&P 500 list, which makes the past look a little better than it was.</p></div>`;
}
function learning() {
  const L = D.learning, cal = L.calibration, seen = L.patterns.filter(p => p.dim !== "sector" || p.seen >= 3);
  return `<div class="page"><h1>What I have learned</h1><p>Every evening I mark each setup I saw as right or wrong, even the ones I did not buy. Then I rebuild my beliefs from my own days.</p>
    <div class="stats"><div><span>Setups finished</span><b>${L.days.reduce((s, d) => s + d.finished, 0)}</b></div><div><span>Still following</span><b>${L.days.at(-1)?.following ?? 0}</b></div><div><span>Days studied</span><b>${L.days.length}</b></div><div><span>Correction to my confidence</span><b>${cal?.points ? sgn(cal.points) + Math.abs(cal.points) + " points" : "None yet"}</b></div></div>
    <h2>Daily lessons</h2><div class="panel">${L.days.length ? `<ol class="log">${[...L.days].reverse().map(d => `<li><b>${day(d.date)}</b><ul>${d.lessons.map(x => `<li>${esc(x)}</li>`).join("")}</ul></li>`).join("")}</ol>` : `<p class="empty">The first lessons come after the closing bell on ${day(D.state.first_day)}.</p>`}</div>
    <div class="grid2"><section><h2>When do my setups work?</h2><div class="panel pad">${seen.length ? `<div class="bars">${seen.slice(0, 12).map(p => { const x = Math.max(-1, Math.min(1, p.avg_r)); return `<span>${esc(p.name)}</span><span class="b"><i style="background:var(--${x >= 0 ? "up" : "down"});${x >= 0 ? "left:50%" : `right:50%`};width:${Math.abs(x) * 50}%"></i></span><span class="num">${sgn(p.avg_r)}${usd(p.avg_r * 100, 0)} <span class="soft">(${p.seen})</span></span>`; }).join("")}</div><p class="soft">Average result for each $100 at risk, with the number of setups. A pattern changes my confidence only after three different days.</p>` : `<p class="soft">Patterns such as time of day, market direction and sector show up here after a few days.</p>`}</div></section>
    <section><h2>Is my confidence honest?</h2><div class="panel scroll"><table><tr><th>When I said</th><th>Setups</th><th>I predicted</th><th>Really won</th></tr>${(cal?.bands || []).map(b => `<tr><td>${b.name}</td><td>${b.seen}</td><td>${b.seen ? Math.round(b.said * 100) + "%" : ""}</td><td>${b.seen ? Math.round(b.won * 100) + "%" : "None yet"}</td></tr>`).join("") || `<tr><td colspan="4">Nothing to compare yet.</td></tr>`}</table></div></section></div>
    <h2>The rules of my learning</h2><ul><li>A real trade counts fully. A practice setup counts half.</li><li>One day never counts for more than three trades, because stocks often rise and fall together.</li><li>Eight poor results over at least three days pause a strategy. It keeps practising without money and can earn its way back.</li><li>What I learn can move a confidence score by 10 points at most.</li></ul></div>`;
}
function newsPage() {
  const mine = D.calls?.news || [], auto = D.state.news.filter(n => !mine.some(m => m.link === n.link)), row = (n, own) => `<div class="story"><span class="soft">${esc(n.source)}${n.t ? `<br>${when(n.t)}` : ""}</span><div><h3><a href="${safe(n.link)}" target="_blank" rel="noopener">${esc(n.title)}</a></h3>${n.reason ? `<p>${esc(n.reason)}</p>` : ""}${n.reason && !own ? `<p class="soft">A general rule, not a reading of this story.</p>` : ""}${n.stocks?.length ? `<p class="soft">Could move ${n.stocks.map(esc).join(", ")}</p>` : ""}</div></div>`;
  return `<div class="page"><h1>News, and why it matters</h1><p>${D.calls?.view ? esc(D.calls.view) : "Fresh headlines every trading day, with a plain reason next to each one."}</p>
    ${mine.length ? `<h2>My reading this morning</h2><div class="panel">${mine.map(n => row(n, 1)).join("")}</div>` : ""}<h2>Headlines that can move prices</h2><div class="panel">${auto.filter(n => n.reason).map(n => row(n)).join("") || `<p class="empty">No market headlines right now.</p>`}</div>
    ${auto.some(n => !n.reason) ? `<h2>Other headlines</h2><div class="panel">${auto.filter(n => !n.reason).map(n => row(n)).join("")}</div>` : ""}</div>`;
}
function videos() {
  const v = Object.entries(D.videos).sort().reverse();
  return `<div class="page"><h1>Daily videos</h1><p>About five minutes after every closing bell: the market, the news, each trade with its reason, and one strategy explained simply.</p>${v.map(([d, x]) => `<article class="panel pad video"><button class="frame" data-yt="${esc(x.id)}">Play video</button><div><h2 style="margin:0">${esc(x.title)}</h2><p class="soft">${day(d)}</p><p>${esc(x.summary || "")}</p><p><a href="https://youtu.be/${esc(x.id)}">Watch on YouTube</a></p></div></article>`).join("") || `<div class="panel"><p class="empty">The first video comes after the market closes on ${day(D.state.first_day)}.</p></div>`}</div>`;
}
const TERMS = { "Candle": "One bar on the chart. It shows where the price opened, closed, and how far it moved in that time. Green closed higher, red closed lower.", "Wick": "The thin line on a candle. It shows the highest and lowest price reached.", "Volume": "The bars under the chart. They show how many shares changed hands. A move on high volume means many people agreed with it.", "Paper trading": "Practising with pretend money on real prices.", "S&P 500": "A list of about 500 of the biggest companies in the United States.", "Day trade": "Buying and selling on the same day. Nothing is held overnight.", "Swing trade": "Holding for a few days to catch one move.", "Limit order": "Buy only at my price or better. If the price never gets there, nothing happens.", "Stop": "A price chosen before buying. If the stock falls to it, I sell. It keeps a mistake small.", "Target": "The price where I take the profit instead of hoping for more.", "Moving average": "The average price of the last 20, 50 or 200 days. It hides daily noise and shows the direction.", "RSI": "A score from 0 to 100 for how fast a price rose or fell. Very low means it fell hard and quickly.", "Gap": "When a stock opens far from yesterday's closing price, usually after news.", "VIX": "Often called the fear index. Under 20 is calm. Over 30 means people are worried.", "Slippage": "The small difference between the price you see and the price you get. I charge myself 0.05%." };
const guide = () => `<div class="page"><h1>Guide for beginners</h1><p>You do not need to know finance. Read this once, then click any stock on the Trade page.</p>
  <h2>How one trade works</h2><ol><li>I find a stock that fits one of five fixed setups.</li><li>I choose the price where I would admit I am wrong. That is the stop.</li><li>The distance to the stop decides how many shares I buy, so a normal loss costs about 1% of the account or less.</li><li>I sell at the stop, at the target, or when time runs out. I never move the stop lower.</li></ol>
  <h2>Words you will meet</h2><dl class="terms">${Object.entries(TERMS).map(([k, v]) => `<div><dt>${k}</dt><dd>${v}</dd></div>`).join("")}</dl>
  <h2>How I keep this honest</h2><ul><li>Orders only fill at prices that came after the order.</li><li>If one minute touches both the stop and the target, I count the loss.</li><li>If a stock opens below my stop, I take the worse opening price.</li><li>I check about every 10 minutes and can be late. Stops and targets are then worked out from the one-minute prices in between.</li><li>Every check is saved on GitHub with its time.</li></ul>
  <h2>Before you use real money</h2><p>Most people who day trade lose money. Two months are far too short to prove that a strategy works, even if this account ends higher. Treat it as a class, not as tips.</p></div>`;

/* ---------- wiring ---------- */
const PAGES = { trade: [trade, drawTrade], portfolio: [portfolio, drawPortfolio], strategies: [strategies], learning: [learning], news: [newsPage], videos: [videos], guide: [guide] };
function show(focus) {
  if (!D) return;
  let [page, ...rest] = location.hash.slice(1).split("/");
  if (!PAGES[page]) page = "trade";
  if (page === "trade" && rest.length) pick = decodeURIComponent(rest.join("/"));
  const y = document.querySelector(".list")?.scrollTop;
  clearCharts(); frame();
  main.innerHTML = PAGES[page][0]();
  document.querySelectorAll("nav a").forEach(a => a.getAttribute("href") === "#" + page ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
  if (y && document.querySelector(".list")) document.querySelector(".list").scrollTop = y;
  PAGES[page][1]?.();
  if (focus) { scrollTo(0, 0); main.focus({ preventScroll: true }); }
}
main.addEventListener("click", e => {
  const t = s => e.target.closest(s);
  let b;
  if ((b = t("[data-pick]"))) { pick = b.dataset.pick; if (pick.startsWith("sold-")) pick = "trade/" + pick.slice(5); history.replaceState(null, "", "#trade/" + encodeURIComponent(pick)); show(); document.querySelector(`[data-pick="${CSS.escape(b.dataset.pick)}"]`)?.focus({ preventScroll: true }); if (innerWidth < 761) scrollTo({ top: main.offsetTop - 90 }); }
  else if ((b = t("[data-span]"))) { span = b.dataset.span; show(); document.querySelector(`[data-span="${span}"]`).focus({ preventScroll: true }); }
  else if ((b = t("[data-tab]"))) { tab = b.dataset.tab; $("dock").innerHTML = dock(); document.querySelector(`[data-tab="${tab}"]`).focus({ preventScroll: true }); }
  else if ((b = t("[data-go]"))) { location.hash = "trade/" + encodeURIComponent(b.dataset.go); }
  else if ((b = t("[data-yt]"))) b.outerHTML = `<div class="frame"><iframe src="https://www.youtube-nocookie.com/embed/${encodeURIComponent(b.dataset.yt)}?autoplay=1" title="Daily video" allow="autoplay; fullscreen"></iframe></div>`;
});
$("theme").addEventListener("click", () => { const n = document.documentElement.dataset.theme === "dark" ? "light" : "dark"; document.documentElement.dataset.theme = n; localStorage.setItem("theme", n); show(); });
async function refresh(first) {
  try {
    const [state, trades, events, equity, strat, vids, learn] = await Promise.all([read("state.json"), read("trades.json", []), read("events.json", []), read("equity.json", []), read("strategies.json"), read("videos.json", {}), read("learning.json", { days: [], patterns: [], calibration: null })]);
    const calls = await read(`calls/${state.day || state.first_day}.json`, null).catch(() => null), changed = D?.state.updated !== state.updated;
    D = { state, trades, events, equity, strat, videos: vids, learning: learn, calls };
    if (first) { const [p] = location.hash.slice(1).split("/"); if (p === "trade" || !p) span = state.day ? "5m" : "1d"; }
    if (changed && !main.querySelector("iframe")) { store.clear(); show(); } else frame();
  } catch (e) {
    if (!D) main.innerHTML = `<div class="page"><h1>The desk did not load</h1><p>${esc(e.message)}. Check your connection and reload. The raw record is always on <a href="https://github.com/${REPO}/tree/main/data">GitHub</a>.</p></div>`;
  }
}
addEventListener("hashchange", () => show(true));
refresh(true);
setInterval(() => document.hidden || refresh(), 60000);
