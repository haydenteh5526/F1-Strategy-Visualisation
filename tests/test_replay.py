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

    def test_event_view_shows_one_virtual_safety_car_at_a_time(self):
        first = render(self.page('event', 800))
        self.assertIn('Hadjar, lap 25 (affected by the Virtual Safety Car): 100.460 s', first)
        self.assertNotIn('Hadjar, lap 1: ', first)
        for text in ['First Virtual Safety Car: laps 23 to 27', '>Lap<', 'No lap-time dot for Hamilton on the shaded laps']:
            self.assertIn(text, first)
        self.assertNotIn('Second Virtual Safety Car', first)
        second = render(replay.html(self.laps, 'event', 'dark', 800, {'event': 1}))
        self.assertIn('Second Virtual Safety Car: laps 51 to 54', second)
        self.assertNotIn('First Virtual Safety Car', second)

    def test_event_view_adds_position_and_gap_rows_only_when_asked(self):
        short = render(self.page('event', 800))
        full = render(replay.html(self.laps, 'event', 'dark', 900, {'rows': 3}))
        for title in ['Race position (1 = leading)', 'Gap to the leader (s)']:
            self.assertNotIn(title, short)
            self.assertIn(title, full)
        self.assertIn('Lap time (s)', short)

    def test_event_view_shades_whole_laps_without_rings_or_hollow_dots(self):
        drawn = render(self.page('event', 800))
        self.assertNotIn('class="affected"', drawn)
        self.assertNotIn(f'fill="{charts.SURFACE["dark"]}" stroke="#', drawn)   # No hollow pit-lap dots.
        events = evaluate(self.page('event', 800), 'D.events')
        affected = [p for e in events for s in e['series'] for p in s['points'] if p['vscLap']]
        self.assertEqual(len(affected), 25)   # Every affected lap is still in the data the view draws from.
        shading = re.findall(r'<rect x="([\d.]+)" y="[\d.]+" width="([\d.]+)" height="[\d.]+" fill="#eda100" opacity=".18"/>', drawn)
        self.assertEqual(len(shading), 1)   # One band, on the lap-time row.
        # The band covers whole laps 24 to 26 of the 23-to-27 window: three of the axis's 5.2 lap-widths (0.6 of padding each side).
        plot = 1240 - 70 - 20
        self.assertAlmostEqual(float(shading[0][1]), 3/5.2*plot, places=3)
        self.assertIn('>Virtual Safety Car</text>', drawn)

    def test_event_lines_join_only_laps_next_to_each_other(self):
        drawn = render(self.page('event', 800))
        clock = replay.vsc_clock()[0]
        window = self.laps[self.laps.LapNumber.between(clock['before'], clock['after'])]
        runs = []
        for _, rows in window.groupby('Driver'):
            laps = rows.loc[~(rows.IsFirstLap | rows.IsPitInLap | rows.IsPitOutLap)].LapNumber.sort_values().tolist()
            run = [laps[0]]
            for lap in laps[1:]:
                if lap == run[-1]+1:
                    run.append(lap)
                else:
                    runs.append(run)
                    run = [lap]
            runs.append(run)
        lines = re.findall(r'<polyline class="driver" points="([^"]+)"', drawn)
        self.assertEqual(len(lines), sum(len(r) > 1 for r in runs))
        self.assertEqual(sum(len(points.split()) for points in lines), sum(len(r) for r in runs if len(r) > 1))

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
        self.assertRegex(drawn, r'[Dd]uring the Virtual Safety Car · 21\.2 s')
        self.assertEqual(len(re.findall(r'0\.132 s(econds)? before', drawn)), 1)
        self.assertEqual(drawn.count('too close to call'), 1)
        self.assertEqual(len(re.findall(r'49\.0 s(econds)? before', drawn)), 1)
        self.assertEqual(drawn.count('pit stops near it'), 2)
        self.assertNotIn('pit-lane visits across the race', drawn)   # The whole-race strip is gone; Chart 1 shows every stop.

    def test_pit_clock_gives_rows_only_to_drivers_who_pitted_near_it(self):
        drawn = render(self.page('pitclock'))
        labels = re.findall(r'text-anchor="end">([A-Za-z]+)</text>', drawn)
        self.assertEqual(labels, ['Antonelli', 'Hamilton', 'Antonelli'])   # First, then second Virtual Safety Car.
        self.assertNotIn('no pit stop in this window', drawn)
        red_bull = render(replay.html(self.laps.loc[self.laps.Team.eq('Red Bull Racing')], 'pitclock', 'dark', 480))
        self.assertEqual(red_bull.count('No pit stops near it'), 2)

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
        drawn = render(self.page('event', 800))
        self.assertEqual(drawn.count('a typical normal racing lap ≈ 71.8 s (median of all 361 normal laps)'), 1)
        self.assertRegex(drawn, r'>slowest: Hadjar(, lap 25)? · 100\.5 s<')
        second = render(replay.html(self.laps, 'event', 'dark', 800, {'event': 1}))
        self.assertRegex(second, r'>slowest: Leclerc(, lap 52)? · 82\.0 s<')

    def test_clock_views_use_short_labels_at_phone_width(self):
        # A 420 px window leaves a 356 px chart; the long axis title and one-line key ran past its edge.
        narrow, wide = render(self.page('pitclock', 700), width=356), render(self.page('pitclock', 700), width=1240)
        self.assertIn('>Seconds since it started<', narrow)
        self.assertIn('>Seconds since the Virtual Safety Car started<', wide)
        narrow = render(self.page('event', 1500), width=356)
        self.assertIn('>dashed line = a typical normal racing lap<', narrow)
        self.assertIn('≈ 71.8 s, median of all 361 normal laps', narrow)

    def test_event_views_are_static_and_say_so(self):
        for kind in ['pitclock', 'event']:
            page = self.page(kind, 800)
            self.assertIn("const STATIC = KIND === 'pitclock' || KIND === 'event'", page)
            self.assertIn('<body class="panels">', page)         # Panels hide the replay button.
            self.assertNotIn('<use href="#car"', render(page))    # No cars, no cursor.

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
            for kind, expected in [('pitclock', 3), ('event', 1)]:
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
        self.assertNotIn('typical normal racing lap', drawn)
        self.assertIsNone(evaluate(replay.html(none_eligible, 'event', 'dark', 800), 'D.normalLap'))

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
        runs = 0
        for _, stint in self.laps.loc[self.laps.EligibleForPace].sort_values('LapNumber').groupby(['Driver', 'Stint']):
            ages = stint.TyreLife.tolist()
            breaks = [i for i in range(1, len(ages)) if ages[i] != ages[i-1]+1]
            edges = [0, *breaks, len(ages)]
            runs += sum(b-a > 1 for a, b in zip(edges, edges[1:]))   # A line needs two laps next to each other.
        self.assertEqual(drawn.count('<polyline class="stint"'), runs)

    def test_every_replay_draws(self):
        for kind, height in [('timeline', 400), ('pace', 400), ('tyres', 650), ('pitclock', 480), ('event', 800), ('positions', 420)]:
            with self.subTest(kind):
                self.assertIn('<text', render(self.page(kind, height)))


if __name__ == '__main__':
    unittest.main()
