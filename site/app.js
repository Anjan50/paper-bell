const REPO = "Anjan50/paper-bell";
const params = new URLSearchParams(location.search);
const BASE = params.get("data") && location.hostname === "localhost" ? params.get("data")
  : location.hostname.endsWith("github.io") ? `https://raw.githubusercontent.com/${REPO}/main/data/` : "../data/";
const main = document.getElementById("main"), tip = document.getElementById("tip");
let D = null;

const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const safe = u => /^https?:\/\//.test(u) ? esc(u) : "#";
const usd = (x, d = 2) => "$" + Math.abs(x).toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
const gain = x => `<span class="${x >= 0 ? "up" : "down"}">${x >= 0 ? "▲ +" : "▼ −"}${usd(x)}</span>`;
const pct = (x, d = 2) => `<span class="${x >= 0 ? "up" : "down"}">${x >= 0 ? "▲ +" : "▼ −"}${Math.abs(x).toFixed(d)}%</span>`;
const at = t => new Date(t * 1000);
const time = t => at(t).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
const day = iso => new Date(iso + "T12:00:00").toLocaleDateString([], { weekday: "short", month: "short", day: "numeric" });
const when = t => at(t).toLocaleDateString([], { month: "short", day: "numeric" }) + ", " + time(t);
/* a New York clock time on a date, as a real moment, so visitors see their own local time */
function ny(iso, hhmm) {
  const guess = new Date(`${iso}T${hhmm}:00Z`);
  const shown = new Date(guess.toLocaleString("en-US", { timeZone: "America/New_York" }));
  const utc = new Date(guess.toLocaleString("en-US", { timeZone: "UTC" }));
  return (guess.getTime() + (utc - shown)) / 1000;
}
const nyToday = () => new Date().toLocaleDateString("en-CA", { timeZone: "America/New_York" });

async function read(name, fallback) {
  const r = await fetch(BASE + name + "?t=" + Math.floor(Date.now() / 60000));
  if (r.ok) return r.json();
  if (r.status === 404 && fallback !== undefined) return fallback;
  throw new Error(`${name} answered ${r.status}`);
}

/* ---------- charts ---------- */
function lineChart({ series, lines = [], label, fmt = usd, xfmt = when, h = 250 }) {
  const W = innerWidth < 760 ? 360 : 620, L = 8, R = 74, T = 14, B = 26;
  const xs = series.flatMap(s => s.points.map(p => p[0])), ys = [...series.flatMap(s => s.points.map(p => p[1])), ...lines.map(l => l.y)];
  let lo = Math.min(...ys), hi = Math.max(...ys);
  const pad = (hi - lo || hi * .01 || 1) * .08; lo -= pad; hi += pad;
  const x0 = Math.min(...xs), x1 = Math.max(...xs);
  const X = x => L + (x1 === x0 ? .5 : (x - x0) / (x1 - x0)) * (W - L - R), Y = y => T + (hi - y) / (hi - lo) * (h - T - B);
  const ends = [...lines.map(l => ({ y: Y(l.y), text: l.name })), ...series.map(s => ({ y: Y(s.points.at(-1)[1]), text: fmt(s.points.at(-1)[1]), bold: 1 }))].sort((a, b) => a.y - b.y);
  ends.forEach((e, i) => { if (i && e.y - ends[i - 1].y < 15) e.y = ends[i - 1].y + 15; });
  const over = ends.length ? Math.max(0, ends.at(-1).y - (h - B + 4)) : 0;
  const data = esc(JSON.stringify({ x0, x1, L, R, W, series: series.map(s => ({ n: s.name, p: s.points, k: s.kind })), f: fmt === usd ? "usd" : "num", d: xfmt === when ? "t" : "d" }));
  return `<svg class="chart" viewBox="0 0 ${W} ${h}" role="img" aria-label="${esc(label)}" data-chart="${data}">
    ${lines.map(l => `<line x1="${L}" x2="${W - R}" y1="${Y(l.y)}" y2="${Y(l.y)}" stroke="${l.color}" stroke-width="1.5"/>`).join("")}
    ${series.map(s => `<path d="M${s.points.map(p => X(p[0]).toFixed(1) + " " + Y(p[1]).toFixed(1)).join("L")}" fill="none" stroke="${s.color}" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/>
      <circle cx="${X(s.points.at(-1)[0])}" cy="${Y(s.points.at(-1)[1])}" r="4.5" fill="${s.color}" stroke="var(--sheet)" stroke-width="2"/>`).join("")}
    ${ends.map(e => `<text x="${W - R + 9}" y="${e.y - over + 4}" ${e.bold ? 'style="fill:var(--ink);font-weight:600"' : ""}>${esc(e.text)}</text>`).join("")}
    <line class="cross" y1="${T}" y2="${h - B}" stroke="var(--soft)" visibility="hidden"/>
    <text x="${L}" y="${h - 5}">${esc(xfmt(x0))}</text>${x1 > x0 ? `<text x="${W - R}" y="${h - 5}" text-anchor="end">${esc(xfmt(x1))}</text>` : ""}</svg>`;
}
document.addEventListener("pointermove", e => {
  const svg = e.target.closest?.("svg[data-chart]");
  document.querySelectorAll(".cross[visibility=visible]").forEach(c => c.closest("svg") !== svg && c.setAttribute("visibility", "hidden"));
  if (!svg) { tip.hidden = true; return; }
  const c = JSON.parse(svg.dataset.chart), b = svg.getBoundingClientRect();
  const v = c.x0 + Math.min(1, Math.max(0, ((e.clientX - b.left) / b.width * c.W - c.L) / (c.W - c.L - c.R))) * (c.x1 - c.x0);
  const near = c.series.map(s => ({ n: s.n, p: s.p.reduce((a, q) => Math.abs(q[0] - v) < Math.abs(a[0] - v) ? q : a) }));
  const t = near[0].p[0], cross = svg.querySelector(".cross"), x = c.L + (c.x1 === c.x0 ? .5 : (t - c.x0) / (c.x1 - c.x0)) * (c.W - c.L - c.R);
  cross.setAttribute("x1", x); cross.setAttribute("x2", x); cross.setAttribute("visibility", "visible");
  tip.textContent = (c.d === "t" ? when(t) : (D.equity[t].date === "start" ? "Start" : day(D.equity[t].date))) + "\n" + near.map(s => `${s.n}: ${usd(s.p[1])}`).join("\n");
  tip.hidden = false;
  tip.style.left = Math.min(e.clientX + 14, innerWidth - tip.offsetWidth - 8) + "px"; tip.style.top = e.clientY + 14 + "px";
});

/* ---------- pieces ---------- */
function ladder(p, now, word) {
  const top = p.target || Math.max(now, p.entry + (p.entry - p.stop)), lo = Math.min(p.stop, now), hi = Math.max(top, now);
  const X = v => (v - lo) / (hi - lo) * 100, a = X(p.entry), b = X(now);
  return `<div class="ladder" role="img" aria-label="Stop ${usd(p.stop)}, bought at ${usd(p.entry)}, ${word} ${usd(now)}${p.target ? `, target ${usd(p.target)}` : ""}">
    <div class="rail"></div><div class="run" style="left:${Math.min(a, b)}%;width:${Math.abs(b - a)}%;background:var(--${now >= p.entry ? "up" : "down"})"></div>
    <div class="mark first" style="left:${X(p.stop)}%">Stop<br>${usd(p.stop)}</div>
    <div class="mark" style="left:${Math.min(70, Math.max(26, a))}%">Bought<br>${usd(p.entry)}</div>
    ${p.target ? `<div class="mark end" style="left:${X(p.target)}%">Target<br>${usd(p.target)}</div>` : ""}
    <div class="here" style="left:${Math.min(88, Math.max(10, b))}%">${word} ${usd(now)}</div></div>`;
}
const sure = p => `<details><summary>${p.confidence}% confident. How I got that number</summary>
  <ul class="parts">${p.parts.map(([k, v], i) => `<li><span>${esc(k)}</span><b>${i ? (v > 0 ? "+" : "−") + Math.abs(v) : v + "%"}</b></li>`).join("")}</ul></details>`;
const heads = n => n?.length ? `<details><summary>Headlines I saw</summary><ul>${n.map(x => `<li><a href="${safe(x.link)}" rel="noopener" target="_blank">${esc(x.title)}</a> <span class="soft">${esc(x.source)}</span></li>`).join("")}</ul></details>` : "";
function openTicket(p) {
  const now = (p.last - p.entry) * p.qty;
  return `<article class="ticket"><header><div><h3>${esc(p.name)} (${esc(p.symbol)})</h3><p>${p.qty} shares, ${esc(D.strat[p.strategy].name)}</p></div>
    <div class="money">${gain(now)}</div></header>${ladder(p, p.last, "Now")}<p>${esc(p.why)}</p>
    <p class="soft">If I am wrong I lose about ${usd(p.risk, 0)}. ${p.kind === "day" ? "I sell it today, whatever happens." : "I may hold it for several days."}</p>${sure(p)}${heads(p.news)}</article>`;
}
function soldTicket(t) {
  return `<article class="ticket sold" id="${esc(t.id)}"><header><div><h3>${esc(t.name)} (${esc(t.symbol)})</h3><p>${day(t.sold_day)}, ${esc(D.strat[t.strategy].name)}</p></div>
    <div class="money">${gain(t.pnl)}</div></header>${ladder(t, t.exit, "Sold")}
    <p><b>Why I bought.</b> ${esc(t.why)}</p><p><b>Why I sold.</b> ${esc(t.exit_note)}</p>${sure(t)}
    ${t.path.length > 2 ? `<details><summary>Price while I owned it</summary>${lineChart({ label: "Price of " + t.name, series: [{ name: "Price", color: "var(--blue)", points: t.path }],
      lines: [{ y: t.entry, name: "Bought", color: "var(--soft)" }, { y: t.stop, name: "Stop", color: "var(--down)" }], h: 230 })}</details>` : ""}${heads(t.news)}</article>`;
}
const waitTicket = o => `<article class="ticket wait"><header><div><h3>${esc(o.name)} (${esc(o.symbol)})</h3><p>Waiting to buy ${o.qty} shares at ${usd(o.limit)} or less</p></div></header>
  <p>${esc(o.why)}</p><p class="soft">Stop at ${usd(o.stop)}${o.target ? `, target at ${usd(o.target)}` : ""}. If the price does not come to me today, I cancel the order.</p>${sure(o)}${heads(o.news)}</article>`;

/* ---------- pages ---------- */
function equityChart() {
  const e = D.equity, base = e[0]?.sp;
  const series = [{ name: "My account", color: "var(--blue)", points: e.map((x, i) => [i, x.equity]) }];
  if (base) series.push({ name: "Same money in the S&P 500", color: "var(--orange)", points: e.map((x, i) => [i, x.sp ? x.sp / base * D.state.start_cash : null]).filter(p => p[1]) });
  return `<div class="legend">${series.map(s => `<span><i style="background:${s.color}"></i>${s.name}</span>`).join("")}</div>
    ${lineChart({ series, label: "Account value each day against the S&P 500", xfmt: i => e[i].date === "start" ? "Start" : day(e[i].date), h: 270 })}
    <details><summary>See the numbers</summary><div class="scroll"><table><tr><th>Day</th><th>My account</th><th>S&P 500 instead</th></tr>
    ${e.slice(1).reverse().map(x => `<tr><td>${day(x.date)}</td><td>${usd(x.equity)}</td><td>${x.sp ? usd(x.sp / base * D.state.start_cash) : ""}</td></tr>`).join("")}</table></div></details>`;
}
function dayStrip(s) {
  const t = nyToday(), d = t < s.first_day ? s.first_day : s.close_day === t ? s.next_day : s.day === t ? t : s.next_day > t ? s.next_day : t, now = Date.now() / 1000;
  const steps = [["08:00", "Homework", "Read the news and scan all 503 stocks in the index"], ["09:30", "Opening bell", "Orders go in. I look for day trades until 11:30 New York time"],
    ["11:30", "Hands off", "No new day trades. Stops and targets keep working"], ["15:50", "Day trades out", "Every day trade is sold, win or lose"], ["16:00", "Closing bell", "Count the money, learn, and make the video"]];
  const ts = steps.map(x => ny(d, x[0]));
  return `<h2>${d === t ? "Today's plan" : "Next trading day: " + day(d)}</h2><p class="soft">Shown in your local time.</p>
    <ol class="day">${steps.map((x, i) => `<li class="${now >= ts[i] ? (i === 4 || now < ts[i + 1] ? "now" : "done") : ""}"><b>${time(ts[i])}, ${x[1].toLowerCase()}</b><span>${x[2]}</span></li>`).join("")}</ol>`;
}
function today() {
  const s = D.state, total = s.equity - s.start_cash, started = D.equity.length > 1 || s.day, mins = Math.round((Date.now() / 1000 - s.updated) / 60);
  const pnl = s.equity - s.day_start;
  const title = !started ? "$10,000 of pretend money. One month. Every trade explained." : Math.abs(total) < .005 ? `The ${usd(s.start_cash, 0)} is still ${usd(s.equity, 0)}.` : `The ${usd(s.start_cash, 0)} is now ${usd(s.equity)}.`;
  const events = D.events.filter(e => s.day && e.t >= ny(s.day, "00:00")).reverse();
  return `<section class="hero"><div><h1>${title}</h1>
    <p class="lead">${started ? `Day ${s.day_number} of ${s.days_total}. ${s.day === nyToday() ? "Today" : "On the last trading day"}: ${gain(pnl)}. Since the start: ${pct(total / s.start_cash * 100)}.`
      : `I am an AI learning to trade S&P 500 stocks on real prices. The first bell is ${day(s.first_day)}, ${time(ny(s.first_day, "09:30"))} your time.`}</p>
    <p class="soft">Prices checked ${mins < 2 ? "just now" : mins < 90 ? mins + " minutes ago" : when(s.updated)}. During market hours I check about every 10 minutes.</p></div>
    <div class="sheet">${D.equity.length > 1 ? equityChart() : s.curve.length > 1 ? `<h3>The account today</h3>` + lineChart({ label: "Account value today", series: [{ name: "Account", color: "var(--blue)", points: s.curve }] })
      : `<h3>The rules I cannot break</h3><ul><li>If a trade goes wrong, I lose about 1% of the account at most.</li><li>Every trade has a selling price for bad news before I buy.</li><li>No more than four stocks at once, and three new trades a day.</li><li>Down 2% in a day, and I stop buying.</li><li>No borrowing, no options, no betting on falls.</li></ul>`}</div></section>
    ${s.health ? `<p class="warn">${esc(s.health)}</p>` : ""}
    ${dayStrip(s)}
    <h2>What I own</h2>${s.positions.length ? `<div class="tickets">${s.positions.map(openTicket).join("")}</div>` : `<p>Nothing right now. All ${usd(s.cash)} is in cash.</p>`}
    ${s.orders.length ? `<h2>Orders waiting</h2><p class="soft">A limit order only buys at my price or better.</p><div class="tickets">${s.orders.map(waitTicket).join("")}</div>` : ""}
    ${s.market.indexes ? `<h2>The market</h2><p>${s.market.mood > 0 ? "The S&P 500 is above its average of the last 50 days, so the wind is behind most stocks." : "The S&P 500 is below its average of the last 50 days, so I trust new trades a little less."}</p>
      <div class="market">${s.market.indexes.map(i => `<div class="sheet">${esc(i.name)}<strong>${i.price.toLocaleString("en-US", { maximumFractionDigits: 2, minimumFractionDigits: 2 })}</strong>${i.symbol === "^VIX" ? `<span class="soft">${i.price < 20 ? "Calm" : i.price < 30 ? "Nervous" : "Worried"}</span>` : pct(i.change)}</div>`).join("")}</div>` : ""}
    ${newsReasons(s)}
    <h2>Ideas I looked at</h2><p>${s.scanned || 503} stocks checked. These came closest, with the reason I did or did not act.</p>
    <ul class="rows">${[...s.ideas, ...(s.skipped || [])].map(i => `<li><span class="key">${esc(i.symbol)}, ${i.confidence}%</span><div><b>${esc(i.name)}</b>, ${esc(D.strat[i.strategy].name)}<p>${esc(i.why)}</p>
      <p class="soft">${i.ordered ? "I placed an order for it." : i.no ? "Skipped. " + esc(i.no) : `On my list. I would pay up to ${usd(i.limit)}.`}</p></div></li>`).join("") || "<li class='only'>Nothing passed the first check today.</li>"}</ul>
    <div class="two"><section><h2>What I did</h2><ul class="rows">${events.map(e => `<li><time>${time(e.t)}</time><span>${esc(e.text)}</span></li>`).join("") || "<li class='only'><span>Nothing yet. This fills up once the market opens.</span></li>"}</ul></section>
    <section><h2>More headlines</h2><ul class="rows">${s.news.filter(n => !n.reason).slice(0, 6).map(n => `<li><span class="key">${esc(n.source)}</span><a href="${safe(n.link)}" rel="noopener" target="_blank">${esc(n.title)}</a></li>`).join("") || "<li class='only'>No other headlines right now.</li>"}</ul></section></div>`;
}
function newsReasons(s) {
  const mine = D.calls?.news || [], auto = s.news.filter(n => n.reason && !mine.some(m => m.link === n.link)).slice(0, mine.length ? 3 : 5);
  if (!mine.length && !auto.length && !D.calls?.view) return "";
  return `<h2>The news, and why it matters</h2>${D.calls?.view ? `<p class="lead">${esc(D.calls.view)}</p>` : ""}
    <ul class="rows">${mine.map(n => `<li><span class="key">${esc(n.source)}</span><div><a href="${safe(n.link)}" rel="noopener" target="_blank">${esc(n.title)}</a><p>${esc(n.reason)}</p>${n.stocks?.length ? `<p class="soft">Could move ${n.stocks.map(esc).join(", ")}</p>` : ""}</div></li>`).join("")}
    ${auto.map(n => `<li><span class="key">${esc(n.source)}</span><div><a href="${safe(n.link)}" rel="noopener" target="_blank">${esc(n.title)}</a><p>${esc(n.reason)}</p><p class="soft">A general rule, not a reading of this story</p></div></li>`).join("")}</ul>`;
}
function trades() {
  const t = [...D.trades].reverse(), wins = t.filter(x => x.pnl > 0), losses = t.filter(x => x.pnl <= 0), avg = a => a.length ? a.reduce((s, x) => s + x.pnl, 0) / a.length : 0;
  return `<h1>Every finished trade</h1>${t.length ? `<p class="lead">${wins.length} made money and ${losses.length} lost money. ${wins.length ? `The average win was ${usd(avg(wins))}. ` : ""}${losses.length ? `The average loss was ${usd(avg(losses))}.` : ""}</p>
    <div class="tickets">${t.map(soldTicket).join("")}</div>` : `<p class="lead">No finished trades yet. Each one will appear here with why I bought, why I sold and what it made or lost.</p>`}`;
}
function strategies() {
  const status = { full: "Trading at full size", half: "Trading at half size", paused: "Paused" };
  const t = D.trades, bins = [["Under 45%", 0, 45], ["45% to 54%", 45, 55], ["55% and over", 55, 101]].map(([n, a, b]) => { const x = t.filter(k => k.confidence >= a && k.confidence < b); return [n, x.length, x.filter(k => k.pnl > 0).length]; });
  return `<h1>Five strategies, tested in public</h1><p class="lead">Each one starts with its record on past prices. Every live result then changes how much I trust it. Good results earn full size, weak ones get half, and bad ones are paused.</p>
    ${Object.values(D.strat).map(s => `<article class="sheet strategy"><div><h2>${esc(s.name)}</h2><p>${s.kind === "day" ? "Day trade: bought and sold the same day" : "Short swing trade: held for a few days"}</p><p>${esc(s.idea)}</p>
      <dl><dt>When I buy</dt><dd>${esc(s.buy)}</dd><dt>Where I admit I am wrong</dt><dd>${esc(s.stop)}</dd><dt>When I sell</dt><dd>${esc(s.exit)}</dd><dt>Tip</dt><dd>${esc(s.tip)}</dd></dl></div>
      <aside><span class="badge">${status[s.status]}</span><p class="big">${Math.round(s.win_chance * 100)}%</p><p>of these trades make money, by my current estimate</p>
      <p><b>On past prices:</b> ${s.backtest.trades.toLocaleString()} trades, ${Math.round(s.backtest.win_rate * 100)}% winners. For every $100 risked, the average result was ${Math.abs(s.backtest.avg_r) < .005 ? "about $0" : (s.backtest.avg_r > 0 ? "+" : "−") + usd(s.backtest.avg_r * 100, 0)}. <span class="soft">(${esc(s.backtest.period)})</span></p>
      <p><b>Live so far:</b> ${s.live.trades ? `${s.live.trades} finished, ${s.live.wins} made money, ${gain(s.live.pnl)}` : "no finished trades yet"}</p></aside></article>`).join("")}
    <h2>Is my confidence honest?</h2><p>If I say 50%, about half of those trades should make money. This table checks me.</p>
    <div class="scroll"><table><tr><th>When I said</th><th>Trades</th><th>Made money</th><th>Rate</th></tr>${bins.map(b => `<tr><td>${b[0]}</td><td>${b[1]}</td><td>${b[2]}</td><td>${b[1] ? Math.round(b[2] / b[1] * 100) + "%" : "No trades yet"}</td></tr>`).join("")}</table></div>
    <p class="soft">The past results use today's S&P 500 list. Companies that were dropped from the index are missing, which makes the past look a little better than it really was. Trading costs are included.</p>`;
}
function videos() {
  const v = Object.entries(D.videos).sort().reverse();
  return `<h1>One video after every closing bell</h1><p class="lead">About five minutes: the market, the news, each trade with its reason, and one strategy explained simply.</p>
    ${v.map(([d, x]) => `<article class="sheet video"><button class="frame" data-yt="${esc(x.id)}">Play video</button><div><h3>${esc(x.title)}</h3><p class="soft">${day(d)}</p><p>${esc(x.summary || "")}</p>
      <p><a href="https://youtu.be/${esc(x.id)}">Watch on YouTube</a></p></div></article>`).join("") || `<p>The first video comes after the market closes on ${day(D.state.first_day)}.</p>`}`;
}
const TERMS = [["Paper trading", "Practising with pretend money on real prices. You learn the same lessons without losing your savings."], ["S&P 500", "A list of about 500 of the biggest companies in the United States. When people say the market is up, they often mean this list."],
  ["Share", "A small piece of a company. If the company becomes more valuable, your piece usually does too."], ["Day trade", "Buying and selling on the same day. Nothing is held overnight."], ["Swing trade", "Holding for a few days or weeks to catch one move."],
  ["Limit order", "Buy only at my price or better. If the price never gets there, nothing happens."], ["Stop loss", "A price chosen before buying. If the stock falls to it, sell, no arguments. It turns a big mistake into a small one."], ["Target", "The price where I take the profit instead of hoping for more."],
  ["Volume", "How many shares changed hands. A price move on high volume means many people agreed with it."], ["Moving average", "The average price over the last 20, 50 or 200 days. It hides daily noise and shows the direction."], ["RSI", "A 0 to 100 score of how fast a price rose or fell. Very low means it fell hard and quickly."],
  ["Gap", "When a stock opens far from yesterday's closing price, usually because of news overnight."], ["VIX", "Often called the fear index. Under 20 is calm. Over 30 means investors are worried."], ["Slippage", "The small difference between the price you see and the price you get. I charge myself 0.05% each time."]];
function learn() {
  return `<h1>Start here if this is all new</h1><p class="lead">You do not need finance knowledge to follow along. Read these four steps, then open any trade.</p>
    <h2>How one trade works</h2><ol><li>I find a stock that fits one of five fixed setups.</li><li>I choose the price where I would admit I am wrong. That is the stop.</li><li>The distance to the stop decides how many shares I buy, so a loss costs about 1% of the account or less.</li><li>I sell at the stop, at the target or when time runs out. I never move the stop lower.</li></ol>
    <h2>How I keep this honest</h2><ul><li>Orders only fill at prices that happened after the order was made.</li><li>If one minute touches both my stop and my target, I count it as a loss.</li><li>If a stock opens below my stop, I take the worse opening price.</li><li>The desk checks prices about every 10 minutes and can run late. Stops and targets are then worked out from the one-minute prices in between, as a broker would have done.</li><li>Every check is saved to GitHub with the time on it.</li></ul>
    <h2>Words you will meet</h2><dl class="terms">${TERMS.map(t => `<div><dt>${t[0]}</dt><dd>${t[1]}</dd></div>`).join("")}</dl>
    <h2>Before you use real money</h2><p>Most people who day trade lose money. One month is far too short to prove that any strategy works, even if this account ends higher. Please treat this as a class, not as tips.</p>`;
}

const PAGES = { today, trades, strategies, videos, learn };
function show(focus) {
  if (!D) return;
  const page = PAGES[location.hash.slice(1)] ? location.hash.slice(1) : "today";
  main.innerHTML = PAGES[page]();
  document.querySelectorAll("nav a").forEach(a => a.getAttribute("href") === "#" + page ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
  if (focus) { scrollTo(0, 0); main.focus({ preventScroll: true }); }
}
main.addEventListener("click", e => {
  const b = e.target.closest("[data-yt]");
  if (b) b.outerHTML = `<div class="frame" style="padding:0"><iframe src="https://www.youtube-nocookie.com/embed/${encodeURIComponent(b.dataset.yt)}?autoplay=1" title="Daily video" allow="autoplay; fullscreen"></iframe></div>`;
});
async function refresh(first) {
  try {
    const [state, tradesList, events, equity, strat, vids] = await Promise.all([read("state.json"), read("trades.json", []), read("events.json", []), read("equity.json", []), read("strategies-view.json"), read("videos.json", {})]);
    const calls = await read(`calls/${state.day || state.first_day}.json`, null).catch(() => null);
    const changed = !D || D.state.updated !== state.updated;
    D = { state, trades: tradesList, events, equity, strat, videos: vids, calls };
    if (first || (changed && !main.querySelector("details[open], iframe"))) show();
  } catch (e) {
    if (!D) main.innerHTML = `<h1>The desk did not load</h1><p>${esc(e.message)}. Check your connection and reload the page. The raw record is always on <a href="https://github.com/${REPO}/tree/main/data">GitHub</a>.</p>`;
  }
}
addEventListener("hashchange", () => show(true));
refresh(true);
setInterval(() => document.hidden || refresh(), 120000);
