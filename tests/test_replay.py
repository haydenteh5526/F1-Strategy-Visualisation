"""Check the data each replay car drives on, and what the replay actually draws."""
from pathlib import Path
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'app'))
import charts  # noqa: E402
import replay  # noqa: E402


class ReplayDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.laps = charts.load_data(ROOT/'data/processed/austria-2026')['laps']
        cls.data = replay.race_data(cls.laps, 'dark')

    def test_every_lap_follows_on_from_the_last(self):
        self.assertEqual(len(self.data['drivers']), 6)
        for driver in self.data['drivers']:
            laps = driver['laps']
            self.assertEqual([lap['lap'] for lap in laps], list(range(1, 72)), driver['code'])
            self.assertTrue(all(lap['end'] > lap['start'] for lap in laps), driver['code'])
            self.assertTrue(all(b['start'] == a['end'] for a, b in zip(laps, laps[1:])), driver['code'])

    def test_finishing_positions_match_the_prepared_laps(self):
        final = self.laps.loc[self.laps.LapNumber.eq(71)].set_index('Driver').Position
        for driver in self.data['drivers']:
            self.assertEqual(driver['laps'][-1]['pos'], final[driver['code']])

    def test_race_clock_and_vsc_bands(self):
        self.assertEqual(self.data['vsc'], [[23, 26], [51, 53]])
        self.assertLess(self.data['t0'], self.data['t1'])
        self.assertIn('LAP ${leaderLap}', replay.html(self.laps, 'positions', 'dark', 420))


NODE = r"""
const vm = require('vm'); let src = '';
process.stdin.on('data', chunk => src += chunk).on('end', () => {
  const svg = {clientWidth: Number(process.env.WIDTH || 1240), innerHTML: '', style: {}};
  const holder = {style: {}};
  const frameElement = {style: {height: '1500px'}, closest: () => holder};
  const eventHandlers = {};
  const context = vm.createContext({document: {getElementById: id => id === 'chart' ? svg : {classList: {}}}, console,
                                    svg, eventHandlers, window: {frameElement},
                                    matchMedia: () => ({matches: process.env.REDUCED_MOTION !== '0'}),
                                    requestAnimationFrame: () => {}, addEventListener: (name, handler) => eventHandlers[name] = handler});
  vm.runInContext(src, context);  // Reduced motion, so this draws the finished race.
  const [mode, arg] = [process.argv[1], process.argv[2]];
  if (mode === 'eval') return process.stdout.write(JSON.stringify(vm.runInContext(arg, context)));
  if (mode !== 'end') vm.runInContext(`frame(${mode})`, context);  // Redraw at a session time.
  process.stdout.write(svg.innerHTML);
});
"""


def run_node(page: str, *args: str, width: int = 1240, reduced_motion: bool = True) -> str:
    script = re.search(r'<script>(.*)</script>', page, re.S).group(1)
    return subprocess.run(['node', '-e', NODE, *args], input=script, capture_output=True, text=True,
                          encoding='utf-8', check=True,
                          env={**os.environ, 'WIDTH': str(width), 'REDUCED_MOTION': '1' if reduced_motion else '0'}).stdout


def render(page: str, at: float | None = None, width: int = 1240) -> str:
    """Run the replay's own drawing script and return the SVG, at the end of the race or at a session time (seconds)."""
    return run_node(page, 'end' if at is None else str(at), width=width)


def evaluate(page: str, expression: str, width: int = 1240):
    """Evaluate a JavaScript expression inside the replay's own script and return its JSON value."""
    return json.loads(run_node(page, 'eval', expression, width=width))


@unittest.skipUnless(shutil.which('node'), 'needs Node.js to run the replay script')
class ReplayRenderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.laps = charts.load_data(ROOT/'data/processed/austria-2026')['laps']
        cls.page = lambda self, kind, height=480: replay.html(self.laps, kind, 'dark', height)

    def test_a_redraw_keeps_only_the_boxes_and_points_it_drew(self):
        for kind, height, hook in (('pitclock', 488, 'BOXES'), ('event', 800, 'BOXES'), ('event', 800, 'POINTS')):
            with self.subTest(kind=kind, hook=hook):
                page = self.page(kind, height)
                once = evaluate(page, f'{hook}.length')
                self.assertGreater(once, 0)
                self.assertEqual(evaluate(page, f'(frame(D.t1), frame(D.t1), {hook}.length)'), once)   # As after a resize.

    def test_node_round_trips_unicode_independently_of_system_encoding(self):
        text = '\u2714 VSC \u00b7 \u26a0 boundary'
        page = '<script>document.getElementById("chart").innerHTML = ' + json.dumps(text, ensure_ascii=False) + ';</script>'
        self.assertEqual(run_node(page, 'end'), text)

    def test_resize_redraws_animated_views_at_the_current_race_time(self):
        for kind in ['timeline', 'pace', 'tyres', 'positions']:
            for fraction in [.4, 1]:
                with self.subTest(kind=kind, fraction=fraction):
                    expression = '''(() => {
                      const t = D.t0 + FRACTION * (D.t1 - D.t0);
                      frame(t); const before = svg.innerHTML;
                      svg.clientWidth = 700; eventHandlers.resize(); const after = svg.innerHTML;
                      const keptTime = currentTime === t;
                      frame(t);
                      return {changed: before !== after, matches: after === svg.innerHTML, keptTime};
                    })()'''.replace('FRACTION', str(fraction))
                    result = json.loads(run_node(self.page(kind, 650), 'eval', expression,
                                                 width=1240, reduced_motion=False))
                    self.assertEqual(result, {'changed': True, 'matches': True, 'keptTime': True})

    def test_event_view_draws_the_affected_laps_and_both_windows(self):
        drawn = render(self.page('event', 800))
        self.assertIn('Hadjar, lap 25 (affected by the Virtual Safety Car): 100.460 s', drawn)
        self.assertNotIn('Hadjar, lap 1: ', drawn)
        for title in ['First Virtual Safety Car: laps 23 to 27', 'Second Virtual Safety Car: laps 51 to 54', 'Starts', 'Ending',
                      'Racing again', 'Hamilton has no affected lap-time dot in the first Virtual Safety Car']:
            self.assertIn(title, drawn)

    def test_event_view_places_laps_on_the_session_clock_only(self):
        events = evaluate(self.page('event', 800), 'D.events')
        for event in events:
            for series in event['series']:
                self.assertTrue(all(event['before'] <= p['lap'] <= event['after'] for p in series['points']))
        first = events[0]['series'][0]['points'][0]
        row = self.laps[(self.laps.Driver == events[0]['series'][0]['code']) & (self.laps.LapNumber == first['lap'])].iloc[0]
        self.assertAlmostEqual(first['x'], row.TimeSeconds - events[0]['start'], places=3)

    def test_pit_clock_separates_overlap_from_flagged_laps(self):
        drawn = render(self.page('pitclock'))
        self.assertIn('Hamilton, lap 25: 21.2 s in the pit lane', drawn)
        self.assertIn('>✔ In the pit lane during it for 21.2 s<', drawn)
        self.assertEqual(drawn.count('0.132 s before'), 1)
        self.assertEqual(drawn.count('too close to call'), 1)
        self.assertEqual(drawn.count('49.0 s before it started'), 1)
        self.assertEqual(re.findall(r'(\d+) pit stops? near it', drawn), ['2', '1'])   # Each heading counts the stops near it.
        self.assertNotIn('pit-lane visits across the race', drawn)   # The whole-race strip is gone; Chart 1 shows every stop.

    def test_pit_clock_gives_a_row_and_a_verdict_to_each_stop_near_it(self):
        drawn = render(self.page('pitclock'))
        labels = re.findall(r'text-anchor="end">([A-Za-z]+)</text>', drawn)
        self.assertEqual(labels, ['Antonelli', 'Hamilton', 'Antonelli'])   # First, then second Virtual Safety Car.
        self.assertEqual(re.findall(r'text-anchor="end">lap (\d+)</text>', drawn), ['24', '25', '51'])
        self.assertEqual(drawn.count('>What happened<'), 2)
        boxes = evaluate(self.page('pitclock'), 'BOXES')
        self.assertEqual(len({b['x'] for b in boxes}), 1)   # Every verdict in one column, never hunting round the bar.
        red_bull = render(replay.html(self.laps.loc[self.laps.Team.eq('Red Bull Racing')], 'pitclock', 'dark', 480))
        self.assertEqual(red_bull.count('No pit stops near it'), 2)

    def test_pit_clock_puts_both_virtual_safety_cars_on_one_scale(self):
        events = evaluate(self.page('pitclock'), 'D.events')
        drawn = render(self.page('pitclock'))
        bands = re.findall(r'<rect x="([\d.]+)" y="[\d.]+" width="([\d.]+)" height="[\d.]+" fill="#eda100" opacity=".18"/>', drawn)
        self.assertEqual(len(bands), 2)
        (x0, w0), (x1, w1) = [(float(x), float(w)) for x, w in bands]
        self.assertAlmostEqual(x0, x1, places=3)   # Both start at the same point...
        self.assertAlmostEqual(w0/w1, events[0]['ending_x']/events[1]['ending_x'], places=3)   # ...and are as long as they really were.
        self.assertIn('>start<', drawn)

    def test_drawn_text_spells_out_names_and_never_says_vsc(self):
        for kind, height in [('timeline', 400), ('pace', 400), ('tyres', 650), ('pitclock', 480), ('event', 800), ('positions', 420)]:
            with self.subTest(kind=kind):
                text = ' '.join(re.findall(r'>([^<>]+)<', render(self.page(kind, height))))
                self.assertNotIn('VSC', text)
                if kind in ('timeline', 'pace', 'positions', 'event'):
                    for name in charts.NAMES.values():
                        self.assertIn(name, text)

    def test_positions_change_only_when_a_lap_is_completed(self):
        page = self.page('positions', 420)
        for driver_index, driver in enumerate(self.laps.Driver.unique()):
            recorded = self.laps[self.laps.Driver == driver].set_index('LapNumber').Position
            order = evaluate(page, 'D.drivers.map(d => d.code)')
            i = order.index(driver)
            for lap in [10, 24, 51]:
                held = evaluate(page, f'[{lap}.01, {lap}.5, {lap}.99].map(p => posAt(D.drivers[{i}], p))')
                self.assertEqual(held, [int(recorded[lap])]*3, (driver, lap))

    def test_event_view_marks_a_normal_lap_and_the_slowest_lap(self):
        for width in (356, 1240):
            drawn = render(self.page('event', 800), width=width)
            self.assertEqual(drawn.count('>Typical lap · 71.8 s<'), 2)
            self.assertIn('>Hadjar, lap 25 · 100.5 s<', drawn)
            self.assertIn('>Leclerc, lap 52 · 82.0 s<', drawn)

    def test_clock_views_use_short_labels_at_phone_width(self):
        # A 420 px window leaves a 356 px chart; the long axis title and one-line key ran past its edge.
        for width in (356, 1240):
            event = render(self.page('event'), width=width)
            self.assertEqual(event.count('>Seconds from Virtual Safety Car start<'), 2)
            self.assertEqual(event.count('>Typical lap · 71.8 s<'), 2)
        narrow, wide = render(self.page('pitclock', 700), width=356), render(self.page('pitclock', 700), width=1240)
        self.assertIn('>Seconds from its start<', narrow)
        self.assertIn('>Seconds before and after each Virtual Safety Car started<', wide)
        self.assertIn('>100 s before<', wide)
        self.assertIn('>−100 s<', narrow)

    def test_event_views_are_static_and_say_so(self):
        for kind in ['pitclock', 'event', 'event-position', 'event-gap']:
            page = self.page(kind, 800)
            self.assertTrue(evaluate(page, 'STATIC'))
            self.assertIn('<body class="panels">', page)         # Panels hide the replay button.
            self.assertNotIn('<use href="#car"', render(page))    # No cars, no cursor.

    def test_pit_stop_laps_are_hollow_in_the_position_and_gap_views(self):
        pit_laps = sum(len(self.laps[self.laps.LapNumber.between(c['before'], c['after']) & (self.laps.IsPitInLap | self.laps.IsPitOutLap)])
                       for c in replay.vsc_clock())
        for kind in ('event-position', 'event-gap'):
            drawn = render(self.page(kind))
            self.assertEqual(len(re.findall(r'fill="#15151e" stroke="#[0-9a-f]{6}" stroke-width="2"', drawn)), pit_laps)

    def test_event_comparison_draws_only_the_selected_metric_for_both_periods(self):
        for kind, metric, axis in [('event', 'time', 'Lap time (s)'), ('event-position', 'pos', 'Race position (1 = leading)'),
                                    ('event-gap', 'gap', 'Seconds behind the first car')]:
            with self.subTest(kind=kind):
                drawn = render(self.page(kind))
                panels = re.findall(r'class="event-panel" data-period="(\d)" data-metric="(\w+)"', drawn)
                self.assertEqual(panels, [('1', metric), ('2', metric)])
                self.assertIn(f'>{axis}<', drawn)
                self.assertEqual('data-reference="typical-lap"' in drawn, metric == 'time')

    def test_every_drawn_event_value_matches_the_prepared_laps(self):
        events = evaluate(self.page('event', 800), 'D.events')
        indexed = self.laps.set_index(['Driver', 'LapNumber'])
        checked = 0
        for event in events:
            for series in event['series']:
                for point in series['points']:
                    row = indexed.loc[(series['code'], point['lap'])]
                    self.assertAlmostEqual(point['x'], row.TimeSeconds - event['start'], places=3)
                    self.assertEqual(point['pos'], int(row.Position))
                    self.assertAlmostEqual(point['gap'], row.GapToEarliestLapCompletionSeconds, places=3)
                    if point['time'] is not None:
                        self.assertAlmostEqual(point['time'], row.LapTimeSeconds, places=3)
                    self.assertEqual(point['pit'], bool(row.IsPitInLap or row.IsPitOutLap))
                    checked += 1
        self.assertEqual(checked, 6*(5+4))   # Six drivers, laps 23 to 27 and 51 to 54.

    def test_every_drawn_pit_span_matches_the_prepared_visits(self):
        spans = evaluate(self.page('pitclock'), 'D.pits')
        visits = pd.read_csv(ROOT/'data/processed/austria-2026/pit_visits.csv').set_index(['Driver', 'EntryLap'])
        self.assertEqual(len(spans), 14)
        for span in spans:
            row = visits.loc[(span['driver'], span['entryLap'])]
            self.assertAlmostEqual(span['entry'], row.EntrySeconds, places=3)
            self.assertAlmostEqual(span['exit'], row.ExitSeconds, places=3)
            self.assertAlmostEqual(span['elapsed'], row.PitLaneElapsedSeconds, places=3)

    @unittest.skipUnless((ROOT/'data/raw/austria-2026/track_status.csv').exists(), 'needs the raw track-status file')
    def test_vsc_phases_match_the_raw_track_status(self):
        raw = pd.read_csv(ROOT/'data/raw/austria-2026/track_status.csv')
        raw['S'] = pd.to_timedelta(raw.Time).dt.total_seconds()
        starts, endings = raw[raw.Message == 'VSCDeployed'].S.tolist(), raw[raw.Message == 'VSCEnding'].S.tolist()
        clears = [raw[(raw.Message == 'AllClear') & (raw.S > t)].S.iloc[0] for t in endings]
        for drawn, start, ending, clear in zip(evaluate(self.page('event', 800), 'D.events'), starts, endings, clears):
            self.assertAlmostEqual(drawn['start'], start, places=3)
            self.assertAlmostEqual(drawn['ending'], ending, places=3)
            self.assertAlmostEqual(drawn['clear'], clear, places=3)

    def test_the_normal_lap_line_is_the_median_of_all_normal_racing_laps(self):
        normal = evaluate(self.page('event', 800), 'D.normalLap')
        self.assertAlmostEqual(normal, self.laps[self.laps.EligibleForPace].LapTimeSeconds.median(), places=6)

    def test_callouts_stay_inside_their_panels_and_clear_of_each_other(self):
        for width in [420, 700, 1000, 1240]:
            for kind, expected in [('pitclock', 3), ('event', 2)]:
                with self.subTest(width=width, kind=kind):
                    page = self.page(kind, 800)
                    boxes = evaluate(page, 'BOXES', width=width)
                    self.assertEqual(len(boxes), expected)
                    for box in boxes:
                        b = box['bounds']
                        self.assertGreaterEqual(box['x'], b['x0']); self.assertLessEqual(box['x'] + box['w'], b['x1'] + 1e-6)
                        self.assertGreaterEqual(box['y'], b['y0']); self.assertLessEqual(box['y'] + box['h'], b['y1'] + 1e-6)
                    for i, a in enumerate(boxes):
                        for c in boxes[i + 1:]:
                            if a['panel'] == c['panel']:
                                apart = (a['x'] + a['w'] <= c['x'] or c['x'] + c['w'] <= a['x'] or a['y'] + a['h'] <= c['y'] or c['y'] + c['h'] <= a['y'])
                                self.assertTrue(apart, (a, c))
                    if kind == 'event' and width >= 700:   # No callout covers another lap's dot.
                        points = evaluate(page, 'POINTS', width=width)
                        for box in boxes:
                            for p in points:
                                if p['panel'] == box['panel'] and (p['code'], p['lap']) != (box['anchor']['code'], box['anchor']['lap']):
                                    covered = box['x'] - 3 <= p['x'] <= box['x'] + box['w'] + 3 and box['y'] - 3 <= p['y'] <= box['y'] + box['h'] + 3
                                    self.assertFalse(covered, (box, p))

    def test_panels_stack_and_the_frame_grows_on_a_narrow_screen(self):
        for kind in ['pitclock', 'event']:
            heights = {w: float(evaluate(self.page(kind, 800), 'svg.style.height', width=w).strip('"').replace('px', '')) for w in (420, 700, 1240)}
            self.assertGreater(heights[700], heights[1240], kind)
            self.assertGreater(heights[420], heights[1240], kind)

    def test_chart_resizes_a_reused_iframe_without_leaving_a_height_on_the_page(self):
        for kind, height in [('event', 800), ('positions', 420)]:
            with self.subTest(kind=kind):
                result = evaluate(self.page(kind, height), """({
                    svgHeight: svg.style.height,
                    frameHeight: window.frameElement.style.height,
                    holderStyle: window.frameElement.closest().style
                })""")
                self.assertEqual(result['frameHeight'], result['svgHeight'])
                self.assertLess(int(result['frameHeight'].removesuffix('px')), 1500)
                self.assertEqual(result['holderStyle'], {})

    def test_no_reference_line_when_there_are_no_normal_racing_laps(self):
        none_eligible = self.laps.assign(EligibleForPace=False)
        drawn = render(replay.html(none_eligible, 'event', 'dark', 800))
        self.assertIn('no normal racing laps for this selection', drawn)
        self.assertNotIn('data-reference="typical-lap"', drawn)
        self.assertIsNone(evaluate(replay.html(none_eligible, 'event', 'dark', 800), 'D.normalLap'))

    def test_affected_lap_rings_are_only_drawn_in_the_lap_time_view(self):
        drawn = render(self.page('event', 800))
        events = evaluate(self.page('event', 800), 'D.events')
        points = [p for e in events for s in e['series'] for p in s['points']]
        affected = [p for p in points if p['vscLap']]
        self.assertEqual(len(affected), 25)
        # Lap time leaves pit laps out; the position and gap views keep every lap.
        self.assertEqual(drawn.count('class="affected"'), sum(p['time'] is not None for p in affected))
        for kind in ('event-position', 'event-gap'):
            drawn = render(self.page(kind))
            self.assertNotIn('class="affected"', drawn)
            self.assertEqual(drawn.count('(affected by the Virtual Safety Car)'), len(affected))

    def test_pace_view_shows_sample_counts_and_teammate_shapes(self):
        drawn = render(self.page('pace', 400))
        counts = self.laps[self.laps.EligibleForPace].groupby('Driver').size()
        for driver, n in counts.items():
            self.assertIn(f'from {n} laps', drawn)
        # Each team's second driver is a triangle, both beside the driver name and as the typical-lap mark.
        self.assertEqual(len(re.findall(r'Z" fill="#[0-9a-f]{6}" stroke=', drawn)), 6)

    def test_tyre_age_view_has_one_point_per_normal_lap_and_joins_only_consecutive_ages(self):
        drawn = render(self.page('tyres', 650))
        self.assertEqual(drawn.count('tyre age'), int(self.laps.EligibleForPace.sum()))
        runs = gaps = 0
        for _, stint in self.laps.loc[self.laps.EligibleForPace].sort_values('LapNumber').groupby(['Driver', 'Stint']):
            ages = stint.TyreLife.tolist()
            breaks = [i for i in range(1, len(ages)) if ages[i] != ages[i-1]+1]
            edges = [0, *breaks, len(ages)]
            runs += sum(b-a > 1 for a, b in zip(edges, edges[1:]))   # A line needs two laps next to each other.
            gaps += len(breaks)
        self.assertEqual(drawn.count('<polyline class="stint"'), runs)
        # The solid or dashed line never crosses a left-out lap; a dotted line does, one per gap.
        self.assertGreater(gaps, 0)
        groups = re.findall(r'<g class="gap">(.*?)</g>', drawn)
        self.assertEqual(len(groups), gaps)
        for group in groups:   # A dotted line, and an invisible wider line on top so the hover text is easy to reach.
            self.assertRegex(group, r'<line [^>]*stroke-dasharray="1 4"')
            self.assertRegex(group, r'<line class="hover" [^>]*stroke="transparent" stroke-width="8"')

    def test_each_tyre_age_gap_says_which_laps_were_left_out_and_why(self):
        titles = re.findall(r'<g class="gap"><title>([^<]*)</title>', render(self.page('tyres', 650)))
        self.assertTrue(titles)
        for title in titles:
            self.assertRegex(title, r'^[A-Z][a-z]+: laps? \d+(–\d+)? left out \(')
        reasons = ' '.join(titles)
        for why in ('Virtual Safety Car', 'yellow flag', 'lap time deleted'):   # 21, 4 and 6 of the laps left out mid-stint.
            self.assertIn(why, reasons)
        self.assertNotIn('pit stop', reasons)   # A pit stop starts a new stint, so it never leaves a gap inside one.
        self.assertIn('Verstappen: laps 24–26 left out (yellow flag, Virtual Safety Car)', titles)
        self.assertIn('Verstappen: lap 11 left out (lap time deleted)', titles)

    def test_tyre_age_key_explains_the_three_line_styles_inside_the_drawing(self):
        for width in [356, 1240]:
            with self.subTest(width=width):
                page = self.page('tyres', 650)
                drawn = render(page, width=width)
                self.assertEqual(drawn.count('<line class="key"'), 3)
                for words in ('first set of a tyre', 'second set of the same tyre', 'laps left out'):
                    self.assertIn(words, drawn)
                key = [b for b in evaluate(page, 'BOXES', width=width) if b['kind'] == 'tyre key']
                height = float(evaluate(page, 'svg.style.height', width=width).strip('"').replace('px', ''))
                for i, a in enumerate(key):
                    self.assertTrue(0 <= a['x'] and a['x'] + a['w'] <= width and a['y'] + a['h'] <= height, a)
                    for b in key[i+1:]:
                        self.assertFalse(a['x'] < b['x'] + b['w'] and b['x'] < a['x'] + a['w'] and a['y'] < b['y'] + b['h'] and b['y'] < a['y'] + a['h'], (a, b))

    def test_tyre_age_view_dashes_a_second_set_of_the_same_tyre(self):
        drawn = render(self.page('tyres', 650))
        first = self.laps.drop_duplicates(['Driver', 'Stint'])
        repeats = first.duplicated(['Driver', 'Compound']).sum()   # Stints on a tyre the driver had already used.
        self.assertGreater(repeats, 0)
        self.assertEqual(drawn.count('(2nd set)') + drawn.count('(3rd set)'), repeats)
        self.assertIn('stroke-dasharray="5 3"', drawn)

    def test_tyre_age_labels_never_overlap_each_other_or_cover_a_dot(self):
        stints = len(self.laps.loc[self.laps.EligibleForPace].drop_duplicates(['Driver', 'Stint']))
        for width in [356, 1000, 1240]:
            with self.subTest(width=width):
                page = self.page('tyres', 650)
                boxes = [b for b in evaluate(page, 'BOXES', width=width) if b['kind'] == 'tyre label']
                self.assertEqual(len(boxes), stints)
                for i, a in enumerate(boxes):
                    for b in boxes[i+1:]:
                        apart = a['x'] + a['w'] <= b['x'] or b['x'] + b['w'] <= a['x'] or a['y'] + a['h'] <= b['y'] or b['y'] + b['h'] <= a['y']
                        self.assertTrue(apart, (a, b))
                dots = [(float(x), float(y)) for x, y in re.findall(r'<circle cx="([\d.]+)" cy="([\d.]+)" r="3.2"', render(page, width=width))]
                for a in boxes:
                    covered = [d for d in dots if a['x'] - 3.2 < d[0] < a['x'] + a['w'] + 3.2 and a['y'] - 3.2 < d[1] < a['y'] + a['h'] + 3.2]
                    self.assertEqual(covered, [], a)

    def test_a_tyre_age_label_away_from_its_line_points_back_to_it(self):
        for width in [356, 1240]:
            with self.subTest(width=width):
                page = self.page('tyres', 650)
                drawn = render(page, width=width)
                boxes = [b for b in evaluate(page, 'BOXES', width=width) if b['kind'] == 'tyre label']
                leaders = re.findall(r'<line class="leader" x1="([\d.]+)" y1="([\d.]+)"', drawn)
                self.assertEqual(len(leaders), sum(b['leader'] for b in boxes))
                starts = {(round(float(x), 1), round(float(y), 1)) for x, y in leaders}
                for b in boxes:
                    if b['leader']:   # The pointer starts at the last dot of the label's own line.
                        self.assertIn((round(b['end']['x'], 1), round(b['end']['y'], 1)), starts)
                    else:   # Otherwise the label sits level with that dot.
                        self.assertLessEqual(abs(b['y'] + 7 - b['end']['y']), 2)

    def test_every_replay_draws(self):
        for kind, height in [('timeline', 400), ('pace', 400), ('tyres', 650), ('pitclock', 480), ('event', 800), ('positions', 420)]:
            with self.subTest(kind):
                self.assertIn('<text', render(self.page(kind, height)))


if __name__ == '__main__':
    unittest.main()
