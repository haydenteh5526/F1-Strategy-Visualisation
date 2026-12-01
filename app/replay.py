"""Animated race replays: each driver's car drives its own data on the real lap clock (compressed)."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

import charts

DURATION_MS = 9000  # Whole race, compressed.
EXPLORATION = Path(__file__).resolve().parents[1]/'docs/pit-vsc-exploration'
# Recorded deployment, ending and all-clear times of each VSC, from the committed pit/VSC exploration.
VSC_CLOCK = EXPLORATION/'summary.json'
PIT_COMPARISONS = EXPLORATION/'pit_event_comparisons.csv'


def vsc_clock(path: Path = VSC_CLOCK) -> list[dict]:
    """Session-clock seconds for each VSC and its comparison laps; empty if the summary is missing, so nothing is guessed."""
    if not path.exists():
        return []
    return [{'name': w['event'], 'label': f'{ORDINALS[i]} Virtual Safety Car' if i < len(ORDINALS) else f'Virtual Safety Car {i+1}',
             'start': w['start_seconds'], 'ending': w['ending_seconds'], 'clear': w['clear_seconds'],
             'before': w['comparison_before_lap'], 'after': w['comparison_after_lap']}
            for i, w in enumerate(json.loads(path.read_text(encoding='utf-8'))['windows'])]


ORDINALS = ['First', 'Second', 'Third', 'Fourth']   # Spelled out for fans: "First Virtual Safety Car", not "VSC 1".


def pit_data(drivers: list[str], path: Path = PIT_COMPARISONS) -> list[dict]:
    """Every pit visit with its recorded span and how it relates to the VSC clock, for the selected drivers."""
    if not path.exists():
        return []
    table = pd.read_csv(path)
    table = table.loc[table.Driver.isin(drivers)]
    return [{'driver': r.Driver, 'entryLap': int(r.EntryLap), 'entry': float(r.EntrySeconds), 'exit': float(r.ExitSeconds),
             'elapsed': float(r.PitLaneElapsedSeconds), 'whole': bool(r.WholeLapHasVSC), 'overlap': float(r.VSCOverlapSeconds),
             'near': bool(r.WithinOneSecondOfBoundary), 'nearest': float(r.NearestVSCBoundarySeconds)}
            for r in table.itertuples()]


def event_data(laps: pd.DataFrame, order: list[str], clock: list[dict]) -> list[dict]:
    """Lap completions around each VSC, on the session clock (seconds from deployment), plus drivers lacking a non-pit sample."""
    events = []
    for c in clock:
        window = laps.loc[laps.LapNumber.between(c['before'], c['after'])]
        series, notes = [], []
        for driver in order:
            rows = window.loc[window.Driver.eq(driver)].sort_values('LapNumber')
            series.append({'code': driver, 'name': charts.name(driver), 'points': [
                {'lap': int(r.LapNumber), 'x': float(r.TimeSeconds)-c['start'], 'pos': int(r.Position),
                 'gap': float(r.GapToEarliestLapCompletionSeconds),
                 'time': None if (r.IsFirstLap or r.IsPitInLap or r.IsPitOutLap) else float(r.LapTimeSeconds),
                 'vscLap': bool(r.HasVSC), 'pit': bool(r.IsPitInLap or r.IsPitOutLap)} for r in rows.itertuples()]})
            affected = rows.loc[rows.HasVSC]
            if len(affected) and affected[~(affected.IsFirstLap | affected.IsPitInLap | affected.IsPitOutLap)].empty:
                notes.append(f"{charts.name(driver)} has no lap-time dot in the {c['label'][0].lower()+c['label'][1:]}: "
                             'both laps it affected were pit-stop laps, which are left out.')
        events.append({**c, 'series': series, 'notes': notes,
                       'ending_x': c['ending']-c['start'], 'clear_x': c['clear']-c['start']})
    return events


def left_out_because(lap) -> str:
    """Plain words for why a lap is not a normal racing lap, for the hover text on the tyre-age gaps."""
    if lap.IsPitInLap or lap.IsPitOutLap:
        return 'pit stop'
    if lap.IsFirstLap:
        return 'first lap'
    for flag, words in (('HasVSC', 'Virtual Safety Car'), ('HasSafetyCar', 'Safety Car'), ('HasYellow', 'yellow flag'), ('Deleted', 'lap time deleted')):
        if getattr(lap, flag):
            return words
    return 'timing flagged as inaccurate'


def race_data(laps: pd.DataFrame, mode: str) -> dict:
    """Per-driver lap clock from the prepared laps: each lap starts when the previous one ends."""
    order = charts.driver_order(laps)
    palette = dict(zip(charts.TEAMS, charts.TEAM_COLORS[mode]))
    drivers = []
    for i, driver in enumerate(order):
        rows = laps.loc[laps.Driver.eq(driver)].sort_values('LapNumber')
        starts = rows.TimeSeconds.shift(1).fillna(rows.LapStartTimeSeconds)
        drivers.append({
            'code': driver, 'name': charts.name(driver), 'team': rows.Team.iloc[0], 'color': palette[rows.Team.iloc[0]], 'dashed': i % 2 == 1,
            'laps': [{'lap': int(r.LapNumber), 'start': float(s), 'end': float(r.TimeSeconds), 'pos': int(r.Position),
                      'compound': r.Compound, 'stint': int(r.Stint), 'pitIn': bool(r.IsPitInLap), 'fresh': bool(r.FreshTyre),
                      'time': float(r.LapTimeSeconds), 'age': int(r.TyreLife), 'normal': bool(r.EligibleForPace),
                      'why': None if r.EligibleForPace else left_out_because(r)}
                     for r, s in zip(rows.itertuples(), starts)]})
    bands = charts.vsc_bands(laps)
    summary = charts.pace_summary(laps.loc[laps.EligibleForPace]).set_index('Driver')
    pace = [{'code': d['code'], 'name': d['name'], 'color': d['color'], 'dashed': d['dashed'], 'low': float(summary.Low[d['code']]),
             'high': float(summary.High[d['code']]), 'typical': float(summary.Typical[d['code']]),
             'n': int(summary.Laps[d['code']])} for d in drivers if d['code'] in summary.index]
    clock = vsc_clock()
    t0 = min(d['laps'][0]['start'] for d in drivers)
    return {'drivers': drivers, 'pace': pace, 'vsc': [[int(b.Start)-1, int(b.End)] for b in bands.itertuples()],
            'clock': clock, 'events': event_data(laps, order, clock), 'pits': pit_data(order),
            'normalLap': float(laps.loc[laps.EligibleForPace, 'LapTimeSeconds'].median()) if laps.EligibleForPace.any() else None,
            'normalLaps': int(laps.EligibleForPace.sum()),
            'finish': int(laps.LapNumber.max()), 'duration': DURATION_MS,
            't0': t0, 't1': max(d['laps'][-1]['end'] for d in drivers),
            'tyres': dict(zip(charts.COMPOUNDS, charts.COMPOUND_COLORS)),
            'ink': charts.INK[mode], 'muted': '#898781', 'grid': '#2c2c38' if mode == 'dark' else '#e6eaf1',
            'surface': charts.SURFACE[mode], 'vscColor': '#eda100'}


ARIA = {
    'timeline': 'Tyre stints for each driver across the race. Each bar is one set of tyres, labelled Soft, Medium or Hard, with pit stops as gaps and Virtual Safety Car laps shaded.',
    'pace': 'Typical lap time and the middle half of normal racing laps for each driver, with the number of laps behind each.',
    'tyres': 'Lap time against tyre age for each driver, one dot per normal racing lap, coloured by tyre, with a line joining laps next to each other in a stint and a dotted line across laps left out. A second set of the same tyre has a dashed line.',
    'pitclock': 'Pit stops near each Virtual Safety Car on one shared clock, one row per stop, with a label beside each saying whether the car was in the pit lane during it.',
    'event': 'Lap time, race position and seconds behind the first car at each lap completion around both Virtual Safety Car periods. Amber rings mark laps a Virtual Safety Car affected.',
    'positions': "Each driver's race position after every lap, with pit stops marked.",
}


def html(laps: pd.DataFrame, kind: str, mode: str, height: int) -> str:
    """kind is 'timeline', 'pace', 'tyres', 'pitclock', 'event' or 'positions'."""
    return (TEMPLATE.replace('%DATA%', json.dumps(race_data(laps, mode)))
            .replace('%KIND%', kind).replace('%HEIGHT%', str(height))
            .replace('%PANELS%', 'panels' if kind in ('pitclock', 'event') else '').replace('%ARIA%', ARIA[kind]))


TEMPLATE = r'''<!doctype html><html><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Titillium+Web:wght@400;700;900&display=swap" rel="stylesheet">
<style>
  html, body { margin: 0; background: transparent; font-family: 'Titillium Web', system-ui, sans-serif; }
  #wrap { position: relative; }
  svg { display: block; width: 100%; height: %HEIGHT%px; }
  #replay { position: absolute; left: 6px; top: 4px; border: none; border-radius: 16px; padding: 4px 12px;
    background: #e10600; color: #fff; font: 700 12px 'Titillium Web', sans-serif; letter-spacing: .08em; cursor: pointer; }
  #replay:hover { box-shadow: 0 0 12px #e10600; }
  body.panels #replay { display: none; }
  .label { font-size: 12px; font-weight: 700; }
  .axis { font-size: 11px; }
  .counter { font-size: 18px; font-weight: 900; font-style: italic; letter-spacing: .04em; }
</style></head>
<body class="%PANELS%"><div id="wrap"><svg id="chart" role="img" aria-label="%ARIA%"></svg><button id="replay" type="button">&#8635; REPLAY</button></div>
<script>
const D = %DATA%, KIND = '%KIND%', H = %HEIGHT%;
const svg = document.getElementById('chart');
const CAR = '<symbol id="car" viewBox="0 0 200 50"><path d="M8 31 L38 27 L66 19 L104 16 L118 9 L132 9 L136 17 L168 21 L186 27 L190 32 L8 34 Z" fill="currentColor"/>'
  + '<path d="M100 16 Q112 6 126 11" stroke="#f0efec" stroke-width="5" fill="none"/><rect x="4" y="8" width="18" height="5" fill="#f0efec"/>'
  + '<rect x="12" y="10" width="4" height="20" fill="#f0efec"/><path d="M176 33 L198 33 L198 38 L174 38 Z" fill="#f0efec"/>'
  + '<circle cx="40" cy="36" r="12" fill="#0b0b0b"/><circle cx="160" cy="37" r="11" fill="#0b0b0b"/></symbol>';
const esc = s => String(s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));

function progress(d, t) {
  const L = d.laps;
  if (t <= L[0].start) return 0;
  for (const l of L) if (t < l.end) return l.lap - 1 + (t - l.start) / (l.end - l.start);
  return L[L.length - 1].lap;
}
function posAt(d, p) {  // Positions are recorded at lap completion: hold the last recorded one, never blend between laps.
  const L = d.laps, done = Math.floor(p);
  return L[Math.min(Math.max(done, 1), L.length) - 1].pos;
}
function car(x, y, color, title) {
  return `<g transform="translate(${x - 58},${y - 8})" style="color:${color}"><title>${esc(title)}</title>`
       + `<use href="#car" width="62" height="16"/></g>`;
}

function lapFrame(t) {
  const W = svg.clientWidth || 900, finish = D.finish;
  const M = KIND === 'timeline' ? {l: 104, r: 24, t: 34, b: 34} : {l: 48, r: 96, t: 34, b: 34};   // Room for surnames.
  const xs = lap => M.l + lap / (finish + .6) * (W - M.l - M.r);
  const plotB = H - M.b;
  const ps = D.drivers.map(d => progress(d, t));
  const leaderLap = Math.min(finish, Math.floor(Math.max(...ps)) + 1);
  let s = `<defs>${CAR}</defs>`;
  for (let lap = 0; lap <= finish; lap += 5)
    s += `<line x1="${xs(lap)}" x2="${xs(lap)}" y1="${M.t}" y2="${plotB}" stroke="${D.grid}"/>`
       + `<text class="axis" x="${xs(lap)}" y="${plotB + 16}" fill="${D.ink}" text-anchor="middle">${lap}</text>`;
  s += `<text class="axis" x="${(M.l + W - M.r) / 2}" y="${H - 6}" fill="${D.ink}" text-anchor="middle" font-weight="700">Lap</text>`;
  for (const [a, b] of D.vsc)
    s += `<rect x="${xs(a)}" y="${M.t}" width="${xs(b) - xs(a)}" height="${plotB - M.t}" fill="${D.muted}" opacity=".16"/>`;
  if (D.vsc.length)   // One key instead of a label on each band, so the words never collide; it starts clear of the REPLAY button.
    s += `<rect x="112" y="10" width="14" height="12" fill="${D.muted}" opacity=".45"/>`
       + `<text class="axis" x="132" y="20" fill="${D.ink}">Virtual Safety Car</text>`;
  s += `<line x1="${xs(finish)}" x2="${xs(finish)}" y1="${M.t}" y2="${plotB}" stroke="${D.ink}" stroke-dasharray="3 3" opacity=".6"/>`
     + `<text class="axis" x="${xs(finish) - 4}" y="${plotB - 6}" fill="${D.ink}" text-anchor="end" font-weight="700">FINISH</text>`
     + `<text class="counter" x="${W - M.r}" y="20" fill="${D.ink}" text-anchor="end">LAP ${leaderLap} / ${finish}</text>`;

  if (KIND === 'timeline') {
    const row = (plotB - M.t) / D.drivers.length;
    D.drivers.forEach((d, i) => {
      const y = M.t + row * (i + .5), p = ps[i];
      s += `<rect x="${M.l - 26}" y="${y - 8}" width="8" height="16" rx="2" fill="${d.color}"/>`
         + `<text class="label" x="${M.l - 32}" y="${y + 4}" fill="${D.ink}" text-anchor="end">${esc(d.name)}</text>`;
      const stints = {};
      for (const l of d.laps) (stints[l.stint] = stints[l.stint] || []).push(l);
      for (const laps of Object.values(stints)) {
        const first = laps[0].lap, last = laps[laps.length - 1].lap;
        if (p <= first - 1) continue;
        const x0 = xs(first - 1 + .2), x1 = xs(Math.min(p, last - .2));
        const c = D.tyres[laps[0].compound], name = laps[0].compound[0] + laps[0].compound.slice(1).toLowerCase();
        if (x1 > x0) s += `<rect x="${x0}" y="${y - 8}" width="${x1 - x0}" height="16" rx="6" fill="${c}">`
          + `<title>${esc(d.name)} · ${name}${laps[0].fresh ? '' : ' (used)'} · laps ${first}–${last}</title></rect>`;
        if (p > first - 1 + .5)
          s += `<circle cx="${xs(first - 1 + 1.3)}" cy="${y}" r="8" fill="${D.surface}" stroke="${c}" stroke-width="2.5"/>`
             + `<text x="${xs(first - 1 + 1.3)}" y="${y + 3.5}" fill="${D.ink}" font-size="10" font-weight="700" text-anchor="middle">${laps[0].compound[0]}</text>`;
      }
      if (p < finish) s += car(xs(p), y - 16, d.color, `${d.name} · lap ${Math.ceil(p) || 1}`);
    });
  } else if (KIND === 'positions') {
    const maxPos = Math.max(...D.drivers.flatMap(d => d.laps.map(l => l.pos)));
    const ys = pos => M.t + (pos - 1) / Math.max(1, maxPos - 1) * (plotB - M.t);
    for (let pos = 1; pos <= maxPos; pos++)
      s += `<text class="axis" x="${M.l - 8}" y="${ys(pos) + 4}" fill="${D.ink}" text-anchor="end">${pos}</text>`;
    s += `<text class="axis" x="12" y="${(M.t + plotB) / 2}" fill="${D.ink}" font-weight="700" transform="rotate(-90 12 ${(M.t + plotB) / 2})" text-anchor="middle">Position</text>`;
    D.drivers.forEach((d, i) => {
      const p = ps[i], pts = [[0, d.laps[0].pos]];
      for (const l of d.laps) if (l.lap <= p) pts.push([l.lap, l.pos]);
      pts.push([p, posAt(d, p)]);
      s += `<polyline points="${pts.map(([l, q]) => `${xs(l)},${ys(q)}`).join(' ')}" fill="none" stroke="${d.color}" stroke-width="2.5"`
         + `${d.dashed ? ' stroke-dasharray="6 4"' : ''}/>`;
      for (const l of d.laps) if (l.pitIn && l.lap <= p)
        s += `<circle cx="${xs(l.lap)}" cy="${ys(l.pos)}" r="5" fill="${d.color}" stroke="${D.surface}" stroke-width="2"><title>${esc(d.name)} pit stop, lap ${l.lap}</title></circle>`;
      const [x, y] = [xs(p), ys(posAt(d, p))];
      if (p < finish) s += car(x, y, d.color, `${d.name} · position ${Math.round(posAt(d, p))}`)
        + `<text class="label" x="${x + 6}" y="${y + 4}" fill="${D.ink}">${esc(d.name)}</text>`;
      else s += `<text class="label" x="${xs(finish) + 6}" y="${y + 4}" fill="${D.ink}">${esc(d.name)}</text>`;
    });
  }
  svg.innerHTML = s;
}

function mark(x, y, color, triangle, title, hollow, affected) {  // Team colour plus a shape per team-mate keeps drivers apart.
  const ring = affected ? `<circle class="affected" cx="${x}" cy="${y}" r="9" fill="none" stroke="${D.vscColor}" stroke-width="2"/>` : '';
  const shape = triangle ? `<path d="M${x} ${y - 6} L${x + 5.5} ${y + 4} L${x - 5.5} ${y + 4} Z"`
                         : `<circle cx="${x}" cy="${y}" r="4.6"`;
  const paint = hollow ? `fill="${D.surface}" stroke="${color}" stroke-width="2"` : `fill="${color}" stroke="${D.surface}" stroke-width="1"`;
  return `${ring}${shape} ${paint}><title>${esc(title)}</title>${triangle ? '</path>' : '</circle>'}`;
}
function bigMark(x, y, color, triangle, title) {
  const shape = triangle ? `<path d="M${x} ${y - 10} L${x + 9.5} ${y + 7} L${x - 9.5} ${y + 7} Z"` : `<circle cx="${x}" cy="${y}" r="8"`;
  return `${shape} fill="${color}" stroke="${D.surface}" stroke-width="2"><title>${esc(title)}</title>${triangle ? '</path>' : '</circle>'}`;
}
const LEGEND_STEP = 100;   // Room for the longest surname in the driver key.
function legend(x, y, perRow) {   // perRow wraps the key onto further lines when the screen is narrow.
  const per = perRow || D.drivers.length;
  return D.drivers.map((d, i) => { const cx = x + (i % per) * LEGEND_STEP, cy = y + Math.floor(i / per) * 18;
    return mark(cx, cy - 4, d.color, d.dashed, d.name) + `<text class="label" x="${cx + 10}" y="${cy}" fill="${D.ink}">${esc(d.name)}</text>`; }).join('');
}
function yTitle(text, top, bottom) {
  const mid = (top + bottom) / 2;
  return `<text class="axis" x="12" y="${mid}" fill="${D.ink}" font-weight="700" transform="rotate(-90 12 ${mid})" text-anchor="middle">${text}</text>`;
}
function counter(W, right) {
  const ps = D.drivers.map(d => d.p), lap = Math.min(D.finish, Math.floor(Math.max(...ps)) + 1);
  return `<text class="counter" x="${W - right}" y="20" fill="${D.ink}" text-anchor="end">LAP ${lap} / ${D.finish}</text>`;
}

function paceFrame(k) {  // Each car lays down its driver's middle-half bar; the typical-lap dot pops in as it passes.
  const W = svg.clientWidth || 900, M = {l: 112, r: 150, t: 40, b: 40}, plotB = H - M.b, P = D.pace;
  const lo = Math.min(...P.map(q => q.low)) - .3, hi = Math.max(...P.map(q => q.high)) + .3;
  const xs = v => M.l + (v - lo) / (hi - lo) * (W - M.l - M.r), row = (plotB - M.t) / P.length;
  let s = `<defs>${CAR}</defs>`;
  for (let v = Math.ceil(lo * 2) / 2; v <= hi; v += .5)
    s += `<line x1="${xs(v)}" x2="${xs(v)}" y1="${M.t}" y2="${plotB}" stroke="${D.grid}"/>`
       + `<text class="axis" x="${xs(v)}" y="${plotB + 16}" fill="${D.ink}" text-anchor="middle">${v.toFixed(1)}</text>`;
  s += `<text class="axis" x="${(M.l + W - M.r) / 2}" y="${H - 6}" fill="${D.ink}" text-anchor="middle" font-weight="700">Lap time (s)</text>`;
  P.forEach((q, i) => {
    const y = M.t + row * (i + .5), travel = Math.min(1, Math.max(0, k * 1.3 - i * .05));
    const carX = xs(lo) + travel * (xs(q.high) - xs(lo));
    s += mark(14, y, q.color, q.dashed, q.name) + `<text class="label" x="${M.l - 10}" y="${y + 4}" fill="${D.ink}" text-anchor="end">${esc(q.name)}</text>`;
    if (carX > xs(q.low))
      s += `<rect x="${xs(q.low)}" y="${y - 5}" width="${Math.min(carX, xs(q.high)) - xs(q.low)}" height="10" rx="5" fill="${q.color}" fill-opacity=".4" stroke="${q.color}" stroke-width="1.5"/>`;
    if (carX >= xs(q.typical))
      s += bigMark(xs(q.typical), y, q.color, q.dashed, `${q.name} typical lap ${q.typical.toFixed(3)} s from ${q.n} laps`);
    s += travel < 1 ? car(carX, y, q.color, q.name)
                    : `<text class="label" x="${xs(q.high) + 10}" y="${y + 4}" fill="${D.ink}">${q.typical.toFixed(2)} s · ${q.n} laps</text>`;
  });
  svg.innerHTML = s;
}

function tyreKey(W) {   // What the three line styles mean: on one row when it fits, otherwise one per row, wrapped.
  const left = 12, room = W - 8 - left, sw = 28, sep = 22;
  const items = [['', 'first set of a tyre'], ['5 3', 'second set of the same tyre'],
                 ['1 4', 'laps left out (Virtual Safety Car, yellow flag or deleted lap time)']];
  const oneRow = items.reduce((a, [, text]) => a + sw + measure(text), 0) + sep * (items.length - 1) <= room;
  let x = left, line = 0;
  const rows = items.map(([dash, text]) => {
    const r = {x, line, dash, parts: oneRow ? [text] : wrapLines(text, room - sw)};
    if (oneRow) x += sw + measure(text) + sep; else line += r.parts.length;
    return r;
  });
  return {h: (oneRow ? 1 : line) * 16 + 10, draw: y => rows.map(r => {
    const ly = y + r.line * 16 - 4;
    r.parts.forEach((p, k) => BOXES.push({kind: 'tyre key', x: r.x, y: y + (r.line + k) * 16 - 10, w: sw + measure(p), h: 13}));
    return `<line class="key" x1="${r.x}" x2="${r.x + 20}" y1="${ly}" y2="${ly}" stroke="${D.ink}" stroke-width="2"`
      + (r.dash ? ` stroke-dasharray="${r.dash}"` : '') + (r.dash === '1 4' ? ' stroke-linecap="round"' : '') + '/>'
      + r.parts.map((p, k) => `<text class="axis" x="${r.x + sw}" y="${y + (r.line + k) * 16}" fill="${D.ink}">${esc(p)}</text>`).join('');
  }).join('')};
}
function leftOut(d, after, before) {   // Hover text for a dotted gap: which laps it stands for and why they were left out.
  const out = d.laps.filter(l => l.lap > after && l.lap < before);
  if (!out.length) return `${d.name}: no lap recorded between laps ${after} and ${before}`;
  const which = out.length === 1 ? `lap ${out[0].lap}` : `laps ${out[0].lap}–${out[out.length - 1].lap}`;
  return `${d.name}: ${which} left out (${[...new Set(out.map(l => l.why || 'not a normal racing lap'))].join(', ')})`;
}

function tyreFrame(t) {  // One panel per driver: the car draws each stint as its tyres age, on the race clock.
  const W = svg.clientWidth || 900, cols = W < 600 ? 1 : 2, rows = Math.ceil(D.drivers.length / cols), gap = 30, key = tyreKey(W);
  const M = {l: 58, r: 26, t: 34, b: 40 + key.h}, pw = (W - M.l - M.r - gap * (cols - 1)) / cols;
  const HH = cols === 1 ? M.t + M.b + rows * 150 + (rows - 1) * gap : H + key.h, ph = (HH - M.t - M.b - gap * (rows - 1)) / rows;
  const normal = D.drivers.map(d => d.laps.filter(l => l.normal)), all = normal.flat();
  const lo = Math.floor(Math.min(...all.map(l => l.time))), hi = Math.ceil(Math.max(...all.map(l => l.time)));
  const maxAge = Math.max(...all.map(l => l.age)) + 2;
  D.drivers.forEach(d => d.p = progress(d, t));
  let s = `<defs>${CAR}</defs>` + counter(W, M.r) + yTitle('Lap time (s)', M.t, HH - M.b)
        + `<text class="axis" x="${(M.l + W - M.r) / 2}" y="${HH - key.h - 6}" fill="${D.ink}" text-anchor="middle" font-weight="700">Tyre age (laps)</text>`
        + key.draw(HH - key.h + 14);
  D.drivers.forEach((d, i) => {
    const ox = M.l + (i % cols) * (pw + gap), oy = M.t + Math.floor(i / cols) * (ph + gap), top = oy + 20, bottom = oy + ph;
    const xs = a => ox + a / maxAge * pw, ys = v => bottom - (v - lo) / (hi - lo) * (bottom - top);
    s += `<text class="label" x="${ox}" y="${oy + 10}" fill="${D.ink}">${esc(d.name)} · ${esc(d.team)} · ${normal[i].length} laps</text>`;
    for (let v = lo; v <= hi; v++)
      s += `<line x1="${ox}" x2="${ox + pw}" y1="${ys(v)}" y2="${ys(v)}" stroke="${D.grid}"/>`
         + (i % cols === 0 ? `<text class="axis" x="${ox - 6}" y="${ys(v) + 4}" fill="${D.ink}" text-anchor="end">${v}</text>` : '');
    if (Math.floor(i / cols) === rows - 1)
      for (let a = 0; a < maxAge; a += 5) s += `<text class="axis" x="${xs(a)}" y="${bottom + 14}" fill="${D.ink}" text-anchor="middle">${a}</text>`;
    const seen = normal[i].filter(l => l.lap <= d.p), stints = {}, setOf = {}, sets = {};
    for (const l of seen) (stints[l.stint] = stints[l.stint] || []).push(l);
    for (const l of d.laps) if (!(l.stint in setOf)) setOf[l.stint] = sets[l.compound] = (sets[l.compound] || 0) + 1;   // 1st, 2nd... set of that tyre.
    const dots = [], trail = [], ends = [];
    const along = (a, b) => {   // Points along a drawn line, so labels can keep off it.
      const n = Math.max(1, Math.ceil(Math.hypot(xs(b.age) - xs(a.age), ys(b.time) - ys(a.time)) / 5));
      for (let k = 1; k < n; k++)
        trail.push({x: xs(a.age) + (xs(b.age) - xs(a.age)) * k / n - 1, y: ys(a.time) + (ys(b.time) - ys(a.time)) * k / n - 1, w: 2, h: 2});
    };
    for (const [stint, laps] of Object.entries(stints)) {
      const c = D.tyres[laps[0].compound], again = setOf[stint] > 1;
      // A line joins laps next to each other in the stint, so each stint reads as one shape. A later set of the same tyre is dashed,
      // so two stints in one colour can be told apart. Where laps were left out, a dotted line crosses the gap and says why; it is
      // drawn at full strength, because Medium and Hard fall below 3:1 on white when faded, and the dots alone mark it as a gap.
      let run = [];
      const join = () => { if (run.length > 1) s += `<polyline class="stint" points="${run.map(l => `${xs(l.age)},${ys(l.time)}`).join(' ')}" fill="none" stroke="${c}" stroke-width="1.5"${again ? ' stroke-dasharray="5 3"' : ''}/>`; run = []; };
      laps.forEach((l, k) => {
        const prev = laps[k - 1];
        if (prev) along(prev, l);
        if (prev && l.age !== prev.age + 1) {
          join();
          // The dotted line is thin and gappy, so an invisible wider line on top carries the hover text too.
          const ends = `x1="${xs(prev.age)}" y1="${ys(prev.time)}" x2="${xs(l.age)}" y2="${ys(l.time)}"`;
          s += `<g class="gap"><title>${esc(leftOut(d, prev.lap, l.lap))}</title>`
             + `<line ${ends} stroke="${c}" stroke-width="1.5" stroke-dasharray="1 4" stroke-linecap="round"/>`
             + `<line class="hover" ${ends} stroke="transparent" stroke-width="8"/></g>`;
        }
        run.push(l);
      });
      join();
      for (const l of laps) { s += `<circle cx="${xs(l.age)}" cy="${ys(l.time)}" r="3.2" fill="${c}"><title>${esc(d.name)} stint ${stint}, tyre age ${l.age}: ${l.time.toFixed(3)} s</title></circle>`;
        dots.push({x: xs(l.age) - 3.2, y: ys(l.time) - 3.2, w: 6.4, h: 6.4}); }
      const lastLap = Math.max(...d.laps.filter(l => l.stint == stint).map(l => l.lap)), end = laps[laps.length - 1];
      if (d.p >= lastLap) {
        const tyre = laps[0].compound[0] + laps[0].compound.slice(1).toLowerCase(), nth = ['', '', '2nd', '3rd', '4th'][setOf[stint]] || 'another';
        const count = ` · ${normal[i].filter(l => l.stint == stint).length} laps`;
        ends.push({variants: again ? [`${tyre} (${nth} set)${count}`, `${tyre} (${nth})${count}`, `${tyre} (${nth})`] : [`${tyre}${count}`, tyre],
                   x: xs(end.age), y: ys(end.time), c});
      }
    }
    // Each stint's label goes at the end of its line, or as close to it as it can sit without touching another label, dot or line;
    // the full wording may cross a line before a shorter wording is tried, and only the last resort covers a dot. A label that had
    // to move up or down gets a thin line in its tyre colour back to the last dot of its line, so it is clear which line it names.
    const right = i % cols === cols - 1 ? W - 4 : ox + pw + gap - 6, placed = [];
    const clear = b => !dots.some(p => hit(b, p, 0)), offLines = b => !trail.some(p => hit(b, p, 0));
    for (const e of ends) {
      const options = e.variants.map(text => {
        const w = measure(text), boxes = [];
        for (const dy of [0, -13, 13, -26, 26, -39, 39, -52, 52]) for (const side of [1, -1]) {
          const x = side > 0 ? e.x + 7 : e.x - 7 - w;
          boxes.push({x, y: e.y + dy - 7, w, h: 13, anchorX: side > 0 ? e.x + 7 : e.x - 7, side, text});
        }
        const inside = boxes.filter(b => b.x >= ox && b.x + b.w <= right && b.y >= top - 6 && b.y + b.h <= bottom + 4);
        return {inside, free: inside.filter(b => !placed.some(p => hit(b, p, 1)))};
      });
      const best = options.reduce((found, o) => found || o.free.find(b => clear(b) && offLines(b)) || o.free.find(clear), null);
      const box = best || options.reduce((found, o) => found || o.free[0], null) || options[0].inside[0]
        || {x: e.x + 7, y: e.y - 7, w: measure(e.variants[0]), h: 13, anchorX: e.x + 7, side: 1, text: e.variants[0]};
      placed.push(box);
      const leader = Math.abs(box.y + 7 - e.y) > 2;
      if (leader) s += `<line class="leader" x1="${e.x}" y1="${e.y}" x2="${box.side > 0 ? box.x - 1 : box.x + box.w + 1}" y2="${box.y + 6}" `
                     + `stroke="${e.c}" stroke-width="1"/>`;
      BOXES.push({kind: 'tyre label', panel: i, x: box.x, y: box.y, w: box.w, h: box.h, end: {x: e.x, y: e.y}, leader});
      s += `<text class="label" x="${box.anchorX}" y="${box.y + 10}" fill="${D.ink}" text-anchor="${box.side > 0 ? 'start' : 'end'}">${esc(box.text)}</text>`;
    }
    const last = seen[seen.length - 1];
    if (last && d.p < D.finish) s += car(xs(last.age) + 4, ys(last.time), d.color, `${d.name} · tyre age ${last.age}`);
  });
  svg.innerHTML = s;
  fitFrame(HH);
}

const median = a => { const v = [...a].sort((x, y) => x - y), m = v.length >> 1; return v.length % 2 ? v[m] : (v[m - 1] + v[m]) / 2; };
const teamOf = code => D.drivers.find(d => d.code === code);
function niceStep(span) { const raw = span / 5, p = 10 ** Math.floor(Math.log10(raw)); return [1, 2, 5, 10].map(m => m * p).find(v => v >= raw); }
function missing(text) { svg.innerHTML = `<text x="20" y="40" fill="${D.ink}" class="label">${esc(text)}</text>`; }

// ---- Layout helpers for the two event views: every callout is placed inside its panel and clear of other marks. ----
const BOXES = [], POINTS = [];   // Recorded so tests can check bounds and collisions at any width.
const hit = (a, b, pad) => a.x < b.x + b.w + pad && b.x < a.x + a.w + pad && a.y < b.y + b.h + pad && b.y < a.y + a.h + pad;
const within = (b, r) => b.x >= r.x0 && b.x + b.w <= r.x1 && b.y >= r.y0 && b.y + b.h <= r.y1;
function measure(text) {   // Real text width in the browser; a cautious estimate where there is no canvas.
  try { const c = measure.ctx || (measure.ctx = document.createElement('canvas').getContext('2d')); c.font = "700 12px 'Titillium Web', system-ui, sans-serif"; return c.measureText(text).width; }
  catch (e) { return text.length * 7.3; }
}
function place(variants, candidates, h, bounds, obstacles) {   // First variant and position that fits the panel without touching anything.
  for (const text of variants) {
    const w = measure(text) + 22;
    for (const c of candidates) { const box = {...c(w), w, h}; if (within(box, bounds) && !obstacles.some(o => hit(box, o, 2))) return {text, box, free: true}; }
  }
  // Nothing is free: shortest text, kept inside the panel where it touches the fewest marks.
  const text = variants[variants.length - 1], w = measure(text) + 22, hits = b => obstacles.filter(o => hit(b, o, 2)).length;
  const boxes = candidates.map(c => { const p = c(w); return {x: Math.min(Math.max(p.x, bounds.x0), bounds.x1 - w), y: Math.min(Math.max(p.y, bounds.y0), bounds.y1 - h), w, h}; });
  return {text, box: boxes.reduce((best, b) => hits(b) < hits(best) ? b : best)};
}
function wrapLines(text, maxWidth) {   // Breaks a sentence into lines no wider than maxWidth.
  const lines = []; let line = '';
  for (const word of text.split(' ')) { const next = line ? line + ' ' + word : word;
    if (line && measure(next) > maxWidth) { lines.push(line); line = word; } else line = next; }
  return lines.concat(line ? [line] : []);
}
function fitFrame(height) {   // Reset a reused iframe even when the next chart is shorter.
  svg.style.height = height + 'px';
  if (typeof window !== 'undefined' && window.frameElement) {
    window.frameElement.style.height = svg.style.height;
  }
}

// ---- The two event views are static: they show recorded times, so nothing moves between lap completions. ----
function phases(c, xs, top, bottom, labels, maxX) {   // Plain-English phases of one Virtual Safety Car, on seconds since it started.
  const e = c.ending_x, k = c.clear_x;
  let s = `<rect x="${xs(0)}" y="${top}" width="${xs(e) - xs(0)}" height="${bottom - top}" fill="${D.vscColor}" opacity=".18"/>`
        + `<rect x="${xs(e)}" y="${top}" width="${xs(k) - xs(e)}" height="${bottom - top}" fill="${D.vscColor}" opacity=".08"/>`;
  for (const [x, name, dy] of [[0, 'Starts', 4], [e, 'Ending', 16], [k, 'Racing again', 28]]) {   // Three lines, so narrow strips stay readable.
    s += `<line x1="${xs(x)}" x2="${xs(x)}" y1="${top}" y2="${bottom}" stroke="${D.vscColor}" stroke-dasharray="4 3"/>`;
    if (labels) { const flip = xs(x) + 3 + measure(name) > maxX;
      s += `<text class="axis" x="${flip ? xs(x) - 3 : xs(x) + 3}" y="${top - dy}" fill="${D.vscColor}" font-weight="700" text-anchor="${flip ? 'end' : 'start'}">${name}</text>`; }
  }
  return s;
}
function pill(box, text, fill, ink) {
  return `<rect x="${box.x}" y="${box.y}" width="${box.w}" height="${box.h}" rx="${box.h / 2}" fill="${fill}"/>`
       + `<text class="label" x="${box.x + box.w / 2}" y="${box.y + box.h / 2 + 4}" fill="${ink}" text-anchor="middle">${esc(text)}</text>`;
}

function gapToVsc(v) {   // Seconds between a pit visit and the nearest VSC it does not overlap, and which side it is on.
  let best = null;
  for (const e of D.events) {
    const before = e.start - v.exit, after = v.entry - e.clear;
    const gap = before > 0 ? before : after > 0 ? after : null;
    if (gap !== null && (best === null || gap < best.gap)) best = {gap, side: before > 0 ? 'before' : 'after'};
  }
  return best;
}
function badge(v) {   // How a pit visit relates to the Virtual Safety Car, in plain words with a colour and symbol; longest wording first.
  const g = gapToVsc(v), t = g ? g.gap.toFixed(3) : '', s1 = g ? g.gap.toFixed(1) : '', o = v.overlap.toFixed(1);
  if (v.overlap > 0) return {variants: [`✔ In the pit lane during it for ${o} s`, `✔ During it · ${o} s`], fill: '#e10600', ink: '#ffffff'};
  if (v.near && g) return g.side === 'before'
    ? {variants: [`⚠ Left the pits ${t} s before it started · too close to call`, `⚠ ${t} s before it started · too close to call`,
                  `⚠ ${t} s before · too close to call`, `⚠ ${t} s before it`], fill: D.vscColor, ink: '#15151e'}
    : {variants: [`⚠ Entered the pits ${t} s after it ended · too close to call`, `⚠ ${t} s after it ended · too close to call`,
                  `⚠ ${t} s after · too close to call`, `⚠ ${t} s after it`], fill: D.vscColor, ink: '#15151e'};
  if (v.whole && g) return g.side === 'before'
    ? {variants: [`Left the pits ${s1} s before it started`, `${s1} s before it started`, `${s1} s before`], fill: '#5a5a64', ink: '#ffffff'}
    : {variants: [`Entered the pits ${s1} s after it ended`, `${s1} s after it ended`, `${s1} s after`], fill: '#5a5a64', ink: '#ffffff'};
  return {variants: ['Not during it'], fill: '#5a5a64', ink: '#ffffff'};
}

function pitFrame() {   // One block per Virtual Safety Car on one shared clock: a row per pit stop near it, with what happened beside it.
  const W = svg.clientWidth || 900, ev = D.events;
  if (!ev.length || !D.pits.length) return missing('Needs the pit/VSC exploration files in docs/pit-vsc-exploration (merged in #14).');
  // Below 900 px the label goes under its row, so the timeline keeps the full width.
  const narrow = W < 900, M = {l: 8, r: 12}, labelW = 108, verdictW = narrow ? 0 : Math.round(Math.min(400, Math.max(280, W * .32))), colGap = narrow ? 0 : 20;
  const lo = -100, his = ev.map(e => e.clear_x + 40), hi = Math.max(...his);   // One scale for both, so a longer Virtual Safety Car looks longer.
  const ox = M.l + labelW, x1 = W - M.r - verdictW - colGap, unit = (x1 - ox) / (hi - lo), xs = v => ox + (v - lo) * unit;
  const vx = x1 + colGap, row = narrow ? 66 : 38, step = unit * 50 >= 60 ? 50 : 100, words = unit * step >= 100;
  const tick = v => v === 0 ? 'start' : words ? `${Math.abs(v)} s ${v < 0 ? 'before' : 'after'}` : `${v < 0 ? '−' : '+'}${Math.abs(v)} s`;
  let s = '', top0 = 0, bottom = 0;
  ev.forEach((c, j) => {
    const visits = D.pits.filter(v => v.exit - c.start >= lo && v.entry - c.start <= his[j]).sort((a, b) => a.entry - b.entry);
    const top = top0 + (narrow ? 60 : 44);
    bottom = top + row * Math.max(1, visits.length);
    const facts = `${Math.round(c.clear_x)} s from start to racing again · ${visits.length ? visits.length : 'no'} pit stop${visits.length === 1 ? '' : 's'} near it`;
    s += narrow ? `<text class="label" x="${M.l}" y="${top0 + 16}" fill="${D.ink}">${esc(c.label)}</text><text class="axis" x="${M.l}" y="${top0 + 32}" fill="${D.ink}">${facts}</text>`
                : `<text class="label" x="${M.l}" y="${top0 + 16}" fill="${D.ink}">${esc(c.label)}<tspan font-weight="400"> · ${facts}</tspan></text>`;
    s += phases(c, xs, top, bottom, false, x1);
    const tag = (x, text) => `<text class="axis" x="${x}" y="${top - 6}" fill="${D.vscColor}" font-weight="700">${text}</text>`;
    s += tag(xs(0) + 3, 'Virtual Safety Car');
    if (xs(c.ending_x) + 3 > xs(0) + 3 + measure('Virtual Safety Car') + 6 && xs(c.ending_x) + 3 + measure('ending') < x1) s += tag(xs(c.ending_x) + 3, 'ending');
    if (!narrow) s += `<text class="axis" x="${vx}" y="${top - 6}" fill="${D.ink}" font-weight="700">What happened</text>`;
    if (!visits.length) s += `<text class="axis" x="${ox + 8}" y="${top + row / 2 + 4}" fill="${D.ink}" font-style="italic">No pit stops near it</text>`;
    visits.forEach((v, i) => {
      const y = top + row * (i + .5) - (narrow ? 10 : 0), d = teamOf(v.driver), e0 = v.entry - c.start, e1 = v.exit - c.start, a = xs(e0), b = xs(e1), bd = badge(v);
      s += `<line x1="${ox}" x2="${narrow ? x1 : vx - 6}" y1="${y}" y2="${y}" stroke="${D.grid}"/>`
         + mark(M.l + 6, y - 4, d.color, d.dashed, d.name)
         + `<text class="label" x="${ox - 10}" y="${y}" fill="${D.ink}" text-anchor="end">${esc(d.name)}</text>`
         + `<text class="axis" x="${ox - 10}" y="${y + 13}" fill="${D.ink}" opacity=".75" text-anchor="end">lap ${v.entryLap}</text>`
         + `<rect x="${a}" y="${y - 6}" width="${Math.max(b - a, 3)}" height="12" rx="6" fill="${d.color}"><title>${esc(d.name)}, lap ${v.entryLap}: ${v.elapsed.toFixed(1)} s in the pit lane, from ${e0.toFixed(1)} s to ${e1.toFixed(1)} s on this Virtual Safety Car's clock (0 = when it started)</title></rect>`
         + `<rect x="${a - 4}" y="${y - 10}" width="${Math.max(b - a, 3) + 8}" height="20" rx="10" fill="none" stroke="${bd.fill}" stroke-width="2.5"/>`;
      const room = narrow ? W - M.l - M.r : verdictW, text = bd.variants.find(t => measure(t) + 22 <= room) || bd.variants[bd.variants.length - 1];
      const box = {x: narrow ? M.l : vx, y: narrow ? y + 20 : y - 11, w: Math.min(measure(text) + 22, room), h: 22};   // On a phone, under the lap number.
      BOXES.push({...box, kind: 'pit badge', panel: j, bounds: {x0: narrow ? M.l : vx, x1: narrow ? W - M.r : vx + verdictW, y0: top, y1: bottom}});
      s += pill(box, text, bd.fill, bd.ink);
    });
    for (let v = Math.ceil(lo / step) * step; v <= hi; v += step)
      s += `<line x1="${xs(v)}" x2="${xs(v)}" y1="${bottom}" y2="${bottom + 4}" stroke="${D.ink}" opacity=".5"/>`
         + `<text class="axis" x="${xs(v)}" y="${bottom + 16}" fill="${D.ink}" text-anchor="middle"${v === 0 ? ' font-weight="700"' : ''}>${tick(v)}</text>`;
    top0 = bottom + 40;
  });
  s += `<text class="axis" x="${(ox + x1) / 2}" y="${bottom + 34}" fill="${D.ink}" text-anchor="middle" font-weight="700">${W < 640 ? 'Seconds from its start' : 'Seconds before and after each Virtual Safety Car started'}</text>`;
  svg.innerHTML = s;
  fitFrame(bottom + 44);
}

function eventFrame() {   // Lap time, position and gap at each lap completion around each Virtual Safety Car; nothing is drawn between laps.
  const W = svg.clientWidth || 900, ev = D.events, n = D.drivers.length;
  if (!ev.length) return missing('Needs the pit/VSC exploration files in docs/pit-vsc-exploration (merged in #14).');
  const notes = ['Hollow dot = a lap that included a pit stop (these laps are left out of the lap-time row).',
                 'Amber ring = a lap a Virtual Safety Car affected. Each dot sits where its lap finished, so an affected lap can finish after it is over.',
                 ...ev.flatMap(e => e.notes)];
  const stacked = W < 900, cols = stacked ? 1 : ev.length, M = {l: 70, r: 20}, gap = 46, rowGap = 28, ph = 150, noteLines = notes.flatMap(t => wrapLines(t, W - M.l - 14)), noteH = 16 * noteLines.length + 12;
  const perRow = Math.max(1, Math.floor((W - M.l - 14) / LEGEND_STEP)), legendRows = Math.ceil(n / perRow), keyY = 14 + legendRows * 18, narrow = W < 640, head = keyY + (narrow ? 16 : 0) + 22;
  const pw = (W - M.l - M.r - gap * (cols - 1)) / cols, blockH = 56 + 3 * ph + 2 * rowGap + 56;
  const allPts = ev.flatMap(e => e.series.flatMap(q => q.points));
  const times = allPts.filter(p => p.time !== null).map(p => p.time), timeLo = Math.floor(Math.min(...times)) - 1, timeHi = Math.ceil(Math.max(...times)) + 1;
  const maxPos = Math.max(...allPts.map(p => p.pos)), maxGap = Math.ceil(Math.max(...allPts.map(p => p.gap)) / 10) * 10;
  const rows = [{title: 'Lap time (s)', f: p => p.time, skipPit: true, lo: timeLo, hi: timeHi, step: 5},
                {title: 'Race position (1 = leading)', f: p => p.pos, lo: 1, hi: maxPos, flip: true, step: maxPos <= 8 ? 1 : 2},
                {title: 'Seconds behind the first car', f: p => p.gap, lo: 0, hi: maxGap, flip: true, step: 10}];
  let s = legend(M.l + 6, 14, perRow);
  const keyText = D.normalLap === null ? ['no normal racing laps for this selection, so there is no reference line']
    : narrow ? ['dashed line = a typical normal racing lap', `≈ ${D.normalLap.toFixed(1)} s, median of all ${D.normalLaps} normal laps`]
             : [`dashed line = a typical normal racing lap ≈ ${D.normalLap.toFixed(1)} s (median of all ${D.normalLaps} normal laps)`];
  if (D.normalLap !== null) s += `<line x1="${M.l}" x2="${M.l + 24}" y1="${keyY - 4}" y2="${keyY - 4}" stroke="${D.ink}" stroke-dasharray="5 4"/>`;
  keyText.forEach((line, i) => { s += `<text class="axis" x="${M.l + (D.normalLap === null ? 0 : 30)}" y="${keyY + 16 * i}" fill="${D.ink}" font-weight="700">${esc(line)}</text>`; });
  ev.forEach((e, j) => {
    const top0 = head + (stacked ? j * blockH : 0), ox = M.l + (stacked ? 0 : j * (pw + gap)), xv = e.series.flatMap(q => q.points.map(p => p.x));
    const xlo = Math.min(...xv) - 12, xhi = Math.max(...xv) + 12, xs = v => ox + (v - xlo) / (xhi - xlo) * pw;
    s += `<text class="label" x="${ox}" y="${top0 + 12}" fill="${D.ink}">${esc(e.label)}: laps ${e.before} to ${e.after}</text>`;
    rows.forEach((rw, ri) => {
      const top = top0 + 56 + ri * (ph + rowGap), bottom = top + ph, bounds = {x0: ox, x1: ox + pw, y0: top, y1: bottom};
      const ys = v => rw.flip ? top + (v - rw.lo) / (rw.hi - rw.lo) * ph : bottom - (v - rw.lo) / (rw.hi - rw.lo) * ph;
      if (j === 0 || stacked) s += `<text class="axis" x="14" y="${(top + bottom) / 2}" fill="${D.ink}" font-weight="700" transform="rotate(-90 14 ${(top + bottom) / 2})" text-anchor="middle">${rw.title}</text>`;
      s += phases(e, xs, top, bottom, ri === 0, ox + pw);
      for (let v = ri === 0 ? Math.ceil(rw.lo / rw.step) * rw.step : rw.lo; v <= rw.hi; v += rw.step)
        s += `<line x1="${ox}" x2="${ox + pw}" y1="${ys(v)}" y2="${ys(v)}" stroke="${D.grid}"/><text class="axis" x="${ox - 6}" y="${ys(v) + 4}" fill="${D.ink}" text-anchor="end">${v}</text>`;
      if (ri === 2) { const xstep = niceStep(xhi - xlo);
        for (let v = Math.ceil(xlo / xstep) * xstep; v <= xhi; v += xstep) s += `<text class="axis" x="${xs(v)}" y="${bottom + 16}" fill="${D.ink}" text-anchor="middle">${v}</text>`;
        s += `<text class="axis" x="${ox + pw / 2}" y="${bottom + 32}" fill="${D.ink}" text-anchor="middle" font-weight="700">${clockTitle(W)}</text>`; }
      if (ri === 0 && D.normalLap !== null)
        s += `<line x1="${ox}" x2="${ox + pw}" y1="${ys(D.normalLap)}" y2="${ys(D.normalLap)}" stroke="${D.ink}" stroke-dasharray="5 4" opacity=".55"/>`;
      const drawn = [];
      e.series.forEach((q, qi) => {
        const d = D.drivers[qi];
        for (const p of q.points.filter(p => !(rw.skipPit && p.time === null))) {
          const x = xs(p.x), y = ys(rw.f(p));
          drawn.push({...p, code: q.code, name: q.name, x, y});
          if (ri === 0) POINTS.push({panel: j, x, y, code: q.code, lap: p.lap});
          s += mark(x, y, d.color, d.dashed,
            `${q.name}, lap ${p.lap}${p.pit ? ' (included a pit stop)' : ''}${p.vscLap ? ' (affected by the Virtual Safety Car)' : ''}: ` + (ri === 0 ? `${p.time.toFixed(3)} s` : ri === 1 ? `position ${p.pos}` : `${p.gap.toFixed(3)} s behind the first car to finish that lap`),
            p.pit && ri > 0, p.vscLap);
        }
      });
      if (ri === 0) {   // The slowest lap shown, called out in whatever free space the panel has.
        const slow = drawn.slice().sort((a, b) => b.time - a.time)[0];
        if (slow) {
          const marks = drawn.filter(p => p !== slow).map(p => ({x: p.x - 6, y: p.y - 6, w: 12, h: 12})), ring = {x: slow.x - 11, y: slow.y - 11, w: 22, h: 22};
          const at = place([`slowest: ${slow.name}, lap ${slow.lap} · ${slow.time.toFixed(1)} s`, `slowest: ${slow.name} · ${slow.time.toFixed(1)} s`],
            [w => ({x: slow.x + 14, y: slow.y - 11}), w => ({x: slow.x - 14 - w, y: slow.y - 11}), w => ({x: slow.x + 14, y: slow.y + 14}), w => ({x: slow.x - 14 - w, y: slow.y + 14}),
             w => ({x: slow.x + 14, y: slow.y - 36}), w => ({x: slow.x - 14 - w, y: slow.y - 36}),
             w => ({x: Math.min(Math.max(slow.x - w / 2, ox + 2), ox + pw - 2 - w), y: slow.y + 18}), w => ({x: Math.min(Math.max(slow.x - w / 2, ox + 2), ox + pw - 2 - w), y: slow.y - 40})],
            22, bounds, [ring, ...marks]);
          let leader = '';
          if (!at.free) {   // Crowded round the dot: the nearest free spot in the panel, joined to the dot by a line.
            let best = null;
            for (let y = bounds.y0; y + at.box.h <= bounds.y1; y += 4) for (let x = bounds.x0; x + at.box.w <= bounds.x1; x += 4) {
              const b = {x, y, w: at.box.w, h: at.box.h};
              if ([ring, ...marks].some(o => hit(b, o, 2))) continue;
              const dx = Math.max(b.x - slow.x, 0, slow.x - b.x - b.w), dy = Math.max(b.y - slow.y, 0, slow.y - b.y - b.h), far = dx * dx + dy * dy;
              if (!best || far < best.far) best = {...b, far};
            }
            if (best) { at.box = {x: best.x, y: best.y, w: best.w, h: best.h};
              const tx = Math.min(Math.max(slow.x, best.x), best.x + best.w), ty = Math.min(Math.max(slow.y, best.y), best.y + best.h);
              leader = `<line x1="${slow.x}" y1="${slow.y}" x2="${tx}" y2="${ty}" stroke="${D.vscColor}" stroke-width="1.5"/>`; }
          }
          BOXES.push({...at.box, kind: 'slowest-lap callout', panel: j, bounds, anchor: {code: slow.code, lap: slow.lap}});
          s += leader + `<circle cx="${slow.x}" cy="${slow.y}" r="11" fill="none" stroke="${D.vscColor}" stroke-width="2.5"/>` + pill(at.box, at.text, D.vscColor, '#15151e');
        }
      }
    });
  });
  const height = head + (stacked ? ev.length * blockH : blockH) + noteH;
  noteLines.forEach((text, i) => { s += `<text class="axis" x="${M.l}" y="${height - noteH + 16 + 16 * i}" fill="${D.ink}">${esc(text)}</text>`; });
  svg.innerHTML = s;
  fitFrame(height);
}

// The event view's clock. The long title runs past a phone-width panel.
const clockTitle = w => w < 640 ? 'Seconds since the Virtual Safety Car started' : 'Seconds since this Virtual Safety Car started (0 = the moment it started)';
let currentTime = D.t0;
function frame(t) {
  currentTime = t;
  BOXES.length = 0; POINTS.length = 0;   // Only what this frame drew, not earlier draws.
  if (KIND === 'pitclock') return pitFrame();
  if (KIND === 'event') return eventFrame();
  if (KIND === 'pace') return paceFrame(Math.min(1, 3 * (t - D.t0) / (D.t1 - D.t0)));
  if (KIND === 'tyres') return tyreFrame(t);
  lapFrame(t);
}

let start = null;
const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
function tick(now) {
  if (start === null) start = now;
  const k = Math.min(1, Math.max(0, (now - start - 400) / D.duration));
  frame(D.t0 + k * (D.t1 - D.t0));
  if (k < 1) requestAnimationFrame(tick);
}
const STATIC = KIND === 'pitclock' || KIND === 'event';  // Recorded times, so nothing animates between them.
function play() { start = null; reduced || STATIC ? frame(D.t1) : requestAnimationFrame(tick); }
document.getElementById('replay').onclick = play;
addEventListener('resize', () => frame(currentTime));
if (document.fonts) document.fonts.ready.then(() => { measure.ctx = null; frame(currentTime); });   // Re-measure labels in the loaded font.
fitFrame(H);
play();
</script></body></html>'''
