import { createChart, CandlestickSeries, HistogramSeries, LineSeries, AreaSeries, createSeriesMarkers, LineStyle, CrosshairMode, TickMarkType } from "https://cdn.jsdelivr.net/npm/lightweight-charts@5.4.0/dist/lightweight-charts.standalone.production.mjs";

const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const local = (t, o) => new Date(t * 1000).toLocaleString([], o);
const whole = x => x >= 1e9 ? (x / 1e9).toFixed(2) + "B" : x >= 1e6 ? (x / 1e6).toFixed(2) + "M" : x >= 1e3 ? (x / 1e3).toFixed(1) + "K" : String(x);
let live = [];
export function clearCharts() { live.forEach(c => c.remove()); live = []; }

function base(box, intraday) {
  const c = createChart(box, {
    autoSize: true, layout: { background: { color: "transparent" }, textColor: css("--soft"), fontFamily: "IBM Plex Sans, sans-serif", fontSize: 12, attributionLogo: true },
    grid: { vertLines: { color: css("--line") + "55" }, horzLines: { color: css("--line") + "88" } }, crosshair: { mode: CrosshairMode.Normal },
    rightPriceScale: { borderColor: css("--line") }, handleScroll: { vertTouchDrag: false },
    timeScale: { borderColor: css("--line"), timeVisible: intraday, secondsVisible: false, rightOffset: 4,
      tickMarkFormatter: (t, type) => typeof t !== "number" ? null : type >= TickMarkType.Time ? local(t, { hour: "numeric", minute: "2-digit" }) : local(t, { month: "short", day: "numeric" }) },
    localization: { timeFormatter: t => local(t, intraday ? { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" } : { weekday: "short", month: "short", day: "numeric", year: "numeric" }) },
  });
  live.push(c);
  return c;
}
const average = (rows, n) => rows.map((r, i) => i < n - 1 ? null : { time: r[0], value: rows.slice(i - n + 1, i + 1).reduce((s, x) => s + x[4], 0) / n }).filter(Boolean);
/* the day's average price, weighted by volume; restarts each morning */
function vwap(rows) {
  let key, pv = 0, v = 0;
  return rows.map(r => {
    const d = new Date(r[0] * 1000).toLocaleDateString("en-CA", { timeZone: "America/New_York" });
    if (d !== key) { key = d; pv = v = 0; }
    pv += (r[2] + r[3] + r[4]) / 3 * r[5]; v += r[5];
    return { time: r[0], value: v ? pv / v : r[4] };
  });
}

export function candles(box, legend, rows, { intraday, levels = [], marks = [], volume = true }) {
  const c = base(box, intraday), up = css("--up"), down = css("--down");
  const s = c.addSeries(CandlestickSeries, { upColor: up, downColor: down, wickUpColor: up, wickDownColor: down, borderVisible: false });
  s.setData(rows.map(r => ({ time: r[0], open: r[1], high: r[2], low: r[3], close: r[4] })));
  if (volume) {
    const v = c.addSeries(HistogramSeries, { priceFormat: { type: "volume" }, priceScaleId: "v", lastValueVisible: false, priceLineVisible: false });
    v.priceScale().applyOptions({ scaleMargins: { top: .84, bottom: 0 } });
    v.setData(rows.map(r => ({ time: r[0], value: r[5], color: (r[4] >= r[1] ? up : down) + "66" })));
    s.priceScale().applyOptions({ scaleMargins: { top: .08, bottom: .2 } });
  }
  const line = (data, color) => c.addSeries(LineSeries, { color, lineWidth: 2, lastValueVisible: false, priceLineVisible: false, crosshairMarkerVisible: false }).setData(data);
  if (intraday) line(vwap(rows), css("--gold"));
  else { line(average(rows, 20), css("--gold")); line(average(rows, 50), css("--blue")); }
  /* keep entry, stop and target inside the picture, but never squash the candles flat */
  const hi = Math.max(...rows.slice(-120).map(r => r[2])), lo = Math.min(...rows.slice(-120).map(r => r[3])), room = (hi - lo) * 1.2;
  const near = levels.filter(l => l.price && l.price < hi + room && l.price > lo - room);
  s.applyOptions({ autoscaleInfoProvider: make => { const a = make(); if (a?.priceRange) for (const l of near) { a.priceRange.minValue = Math.min(a.priceRange.minValue, l.price); a.priceRange.maxValue = Math.max(a.priceRange.maxValue, l.price); } return a; } });
  for (const l of levels) if (l.price) s.createPriceLine({ price: l.price, color: css(l.color), lineWidth: 1, lineStyle: l.solid ? LineStyle.Solid : LineStyle.Dashed, axisLabelVisible: true, title: l.title });
  marks = marks.filter(m => m.t >= rows[0][0]);       /* a buy from before the first candle has no place here */
  const times = rows.map(r => r[0]), snap = t => times.reduce((a, x) => x <= t ? x : a, times[0]);
  if (marks.length) createSeriesMarkers(s, marks.map(m => ({ time: snap(m.t), position: m.buy ? "belowBar" : "aboveBar", shape: m.buy ? "arrowUp" : "arrowDown", color: m.buy ? css("--blue") : css("--gold"), text: m.text, size: 1.4 })).sort((a, b) => a.time - b.time));
  const show = r => legend.innerHTML = `Open <b>${r[1].toFixed(2)}</b>High <b>${r[2].toFixed(2)}</b>Low <b>${r[3].toFixed(2)}</b>Close <b>${r[4].toFixed(2)}</b>${volume ? `Volume <b>${whole(r[5])}</b>` : ""}`;
  show(rows.at(-1));
  const byTime = new Map(rows.map(r => [r[0], r]));
  c.subscribeCrosshairMove(p => show(byTime.get(p.time) || rows.at(-1)));
  if (intraday && rows.length <= 160) c.timeScale().fitContent();
  else if (intraday) c.timeScale().setVisibleLogicalRange({ from: rows.length - 156, to: rows.length + 4 });      /* drag to see older candles */
  else c.timeScale().setVisibleLogicalRange({ from: rows.length - (box.clientWidth < 500 ? 60 : 125), to: rows.length + 4 });
}

export function equityChart(box, mine, index, intraday) {
  const c = base(box, intraday);
  const priceFormat = { type: "custom", formatter: x => "$" + Math.round(x).toLocaleString("en-US") };
  const a = c.addSeries(AreaSeries, { priceFormat, lineColor: css("--blue"), topColor: css("--blue") + "44", bottomColor: css("--blue") + "05", lineWidth: 2, title: index ? "Mine" : "" });
  a.setData(mine);
  if (index?.length) c.addSeries(LineSeries, { priceFormat, color: css("--gold"), lineWidth: 2, title: "S&P 500" }).setData(index);
  c.timeScale().fitContent();
}
