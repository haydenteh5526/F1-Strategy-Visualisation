"""Run the story interface headlessly and check what it shows."""
from pathlib import Path
import re
import sys
import unittest

import pandas as pd
from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1]/'app/story.py'
sys.path.insert(0, str(APP.parent))
import charts  # noqa: E402
import replay  # noqa: E402


class StoryAppTests(unittest.TestCase):
    def setUp(self):
        self.app = AppTest.from_file(str(APP), default_timeout=30).run()

    def go_to(self, slide):
        while self.app.session_state.slide != slide:
            self.app.button(key='next').click().run()
        self.assertFalse(self.app.exception)

    def test_every_slide_shows_one_chart(self):
        titles = set()
        for slide in range(6):
            self.go_to(slide)
            replays = [f for f in self.app.get('iframe') if f.proto.alt in replay.ARIA.values()]
            charts_shown = len(self.app.get('vega_lite_chart'))+len(replays)
            self.assertEqual(charts_shown, 1)
            titles.add(self.app.header[0].value)
        self.assertEqual(len(titles), 6)

    def test_every_chart_frame_has_its_own_description_for_screen_readers(self):
        for slide in range(6):
            self.go_to(slide)
            described = [f for f in self.app.get('iframe') if f.proto.alt in replay.ARIA.values()]
            self.assertEqual(len(described), 1, slide)
            self.assertIn(f'aria-label="{described[0].proto.alt}"', described[0].proto.srcdoc)   # The frame and its drawing agree.
        self.assertEqual(len(set(replay.ARIA.values())), len(replay.ARIA))   # No two views share a description.

    def test_slide_titles_are_second_level_headings_below_the_page_title(self):
        self.go_to(2)
        self.assertEqual(len(self.app.header), 1)
        banner = next(h.proto.body for h in self.app.get('html') if 'f1-hero' in h.proto.body)
        self.assertIn('<h1>', banner)
        self.assertNotIn('role="img"', banner)   # An image role would hide the heading from heading navigation.
        guide = next(h.proto.body for h in self.app.get('html') if 'f1-takeaway' in h.proto.body)
        self.assertIn('<h3>How to read this</h3>', guide)

    def test_headings_never_skip_a_level(self):
        for slide in range(6):   # Page H1, slide H2, guide H3, then at most H4 inside a slide.
            self.go_to(slide)
            self.assertFalse([m.value for m in self.app.markdown if m.value.startswith('#####')], slide)

    def test_arrows_wrap_around(self):
        self.app.button(key='previous').click().run()
        self.assertEqual(self.app.session_state.slide, 5)
        self.app.button(key='next').click().run()
        self.assertEqual(self.app.session_state.slide, 0)

    def test_race_facts(self):
        cards = next(h.proto.body for h in self.app.get('html') if 'f1-facts' in h.proto.body)
        facts = dict(re.findall(r'class="label">([^<]+)</div><div class="value" data-value="([^"]+)"', cards))
        self.assertEqual(facts['Race laps'], '71')
        self.assertEqual(facts['Pit stops, selected teams'], '14')
        self.assertEqual(facts['Virtual Safety Car periods'], '2')

    def test_strategy_table_matches_stints(self):
        strategy = self.app.dataframe[0].value.set_index('Driver')
        self.assertEqual(len(strategy), 6)
        self.assertEqual(strategy.loc['Hamilton', 'Tyres (laps)'],
                         'Medium 1–12 → Hard 13–25 → Soft (used) 26–42 → Hard 43–71')
        self.assertEqual(strategy['Pit stops'].sum(), 14)

    def test_team_filter_limits_tables(self):
        self.app.multiselect[0].set_value(['Ferrari']).run()
        for slide in [0, 3]:
            self.go_to(slide)
            self.assertEqual(set(self.app.dataframe[0].value.Team), {'Ferrari'})

    def test_pace_chart_values_match_prepared_data(self):
        pace = pd.read_csv(APP.parents[1]/'data/processed/austria-2026/pace_laps.csv')
        summary = charts.pace_summary(pace).set_index('Driver')
        for driver, laps in pace.groupby('Driver'):
            self.assertAlmostEqual(summary.loc[driver, 'Typical'], laps.LapTimeSeconds.median())
            self.assertEqual(summary.loc[driver, 'Laps'], len(laps))

    def test_slides_follow_the_design_plan_order(self):
        order = []
        for slide in range(6):
            self.go_to(slide)
            order.append(self.app.header[0].value)
        self.assertEqual([title.split('.')[0] for title in order[:5]], ['1', '2', '3', '4', '5'])
        self.assertTrue(order[5].startswith('Extra'))

    def test_pit_slide_states_the_main_message_and_the_counts(self):
        self.go_to(3)
        message = ' '.join(box.value for box in self.app.info)
        self.assertIn('requires the recorded event clock', message)
        self.assertTrue(any('3 have a Virtual Safety Car flag on the entry or exit lap, but 1 overlap' in m.value for m in self.app.markdown))

    def test_pit_takeaway_explains_flags_and_overlap_for_each_team(self):
        self.go_to(3)
        expectations = {
            'Ferrari': ("1 of the selected drivers' pit visits was on a lap marked with a Virtual Safety Car flag.",
                        'It (Hamilton on lap 25) was in the pit lane during a Virtual Safety Car.'),
            'Mercedes': ("2 of the selected drivers' pit visits were on laps marked with a Virtual Safety Car flag.",
                         "None of the selected drivers' pit visits overlapped a Virtual Safety Car.",
                         'ended just 0.132 s before it began'),
            'Red Bull Racing': ("None of the selected drivers' pit visits were on laps with a Virtual Safety Car flag, "
                                'and none overlapped one.',),
        }
        for team, phrases in expectations.items():
            with self.subTest(team=team):
                self.app.multiselect[0].set_value([team]).run()
                self.assertFalse(self.app.exception)
                guide = next(h.proto.body for h in self.app.get('html') if 'f1-takeaway' in h.proto.body)
                for phrase in phrases:
                    self.assertIn(phrase, guide)
                # Hamilton (Ferrari) was in the pit lane during one, so a filtered page must not claim no car was.
                self.assertNotIn('No car', guide)
                if team == 'Ferrari':   # Its one flagged visit did overlap, so "only" would mislead.
                    self.assertNotIn('Only 1', guide)

    def test_pit_summary_line_agrees_in_number_for_each_team(self):
        self.go_to(3)
        near = ' The chart shows only the visits near each Virtual Safety Car.'
        expected = {None: 'Across the whole race, the six selected drivers made 14 pit visits: 3 have a Virtual Safety Car flag on the '
                          'entry or exit lap, but 1 overlaps a Virtual Safety Car in the recorded timestamps.' + near,
                    'Ferrari': 'Across the whole race, the two selected drivers made 6 pit visits: 1 has a Virtual Safety Car flag on the '
                               'entry or exit lap, and it overlaps a Virtual Safety Car in the recorded timestamps.' + near,
                    'Mercedes': 'Across the whole race, the two selected drivers made 4 pit visits: 2 have a Virtual Safety Car flag on the '
                                'entry or exit lap, but none overlaps a Virtual Safety Car in the recorded timestamps.' + near,
                    'Red Bull Racing': 'Across the whole race, the two selected drivers made 4 pit visits, and none has a Virtual Safety '
                                       'Car flag on the entry or exit lap.' + near}
        for team, line in expected.items():
            with self.subTest(team=team or 'all'):
                if team:
                    self.app.multiselect[0].set_value([team]).run()
                self.assertIn(line, [m.value for m in self.app.markdown])

    def test_every_slide_explains_itself_in_plain_english(self):
        for slide in range(6):
            self.go_to(slide)
            boxes = [h.proto.body for h in self.app.get('html') if 'f1-takeaway' in h.proto.body]
            self.assertEqual(len(boxes), 1, slide)
            self.assertIn('How to read this', boxes[0])
            self.assertIn('What to notice', boxes[0])

    def test_takeaways_state_the_numbers_in_the_data(self):
        def takeaway():
            body = next(h.proto.body for h in self.app.get('html') if 'f1-takeaway' in h.proto.body)
            return body.split('class="big">')[1].split('</div>')[0]
        self.go_to(1)
        self.assertIn('Antonelli was quickest (71.64 s)', takeaway())
        self.go_to(3)
        self.assertIn('Only 1 (Hamilton on lap 25) was in the pit lane during a Virtual Safety Car.', takeaway())
        self.go_to(4)
        self.assertIn("Hadjar's lap 25 was the slowest affected lap shown at 100.5 s. A typical normal lap took 71.8 s.", takeaway())
        self.app.multiselect[0].set_value(['Ferrari']).run()
        self.assertFalse(self.app.exception)
        self.assertIn("Leclerc's lap 25 was the slowest affected lap shown at 98.1 s", takeaway())

    def test_page_defines_terms_cites_sources_and_keeps_the_boundary_case(self):
        text = ' '.join(m.value for m in self.app.markdown)
        for term in ('Stint', 'Compound', 'Tyre age', 'Pace eligibility', 'Virtual Safety Car', 'Lap-boundary interval'):
            self.assertIn(f'**{term}**', text)
        self.assertIn('Sources', [h.value for h in self.app.subheader])
        self.assertIn('FastF1', text)
        self.assertIn('too close to call', text)
        self.assertNotIn('live gap', text.replace('not live gaps', ''))

    def test_vsc_laps_are_summarised(self):
        self.go_to(4)
        self.assertTrue(any('laps 24–26, 52–53' in text.value for text in self.app.caption))

    def test_event_comparison_defaults_to_lap_time_and_replaces_the_chart(self):
        self.go_to(4)
        self.assertEqual(self.app.radio[0].value, 'Lap time')
        for view, kind, example in [
            ('Lap time', 'event', "Hadjar's lap 25 was the slowest affected lap shown at 100.5 s"),
            ('Race position', 'event-position', 'Antonelli went from position 1 on lap 23 to position 4 on lap 27'),
            ('Gap at lap end', 'event-gap', 'Antonelli was first to finish on lap 23 and 12.7 s behind on lap 27'),
        ]:
            with self.subTest(view=view):
                self.app.radio[0].set_value(view).run()
                self.assertFalse(self.app.exception)
                frames = [f for f in self.app.get('iframe') if f.proto.alt in replay.ARIA.values()]
                self.assertEqual([f.proto.alt for f in frames], [replay.ARIA[kind]])
                self.assertIn(f'aria-label="{replay.ARIA[kind]}"', frames[0].proto.srcdoc)
                guide = next(h.proto.body for h in self.app.get('html') if 'f1-takeaway' in h.proto.body)
                self.assertIn(example, guide)
                self.assertEqual('<b>amber ring</b>' in guide, view == 'Lap time')
        self.app.multiselect[0].set_value(['Ferrari']).run()
        self.assertEqual(self.app.radio[0].value, 'Gap at lap end')
        self.assertFalse(self.app.exception)
        guide = next(h.proto.body for h in self.app.get('html') if 'f1-takeaway' in h.proto.body)
        self.assertIn('Leclerc was 18.6 s behind on lap 23 and 11.8 s behind on lap 27', guide)
        self.app.radio[0].set_value('Race position').run()
        guide = next(h.proto.body for h in self.app.get('html') if 'f1-takeaway' in h.proto.body)
        self.assertIn('Hamilton went from position 4 on lap 23 to position 7 on lap 27', guide)

    def test_matched_pace_filter_and_empty_selection(self):
        self.go_to(1)
        self.app.radio[0].set_value('Matched race windows').run()
        table = self.app.dataframe[0].value.set_index('First − second driver')
        self.assertEqual(table.loc['Antonelli − Russell', 'Matched pairs'], 16)
        self.assertAlmostEqual(table.loc['Antonelli − Russell', 'Median difference (s)'], .155)
        self.app.multiselect[0].set_value(['Mercedes']).run()
        self.app.selectbox[0].set_value('61–71').run()
        self.app.selectbox[1].set_value('HARD').run()
        row = self.app.dataframe[0].value.iloc[0]
        self.assertEqual(row['Matched pairs'], 11)
        self.assertAlmostEqual(row['Median difference (s)'], -.883)
        self.assertEqual(row['Smallest tyre age difference (laps)'], -8)
        self.app.selectbox[1].set_value('SOFT').run()
        self.assertFalse(self.app.exception)
        self.assertEqual(len(self.app.get('vega_lite_chart')), 0)
        self.assertTrue(any('Missing pairs are not zero differences' in box.value for box in self.app.info))

    def test_plan_examples_are_stated_from_the_data(self):
        def notes():
            return next(h.proto.body for h in self.app.get('html') if 'f1-takeaway' in h.proto.body)
        self.assertIn('Antonelli fitted Hard twice', notes())
        self.go_to(1)
        self.app.radio[0].set_value('Matched race windows').run()
        self.assertIn("Antonelli's typical lap was 0.018 s faster than Russell's", notes())
        self.assertIn('0.155 s slower on Medium in laps 1–20 (16 pairs)', notes())
        self.assertIn('0.883 s faster on Hard in laps 61–71 (11 pairs, on tyres 8 laps younger)', notes())
        self.go_to(2)
        self.assertIn("Hamilton's used Soft set had a recorded tyre age of 3 laps on the first lap of the stint, "
                      'and gives 15 normal laps from a 17-lap stint', notes())
        self.assertNotIn('when fitted', notes())   # FastF1's TyreLife includes the current lap.
        slopes = self.app.dataframe[0].value.set_index(['Driver', 'Stint number'])['Change per tyre lap (s)']
        self.assertAlmostEqual(slopes[('Hamilton', 1)], .205855, places=6)
        self.assertAlmostEqual(slopes[('Leclerc', 2)], -.012999, places=6)
        self.go_to(3)
        table = self.app.dataframe[0].value.set_index(['Driver', 'Entry lap'])['Seconds from the nearest Virtual Safety Car']
        self.assertAlmostEqual(table[('Antonelli', 24)], .132)
        self.assertAlmostEqual(table[('Antonelli', 51)], 48.957)
        self.assertTrue(pd.isna(table[('Hamilton', 25)]))   # The overlapping visit has no gap to report.

    def test_matched_takeaway_states_tyre_age_ranges_and_single_laps(self):
        def takeaway():
            body = next(h.proto.body for h in self.app.get('html') if 'f1-takeaway' in h.proto.body)
            return body.split('class="big">')[1].split('</div>')[0]
        self.go_to(1)
        self.app.radio[0].set_value('Matched race windows').run()
        self.app.multiselect[0].set_value(['Red Bull Racing']).run()
        self.assertIn('0.574 s slower on Hard in laps 41–60 (15 pairs, on tyres from 22 laps younger to 9 laps older)', takeaway())
        self.assertIn("Verstappen's; on matched laps", takeaway())   # Every gap points the same way, so no "but".
        self.app.multiselect[0].set_value(['Ferrari']).run()
        self.assertIn('(6 pairs, on tyres 1 lap older)', takeaway())

    def test_no_view_shows_the_vsc_abbreviation_or_driver_codes(self):
        for slide in range(6):
            self.go_to(slide)
            shown = [m.value for m in self.app.markdown] + [c.value for c in self.app.caption] + [h.value for h in self.app.header]
            shown += [i.value for i in self.app.info] + [h.proto.body for h in self.app.get('html')]
            shown += [' '.join(map(str, t.value.Driver)) for t in self.app.dataframe if 'Driver' in t.value]
            text = ' '.join(shown)
            self.assertNotIn('VSC', text, slide)
            for code in ('HAD', 'VER', 'ANT', 'RUS', 'HAM', 'LEC'):
                self.assertNotRegex(text, rf'{code}', (slide, code))

    def test_every_view_names_its_teams_and_source(self):
        self.app.multiselect[0].set_value(['Ferrari']).run()
        for slide in range(6):
            self.go_to(slide)
            self.assertTrue(any(c.value.startswith('Showing Ferrari. Source: FastF1') for c in self.app.caption), slide)

    def test_tyre_table_retains_used_set_and_all_stint_laps(self):
        self.app.multiselect[0].set_value(['Ferrari']).run()
        self.go_to(2)
        table = self.app.dataframe[0].value
        self.assertEqual(set(table.Team), {'Ferrari'})
        used = table.loc[table.Driver.eq('Hamilton') & table['Stint number'].eq(3)].iloc[0]
        self.assertEqual(used['Recorded laps'], 17)
        self.assertEqual(used['Eligible laps'], 15)
        self.assertEqual(used['Tyre age on first lap (laps)'], 3)
        self.assertFalse(used['Fresh set at start'])


if __name__ == '__main__':
    unittest.main()
