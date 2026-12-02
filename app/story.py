"""Prototype of the fan-facing story interface. Run with: streamlit run app/story.py"""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

import charts
import replay
import theme

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT/'data/processed/austria-2026'
TEAMS = charts.TEAMS
N = charts.name   # Fans read surnames; the data keeps the three-letter codes.
# Terms the audience brief asks us to explain on first use.
GLOSSARY = {
    'Stint': 'The laps a driver completes on one set of tyres, between the start, pit stops and the finish.',
    'Compound': 'The type of tyre: Soft, Medium or Hard.',
    'Tyre age': 'How many laps a set of tyres has done. It counts laps; it does not measure wear.',
    'Virtual Safety Car': 'Every driver must slow to a set pace and cannot overtake while an incident is cleared. '
                          'Laps under it are slower, so they are not compared with normal racing laps.',
    'Pit-lane time': 'Time from entering to leaving the pit lane. It includes driving through the pit lane, '
                     'not just the time the car is stationary.',
    'Lap-boundary interval': 'Seconds behind the first car in the field to finish that lap, which is the leader at that moment. '
                             'It is measured once per lap at the finish line, not live.',
    'Pace eligibility': 'Whether a lap counts in pace comparisons. A normal racing lap is eligible: not lap 1, not a pit-stop lap, '
                        'no Virtual Safety Car or yellow flag, and not deleted or flagged by the timing data.',
}


@st.cache_data
def load() -> dict:
    return charts.load_data(DATA)


def lap_ranges(laps: pd.Series) -> str:
    """Collapse lap numbers into readable ranges, e.g. 24–26, 52–53."""
    laps = sorted(int(lap) for lap in laps.unique())
    ranges, start = [], None
    for lap, following in zip(laps, laps[1:]+[None]):
        start = lap if start is None else start
        if following != lap+1:
            ranges.append(f'{start}' if start == lap else f'{start}–{lap}')
            start = None
    return ', '.join(ranges)


def strategy_table(laps: pd.DataFrame, stints: pd.DataFrame) -> pd.DataFrame:
    used = laps.loc[~laps.FreshTyre].groupby(['Driver', 'Stint']).size().index
    rows = []
    for (team, driver), group in stints.sort_values('FirstLap').groupby(['Team', 'Driver'], sort=False):
        steps = [f"{row.Compound.title()}{' (used)' if (driver, row.Stint) in used else ''} "
                 f'{int(row.FirstLap)}–{int(row.LastLap)}' for row in group.itertuples()]
        final = laps.loc[laps.Driver.eq(driver)].sort_values('LapNumber').iloc[-1]
        rows.append({'Team': team, 'Driver': N(driver), 'Tyres (laps)': ' → '.join(steps),
                     'Pit stops': len(group)-1, f'Position after lap {int(final.LapNumber)}': int(final.Position)})
    order = {team: i for i, team in enumerate(TEAMS)}
    return pd.DataFrame(rows).sort_values(['Team', 'Driver'], key=lambda s: s.map(order) if s.name == 'Team' else s)


def pit_clock_table(visits: list[dict], teams: pd.Series) -> pd.DataFrame:
    """All pit visits with how each relates to the Virtual Safety Car clock; a flagged lap and real overlap are different questions."""
    table = pd.DataFrame(visits)
    return pd.DataFrame({
        'Driver': table.driver.map(N), 'Team': table.driver.map(teams), 'Entry lap': table.entryLap,
        'Pit-lane time (s)': table.elapsed.round(1),
        'Virtual Safety Car flag on a pit lap': table.whole.map({True: 'Yes', False: 'No'}),
        'Time in the pit lane during it (s)': table.overlap.round(1),
        'Within 1 second of its start or end': table.near.map({True: 'Yes', False: 'No'}),
        'Seconds from the nearest Virtual Safety Car': table.nearest.where(table.overlap.eq(0)).round(3),
    }).sort_values(['Entry lap', 'Driver'])


def explain(takeaway: str, read: list[str], notice: list[str]) -> None:
    """Plain-English box above a chart, so a viewer who does not follow F1 knows what to look at."""
    st.html(theme.guide(takeaway, read, notice))


def overview_slide() -> None:
    stops = stints.groupby('Driver').size()-1
    who = ' and '.join(N(d) for d in sorted(stops[stops == stops.max()].index))
    soft = [N(d) for d in sorted(stints.loc[stints.Compound.eq('SOFT'), 'Driver'].unique())]
    firsts = stints.sort_values('FirstLap').groupby('Driver').Compound.first()
    text = (f'Every driver made {stops.max()} pit stops. ' if stops.min() == stops.max()
            else f'Drivers made {stops.min()} to {stops.max()} pit stops, and {who} stopped the most ({stops.max()}). ')
    text = ('Everyone started on Medium tyres. ' if firsts.eq('MEDIUM').all() else '')+text
    text += f"Only {' and '.join(soft)} used the Soft tyre." if soft else ''
    ordered = stints.sort_values(['Driver', 'FirstLap'])
    repeat = ordered.loc[ordered.Compound.eq(ordered.groupby('Driver').Compound.shift())]
    again = (f'Two bars of the same colour in a row are two different sets: {N(repeat.iloc[0].Driver)} fitted '
             f'{repeat.iloc[0].Compound.title()} twice.') if len(repeat) else None
    explain(text, ['Each row is a driver and each bar is one set of tyres (<b>S</b> Soft, <b>M</b> Medium, <b>H</b> Hard). '
                   'A gap is a <b>pit stop</b>; a grey strip is a <b>Virtual Safety Car</b>, when every car must slow down.'],
            [*([again] if again else []), 'This shows tyre choices, not who was faster.'])
    # Our own HTML built from the prepared data, so it is safe to run as an iframe.
    st.iframe(replay.html(laps, 'timeline', mode, 52*laps.Driver.nunique()+80), alt=replay.ARIA['timeline'])
    st.caption('Each bar is one stint, starting with its tyre: S (Soft), M (Medium) or H (Hard). '
               'Gaps between bars are pit stops, grey bands are Virtual Safety Car laps and the small block beside each name shows the team. '
               'Stint length is observed use, not tyre wear.')
    st.markdown('#### Strategy by driver')
    st.dataframe(strategy_table(laps, stints), hide_index=True, width='stretch')


def pace_slide() -> None:
    comparison = st.radio('Pace comparison', ['Whole-race overview', 'Matched race windows'], horizontal=True)
    if comparison == 'Matched race windows':
        matched_pace_slide()
        return
    ranked = charts.pace_summary(pace).sort_values('Typical')
    fast, slow = ranked.iloc[0], ranked.iloc[-1]
    steady = ranked.assign(Spread=ranked.High-ranked.Low).sort_values('Spread').iloc[0]
    explain(f'Typical lap times were very close: {N(fast.Driver)} was quickest ({fast.Typical:.2f} s) and {N(slow.Driver)} slowest '
            f'({slow.Typical:.2f} s), only {slow.Typical-fast.Typical:.2f} s apart.',
            ['The <b>dot or triangle</b> is each driver\'s typical lap and the <b>bar</b> covers the middle half of their laps. '
             'Further left is faster; a shorter bar is steadier.'],
            [f'<b>{N(steady.Driver)}</b> had the steadiest laps (the shortest bar).',
             'A small difference does not show who had the better strategy.'])
    st.write(f'Whole-race context: compares {len(pace)} normal racing laps across different compounds and tyre ages. '
             'Lap 1, pit-stop laps, Virtual Safety Car and yellow-flag laps, and deleted laps are left out.')
    st.iframe(replay.html(laps, 'pace', mode, 56*laps.Driver.nunique()+80), alt=replay.ARIA['pace'])
    st.caption("The bar covers the middle half of each driver's normal racing laps, the dot or triangle marks their typical lap "
               'and the count is the number of laps behind it. Lower times are faster; a shorter bar means more consistent pace, '
               'not a better strategy. Fuel load, traffic and conditions are not controlled.')


def tyre_ages(row) -> str:
    """How much younger or older driver A's tyres were across a matched window, in words; blank when always equal."""
    low, high = row.MinimumTyreAgeDifference, row.MaximumTyreAgeDifference
    laps = lambda d: f"{abs(d):.0f} lap{'' if abs(d) == 1 else 's'}"
    if low == high:
        return f", on tyres {laps(low)} {'younger' if low < 0 else 'older'}" if low else ''
    if low < 0 < high:
        return f', on tyres from {laps(low)} younger to {laps(high)} older'
    if low >= 0:
        return f", on tyres {'up to' if low == 0 else f'{abs(low):.0f} to'} {laps(high)} older"
    return f", on tyres {'up to' if high == 0 else f'{abs(high):.0f} to'} {laps(low)} younger"


def matched_contrast(summary: pd.DataFrame) -> str:
    """The team-mate pair whose matched windows differ most (5+ pairs each), set against their whole-race medians."""
    solid = summary.loc[summary.MatchedLaps.ge(5)]
    spread = solid.groupby('Pair').MedianDifferenceSecondsAminusB.agg(lambda d: d.max()-d.min())
    if solid.empty or spread.max() <= 0:
        return 'Matching race lap and compound can reveal patterns hidden by whole-race summaries.'
    groups = solid.loc[solid.Pair.eq(spread.idxmax())]
    code_a, code_b = groups.iloc[0].DriverA, groups.iloc[0].DriverB
    a, b = N(code_a), N(code_b)
    typical = pace.groupby('Driver').LapTimeSeconds.median()

    def phrase(row) -> str:
        return (f"{abs(row.MedianDifferenceSecondsAminusB):.3f} s {'slower' if row.MedianDifferenceSecondsAminusB > 0 else 'faster'} "
                f'on {row.Compound.title()} in laps {row.Window} ({row.MatchedLaps} pairs{tyre_ages(row)})')
    high = groups.loc[groups.MedianDifferenceSecondsAminusB.idxmax()]
    low = groups.loc[groups.MedianDifferenceSecondsAminusB.idxmin()]
    whole = typical[code_a]-typical[code_b]
    contrast = len({whole > 0, high.MedianDifferenceSecondsAminusB > 0, low.MedianDifferenceSecondsAminusB > 0}) > 1
    return (f"Over the whole race {a}'s typical lap was {abs(whole):.3f} s {'faster' if whole < 0 else 'slower'} than {b}'s"
            f"{', but' if contrast else ';'} on matched laps {a} was {phrase(high)} and {phrase(low)}.")


def matched_pace_slide() -> None:
    summary = charts.matched_pace(laps)
    explain(matched_contrast(summary),
            ['Each point compares two team-mates on the <b>same laps and tyre</b>. Left of the dashed line, the first-named '
             'driver was faster; right of it, slower. The label says by how much and from how many pairs of laps.'],
            ['A diamond means fewer than five pairs, so treat it with care.',
             'Tyre ages can still differ, and fuel and traffic are not controlled.'])
    window = st.selectbox('Race window (laps)', ['1–20', '21–40', '41–60', '61–71'])
    compound = st.selectbox('Matched compound', charts.COMPOUNDS, index=1)
    selected = summary.loc[summary.Window.eq(window) & summary.Compound.eq(compound)]
    if selected.empty:
        st.info('No same-lap, same-compound eligible teammate pairs for this selection. Missing pairs are not zero differences.')
        return
    # Top padding leaves room for the "first driver faster / slower" corner labels. Streamlit ignores the chart's own height
    # and squashed the rows together, so the height is given here: about 56 px a row plus the axis and the legend.
    st.altair_chart(charts.matched_pace_chart(selected, mode, names=True).properties(padding={'left': 8, 'top': 24, 'right': 5, 'bottom': 5}),
                    width='stretch', height=56*selected.Pair.nunique()+130)
    table = selected.assign(Pair=selected.DriverA.map(N)+' − '+selected.DriverB.map(N))[[
        'Pair', 'Team', 'MatchedLaps', 'MedianDifferenceSecondsAminusB', 'MinimumTyreAgeDifference', 'MaximumTyreAgeDifference']].rename(columns={
        'Pair': 'First − second driver', 'MatchedLaps': 'Matched pairs',
        'MedianDifferenceSecondsAminusB': 'Median difference (s)',
        'MinimumTyreAgeDifference': 'Smallest tyre age difference (laps)',
        'MaximumTyreAgeDifference': 'Largest tyre age difference (laps)'})
    st.dataframe(table, hide_index=True, width='stretch', column_config={
        'Median difference (s)': st.column_config.NumberColumn(format='%.3f'),
        'Smallest tyre age difference (laps)': st.column_config.NumberColumn(format='%.0f'),
        'Largest tyre age difference (laps)': st.column_config.NumberColumn(format='%.0f')})
    st.caption('Differences are the first driver minus the second: a negative time means the first driver was faster, '
               'and a negative tyre age means the first driver had younger tyres. The smallest and largest describe the matched laps, '
               'not uncertainty bounds. Pairs absent from a window are omitted; fewer than five pairs is a sample-size caution, '
               'not a significance test.')


def tyre_slide() -> None:
    context = charts.stint_context(laps)
    used = context.loc[~context.FreshTyreAtStart.astype(bool)].sort_values('RecordedLaps', ascending=False)
    # FastF1 counts the current lap in TyreLife, so this is the age on the stint's first lap, not the age when fitted.
    example = (f"{N(used.iloc[0].Driver)}'s used {used.iloc[0].Compound.title()} set had a recorded tyre age of "
               f'{used.iloc[0].FirstRecordedTyreAge:.0f} laps on the first lap of the stint, and gives {used.iloc[0].EligibleLaps} '
               f'normal laps from a {used.iloc[0].RecordedLaps}-lap stint.') if len(used) else None
    explain('Lap times and tyre age move together in a messy way, so we describe the pattern without claiming the tyres caused it.',
            ['One panel per driver. Each <b>line of dots</b> is one set of tyres (red Soft, yellow Medium, grey Hard): '
             'further right is older tyres, higher up is a slower lap.'],
            ['Tyre age counts laps, not wear, and cars get lighter as fuel burns.', *([example] if example else [])])
    st.write('Tyre age counts laps on a set, not wear. Cars also get lighter as fuel burns, '
             'so slower or faster laps are not caused by tyres alone.')
    panel_rows = -(-laps.Driver.nunique()//2)
    st.iframe(replay.html(laps, 'tyres', mode, 190*panel_rows+90), alt=replay.ARIA['tyres'])
    st.caption('Each dot is one normal racing lap, coloured by tyre and labelled with its tyre and lap count. '
               'A line joins laps next to each other on the same set; a dotted line crosses laps left out, and hovering over it '
               'says which laps and why. Sparse stints may not support a trend.')
    st.markdown('#### Recorded stints and eligible observations')
    context = context.rename(columns={
        'Stint': 'Stint number', 'FirstLap': 'First race lap', 'LastLap': 'Last race lap',
        'RecordedLaps': 'Recorded laps', 'EligibleLaps': 'Eligible laps',
        'FreshTyreAtStart': 'Fresh set at start', 'FirstRecordedTyreAge': 'Tyre age on first lap (laps)',
        'LastRecordedTyreAge': 'Tyre age on last lap (laps)', 'DescriptiveSecondsPerTyreLap': 'Change per tyre lap (s)'})
    st.dataframe(context.assign(Driver=context.Driver.map(N)), hide_index=True, width='stretch', height='content',
                 column_config={'Change per tyre lap (s)': st.column_config.NumberColumn(format='%.3f')})
    st.caption('Recorded laps count every lap in the stint; eligible laps count only the dots used for pace analysis. '
               'Used sets can start above age one. Stint number distinguishes consecutive sets of the same compound. '
               'Change per tyre lap is a straight-line fit, shown only for stints with at least five normal laps and two tyre ages. '
               'It describes the dots, not tyre wear: fuel burn and track changes happen at the same time.')


def pit_slide() -> None:
    st.info('**Provisional main message:** interpreting pit-stop timing requires the recorded event clock. A Virtual Safety Car '
            'flag on a pit-entry or pit-exit lap does not by itself show that the pit visit happened during it.',
            icon=':material/flag:')
    visits_clock = replay.pit_data(list(laps.Driver.unique()))
    if not visits_clock:
        st.warning('The pit/VSC exploration files in docs/pit-vsc-exploration are needed for this view.')
        return
    flagged = sum(v['whole'] for v in visits_clock)
    overlapping = [v for v in visits_clock if v['overlap'] > 0]
    close = [v for v in visits_clock if v['near'] and v['overlap'] == 0]
    # Name the selection, so a filtered page never reads as a statement about the whole field.
    whose = "the selected drivers' pit visits"
    if flagged:
        text = f"{flagged} of {whose} {'was on a lap' if flagged == 1 else 'were on laps'} marked with a Virtual Safety Car flag."
    else:
        text = f'None of {whose} were on laps with a Virtual Safety Car flag.'
    if overlapping:
        names = ', '.join(f"{N(v['driver'])} on lap {v['entryLap']}" for v in overlapping)
        was = 'was' if len(overlapping) == 1 else 'were'
        if len(overlapping) < flagged:
            text += f' Only {len(overlapping)} ({names}) {was} in the pit lane during a Virtual Safety Car.'
        else:   # Every flagged visit overlapped, so "only" would mislead.
            text += f" {'It' if flagged == 1 else f'All {flagged}'} ({names}) {was} in the pit lane during a Virtual Safety Car."
    elif flagged:
        text += f' None of {whose} overlapped a Virtual Safety Car.'
    else:
        text = text[:-1] + ', and none overlapped one.'
    if close:
        text += ' ' + ' '.join(f"{N(v['driver'])}'s lap {v['entryLap']} stop ended just {v['nearest']:.3f} s before it began, too close to call." for v in close)
    explain(text, ['Each <b>bar</b> is one car going through the pit lane. The <b>yellow zone</b> is the Virtual Safety Car; its lighter end '
                   'is when it is ending. The label beside each stop says whether it happened during it.'],
            ['A flag on a lap only means the Virtual Safety Car was out at some point in that lap; the label says what really happened.'])
    k, drivers = len(overlapping), laps.Driver.nunique()
    # The count is every visit the selected drivers made in the race; the chart below only shows those near a Virtual Safety Car.
    made = (f"Across the whole race, the {['', 'one', 'two', 'three', 'four', 'five', 'six'][drivers] if drivers <= 6 else drivers} "
            f"selected driver{'s' if drivers != 1 else ''} made {len(visits_clock)} pit visit{'s' if len(visits_clock) != 1 else ''}")
    if not flagged:
        summary = f'{made}, and none has a Virtual Safety Car flag on the entry or exit lap.'
    else:
        summary = (f"{made}: {flagged} {'has' if flagged == 1 else 'have'} a Virtual Safety Car "
                   'flag on the entry or exit lap, ' + ((f"and {'it overlaps' if flagged == 1 else 'all overlap'}") if k == flagged else
                                                       f"but {'none overlaps' if k == 0 else f'{k} overlaps' if k == 1 else f'{k} overlap'}")
                   + ' a Virtual Safety Car in the recorded timestamps.')
    st.write(summary + ' The chart shows only the visits near each Virtual Safety Car.')
    st.iframe(replay.html(laps, 'pitclock', mode, 300), alt=replay.ARIA['pitclock'])
    st.caption('Each bar is one pit-lane visit, from entering to leaving, on the recorded clock of the Virtual Safety Car it is near. '
               'Both Virtual Safety Cars share one scale, so their lengths compare. '
               'A visit within 1 second of its start or end is called too close to call: that rule is a caution, not a measured '
               'accuracy. The bar is the whole trip through the pit lane, not the time the car stood still or the time lost. '
               'Chart 1 shows every pit stop in the race.')
    st.markdown('#### Pit visits and the Virtual Safety Car clock')
    st.dataframe(pit_clock_table(visits_clock, laps.drop_duplicates('Driver').set_index('Driver').Team),
                 hide_index=True, width='stretch', column_config={
                     'Pit-lane time (s)': st.column_config.NumberColumn(format='%.1f'),
                     'Time in the pit lane during it (s)': st.column_config.NumberColumn(format='%.1f'),
                     'Seconds from the nearest Virtual Safety Car': st.column_config.NumberColumn(format='%.3f')})
    st.caption('Seconds from the nearest Virtual Safety Car is left blank for the visit that overlaps one.')


def event_slide() -> None:
    clock = replay.vsc_clock()
    view = st.radio('Compare by', ['Lap time', 'Race position', 'Gap at lap end'], horizontal=True)
    if not clock:
        st.warning('The recorded Virtual Safety Car times are needed for this comparison.')
        return
    notice = 'Shading shows when the Virtual Safety Car was active. Each dot shows when a lap finished.'
    if view == 'Lap time':
        kind = 'event'
        window = pd.concat([laps[laps.LapNumber.between(c['before'], c['after'])] for c in clock])
        affected = window.loc[window.HasVSC & ~(window.IsFirstLap | window.IsPitInLap | window.IsPitOutLap)]
        if not affected.empty:
            slowest = affected.loc[affected.LapTimeSeconds.idxmax()]
            text = (f"{N(slowest.Driver)}'s lap {int(slowest.LapNumber)} was the slowest affected lap shown at "
                    f'{slowest.LapTimeSeconds:.1f} s.')
            text += (f' A typical normal lap took {pace.LapTimeSeconds.median():.1f} s.' if len(pace)
                     else ' The selection has no normal racing laps for comparison.')
        else:
            text = 'No laps without a pit stop that a Virtual Safety Car affected are shown for this selection.'
        reading = 'Higher dots mean slower laps. The dashed line marks the typical normal lap for the selected drivers.'
        notice += ' An <b>amber ring</b> marks an affected lap. The ring can sit past the shading if the lap finished after racing resumed.'
    else:
        position = view == 'Race position'
        kind = 'event-position' if position else 'event-gap'
        metric = 'Position' if position else 'GapToEarliestLapCompletionSeconds'
        before, after = clock[0]['before'], clock[0]['after']
        endpoints = laps.loc[laps.LapNumber.isin([before, after])].pivot(index='Driver', columns='LapNumber', values=metric)
        endpoints = endpoints.reindex(columns=[before, after]).dropna()
        text = 'None of the selected drivers has a result for both comparison laps around the first Virtual Safety Car.'
        if not endpoints.empty:
            driver = (endpoints[after] - endpoints[before]).abs().idxmax()
            start, end = endpoints.loc[driver]
            if position:
                text = f'{N(driver)} went from position {int(start)} on lap {before} to position {int(end)} on lap {after}.'
            else:
                start_text = f'{start:.1f} s behind' if start else 'first to finish'
                end_text = f'{end:.1f} s behind' if end else 'first to finish'
                text = f'{N(driver)} was {start_text} on lap {before} and {end_text} on lap {after}.'
        reading = ('Each dot shows a driver’s position at the end of a lap. <b>1 = leading</b>.' if position
                   else 'Each dot shows seconds behind the first car to finish the same lap.')
        reading += ' Hollow marks show pit-stop laps.'
    explain(text, [reading], [notice])
    if view == 'Lap time':
        vsc = laps.loc[laps.HasVSC, 'LapNumber']
        if len(vsc):
            st.caption(f'The Virtual Safety Car periods affected laps {lap_ranges(vsc)}. Pit-entry and pit-exit laps are omitted here.')
    st.iframe(replay.html(laps, kind, mode, 380), alt=replay.ARIA[kind])
    timing_note = 'The first car to finish a lap can change from lap to lap. ' if view == 'Gap at lap end' else ''
    st.caption(timing_note + 'Pit stops and normal racing also affect these observations.')


def positions_slide() -> None:
    last = laps[laps.LapNumber.eq(laps.LapNumber.max())].sort_values('Position').iloc[0]
    explain(f'{N(last.Driver)} was the highest placed of the selected drivers at the end of the race (position {int(last.Position)}).',
            ["Each line is one driver's position after every lap (<b>1 = leading</b>); dots mark pit stops. "
             'Team-mates share a colour, one line solid and one dashed.'],
            ['Big drops usually line up with a pit stop dot: the car loses places while it is in the pit lane.'])
    st.write('Extra context: where each driver ran lap by lap, with the pit stops marked.')
    st.iframe(replay.html(laps, 'positions', mode, 420), alt=replay.ARIA['positions'])
    st.caption('Positions are recorded at the end of each lap; the lines join those points and the cars only move along the lap '
               'axis. Dots mark the lap each driver entered the pits. Team-mates share a colour, one solid and one dashed.')


SLIDES = {'1. Which tyre sequences did the drivers use?': overview_slide,
          '2. How do lap times and consistency compare in normal racing?': pace_slide,
          '3. How does lap time vary with tyre age?': tyre_slide,
          '4. Which pit visits overlap a Virtual Safety Car?': pit_slide,
          '5. How much slower were laps around each Virtual Safety Car?': event_slide,
          'Extra: positions through the race': positions_slide}


def move(step: int) -> None:
    st.session_state.slide = (st.session_state.slide+step) % len(SLIDES)
    st.session_state.direction = 'next' if step > 0 else 'previous'
    st.query_params['chart'] = str(st.session_state.slide+1)  # Keeps the same chart after a reload.


st.set_page_config(page_title='F1 Strategy Visualisation', layout='wide')
data = load()
provenance = data['summary']['provenance']
# The app is configured dark; the browser's own theme is not reliable on the first run.
mode = 'dark' if st.get_option('theme.base') == 'dark' or st.context.theme.type == 'dark' else 'light'
if 'slide' not in st.session_state:
    chart = st.query_params.get('chart', '1')
    st.session_state.slide = (int(chart)-1) % len(SLIDES) if chart.isdigit() and int(chart) > 0 else 0
st.session_state.setdefault('direction', 'next')

race_date = pd.Timestamp(provenance['race_date'])
st.markdown(theme.STYLE, unsafe_allow_html=True)
with st.container(key='scroll-keeper'):
    st.iframe(theme.SCROLL_KEEPER, height=1)
st.html(theme.hero('Red Bull Ring · ' + f'{race_date.day} {race_date:%B %Y}', '2026 Austrian Grand Prix',
                   'Pace, tyres and pit stops for both drivers from Red Bull Racing, Mercedes and Ferrari'))
st.caption(
           f"Data: FastF1 {provenance['fastf1_version']}, accessed {provenance['access_date']}.")

teams = st.multiselect('Teams', TEAMS, default=TEAMS)
laps = data['laps'].loc[data['laps'].Team.isin(teams)]
stints = data['stints'].loc[data['stints'].Team.isin(teams)]
visits = data['visits'].loc[data['visits'].Team.isin(teams)]
if not teams:
    st.warning('Select at least one team.')
    st.stop()
pace = laps.loc[laps.EligibleForPace]

st.html(theme.fact_cards([('Race laps', int(data['laps'].LapNumber.max())),
                           ('Drivers compared', int(laps.Driver.nunique())),
                           ('Pit stops, selected teams', len(visits)),
                           ('Virtual Safety Car periods', len(charts.vsc_bands(data['laps'])))]))

with st.container(border=True, key='chart-frame'):
    left, middle, right = st.columns([1, 14, 1], vertical_alignment='center')
    left.button(':material/chevron_left:', key='previous', help='Previous chart', on_click=move, args=(-1,))
    right.button(':material/chevron_right:', key='next', help='Next chart', on_click=move, args=(1,))
    title = list(SLIDES)[st.session_state.slide]
    middle.html(theme.slide_progress(st.session_state.slide, list(SLIDES)))
    middle.header(title, divider=False)
    # A new key per slide and direction remounts the content, which replays the slide-in animation.
    with st.container(key=f'slide-{st.session_state.slide}-{st.session_state.direction}'):
        SLIDES[title]()
        st.caption(f"Showing {', '.join(teams)}. Source: FastF1 {provenance['fastf1_version']} race timing, "
                   '2026 Austrian Grand Prix; see Sources below.')

st.subheader('Key terms')
for term, meaning in GLOSSARY.items():
    st.markdown(f'**{term}**: {meaning}')

st.html(theme.FLAG)
summary = data['summary']
st.subheader('About the data')
st.markdown(f"""
- **Source:** FastF1 {provenance['fastf1_version']} race timing, accessed {provenance['access_date']}. No telemetry is used.
- **Laps:** {summary['selected_rows']} laps for the six drivers; {summary['pace_eligible']} count as normal racing laps.
- **Normal racing laps** leave out lap 1, pit-stop laps, Virtual Safety Car and yellow-flag laps, deleted laps and {summary['accuracy_flagged']} laps that FastF1 flags as possibly inaccurate. No laps are deleted from the data.
- **Official result:** [Formula 1 race result]({provenance['official_result']}).
""")

st.subheader('Limits')
st.markdown("""
- Lap times also depend on fuel load, traffic, track conditions and tyre age, so these views do not prove what caused a result.
- Lap-boundary intervals are measured once per lap at the finish line, not live gaps.
- Pit-lane time is the whole trip through the pit lane, not the stationary stop or the time lost by stopping.
- This is one race and six drivers; it does not show which strategy was best.
- Pit visits within 1 second of the start or end of a Virtual Safety Car (Antonelli, lap 24) are called too close to call, not placed on either side.
""")

st.subheader('Sources')
st.markdown(f"""
1. FastF1 {provenance['fastf1_version']} lap, tyre and track-status timing, accessed {provenance['access_date']}; prepared in `data/processed/austria-2026/`.
2. [Formula 1 race result]({provenance['official_result']}) for the final order.
3. Virtual Safety Car session-clock windows and pit-lane times from the team's pit stop and Virtual Safety Car exploration (`docs/pit-vsc-exploration/`).
4. Units: lap and pit-lane times in seconds, tyre age in laps, positions as place after each lap.
""")
