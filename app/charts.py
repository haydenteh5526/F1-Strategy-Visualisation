"""Prototype Altair charts for the story interface, built from the prepared data."""
from __future__ import annotations

import json
import math
from pathlib import Path

import altair as alt
import numpy as np
import pandas as pd

TEAMS = ['Red Bull Racing', 'Mercedes', 'Ferrari']
# Validated categorical slots (blue, aqua, orange) chosen to echo each team's livery.
TEAM_COLORS = {'light': ['#2a78d6', '#199e70', '#eb6834'], 'dark': ['#3987e5', '#199e70', '#d95926']}
# F1 convention (red, yellow, white) stepped to stay readable; Hard is a neutral grey on purpose,
# so every tyre mark also carries its S/M/H letter.
COMPOUNDS = ['SOFT', 'MEDIUM', 'HARD']
COMPOUND_COLORS = ['#e34948', '#cc8400', '#898781']
VSC_FILL = '#898781'
STATUS_COLUMNS = {'TrackStatus': str, 'EntryTrackStatus': str, 'ExitTrackStatus': str}
SURFACE = {'light': '#ffffff', 'dark': '#15151e'}
INK = {'light': '#31333f', 'dark': '#f0efec'}
# Surnames for what a fan reads on the dashboard; the three-letter codes stay as the data's keys.
NAMES = {'HAD': 'Hadjar', 'VER': 'Verstappen', 'ANT': 'Antonelli', 'RUS': 'Russell', 'HAM': 'Hamilton', 'LEC': 'Leclerc'}


def name(code: str) -> str:
    """A driver's surname, or the code itself for a driver outside this race's six."""
    return NAMES.get(code, code)


def load_data(data_dir: Path) -> dict:
    """Read the prepared Austria 2026 files the charts use."""
    read = lambda name: pd.read_csv(data_dir/name, dtype=STATUS_COLUMNS)
    return {'laps': read('selected_laps.csv'), 'stints': read('stints.csv'), 'visits': read('pit_visits.csv'),
            'summary': json.loads((data_dir/'audit_summary.json').read_text())}


def driver_order(frame: pd.DataFrame) -> list[str]:
    pairs = frame[['Team', 'Driver']].drop_duplicates()
    return sorted(pairs.Driver, key=lambda d: (TEAMS.index(pairs.set_index('Driver').Team[d]), d))


def team_color(teams: list[str], mode: str) -> alt.Color:
    domain = [team for team in TEAMS if team in teams]
    palette = dict(zip(TEAMS, TEAM_COLORS[mode]))
    return alt.Color('Team:N', scale=alt.Scale(domain=domain, range=[palette[t] for t in domain]),
                     legend=alt.Legend(title=None, orient='top', symbolOpacity=1))


def compound_color() -> alt.Color:
    return alt.Color('Compound:N', scale=alt.Scale(domain=COMPOUNDS, range=COMPOUND_COLORS),
                     legend=alt.Legend(title='Tyre', orient='top', labelExpr='slice(datum.label, 0, 1) + lower(slice(datum.label, 1))'))


def driver_marks(frame: pd.DataFrame, mode: str) -> dict:
    """Team colour plus a shape per team-mate, sharing one driver legend, so drivers stay identifiable in print."""
    order = driver_order(frame)
    teams = frame.drop_duplicates('Driver').set_index('Driver').Team
    palette = dict(zip(TEAMS, TEAM_COLORS[mode]))
    legend = alt.Legend(title='Driver', orient='top')
    return {'color': alt.Color('Driver:N', scale=alt.Scale(domain=order, range=[palette[teams[d]] for d in order]), legend=legend),
            'shape': alt.Shape('Driver:N', scale=alt.Scale(domain=order, range=['circle', 'triangle-up']*len(TEAMS)),
                               legend=legend)}


def vsc_bands(laps: pd.DataFrame) -> pd.DataFrame:
    """Contiguous VSC-affected laps as [start, end] lap spans for shading."""
    numbers = sorted(int(n) for n in laps.loc[laps.HasVSC, 'LapNumber'].unique())
    bands = []
    for n in numbers:
        if bands and n == bands[-1]['End']+1:
            bands[-1]['End'] = n
        else:
            bands.append({'Start': n, 'End': n})
    return pd.DataFrame(bands, columns=['Start', 'End']).assign(Label='VSC')


def shade(bands: pd.DataFrame, label_y: int | None = 0) -> alt.LayerChart:
    """Grey bands behind VSC laps, labelled at pixel height label_y (None for no label)."""
    rect = alt.Chart(bands).mark_rect(color=VSC_FILL, opacity=.16).encode(
        x=alt.X('S:Q', title='Lap'), x2='End:Q').transform_calculate(S='datum.Start - 1')
    if label_y is None:
        return rect
    label = alt.Chart(bands).mark_text(align='left', baseline='top' if label_y == 0 else 'bottom', dx=3,
                                       dy=3 if label_y == 0 else -3, fontSize=11, color=VSC_FILL).encode(
        x=alt.X('S:Q', title='Lap'), y=alt.value(label_y), text='Label:N').transform_calculate(S='datum.Start - 1')
    return rect+label


def stint_timeline(stints: pd.DataFrame, laps: pd.DataFrame, mode: str = 'light') -> alt.LayerChart:
    """Broadcast-style stint chart: team stripe, tyre icon at each stint start, VSC bands and the finish line."""
    order = driver_order(stints)
    finish = int(laps.LapNumber.max())
    data = stints.assign(
        Start=stints.FirstLap-1+.2, End=stints.LastLap-.2, Icon=stints.FirstLap-1+1.4,
        Letter=stints.Compound.str[0], Laps=stints.FirstLap.astype(int).astype(str)+'–'+stints.LastLap.astype(int).astype(str),
        TyreAge=stints.FirstRecordedTyreAge.astype(int).astype(str)+' → '+stints.LastRecordedTyreAge.astype(int).astype(str))
    y = alt.Y('Driver:N', sort=order, title=None, scale=alt.Scale(paddingOuter=.8),
              axis=alt.Axis(labelFontWeight='bold', labelFontSize=12, labelPadding=10, ticks=False, domain=False))
    x = alt.X('Start:Q', title='Lap', scale=alt.Scale(domain=[-2.4, finish+1], nice=False),
              axis=alt.Axis(values=list(range(0, finish+1, 5))))
    tooltip = ['Driver', 'Team', alt.Tooltip('Compound', title='Tyre'), alt.Tooltip('Laps', title='Laps'),
               alt.Tooltip('TyreAge', title='Tyre age (laps)')]
    tyre = alt.Scale(domain=COMPOUNDS, range=COMPOUND_COLORS)
    stripe = alt.Chart(data.drop_duplicates('Driver')).mark_bar(height={'band': .62}, cornerRadius=2).encode(
        x=x, x2=alt.datum(-1.2), y=y, color=team_color(list(data.Team.unique()), mode).legend(None),
        tooltip=['Driver', 'Team']).transform_calculate(Start='-2')
    bars = alt.Chart(data).mark_bar(cornerRadius=4, height={'band': .62}).encode(
        x=x, x2='End:Q', y=y, color=compound_color(), tooltip=tooltip)
    icons = alt.Chart(data).mark_point(filled=True, size=260, opacity=1, fill=SURFACE[mode], strokeWidth=3).encode(
        x=alt.X('Icon:Q', title='Lap'), y=y, stroke=alt.Stroke('Compound:N', scale=tyre, legend=None), tooltip=tooltip)
    letters = alt.Chart(data).mark_text(fontSize=10, fontWeight='bold', color=INK[mode]).encode(
        x=alt.X('Icon:Q', title='Lap'), y=y, text='Letter:N', tooltip=tooltip)
    line = alt.Chart(pd.DataFrame({'Lap': [finish]})).mark_rule(strokeDash=[3, 3], color=INK[mode], opacity=.6).encode(
        x=alt.X('Lap:Q', title='Lap'))
    flag = alt.Chart(pd.DataFrame({'Lap': [finish], 'Label': ['FINISH']})).mark_text(
        align='right', baseline='top', dx=-4, dy=3, fontSize=10, fontWeight='bold', color=INK[mode]).encode(
        x=alt.X('Lap:Q', title='Lap'), y=alt.value(0), text='Label:N')
    return alt.layer(shade(vsc_bands(laps)), line, stripe, bars, icons, letters, flag).resolve_scale(
        color='independent').properties(height=40*len(order))


def pace_summary(pace: pd.DataFrame) -> pd.DataFrame:
    """Typical (median) lap and the middle half of each driver's normal racing laps."""
    if pace.empty:
        return pd.DataFrame(columns=['Team', 'Driver', 'Typical', 'Low', 'High', 'Laps', 'Label'])
    times = pace.groupby(['Team', 'Driver']).LapTimeSeconds
    return pd.DataFrame({'Typical': times.median(), 'Low': times.quantile(.25), 'High': times.quantile(.75),
                         'Laps': times.size()}).reset_index().assign(
        Label=lambda d: d.Typical.map('{:.2f} s'.format)+' · '+d.Laps.astype(str)+' laps')


def matched_pace(laps: pd.DataFrame) -> pd.DataFrame:
    """Same-lap, same-compound eligible teammate pairs in fixed Austria race windows."""
    rows = []
    eligible = laps.loc[laps.EligibleForPace]
    for team, group in laps.groupby('Team'):
        drivers = sorted(group.Driver.unique())
        if len(drivers) != 2:
            continue
        a, b = drivers
        pair = eligible.loc[eligible.Driver.eq(a)].merge(
            eligible.loc[eligible.Driver.eq(b)], on=['LapNumber', 'Compound'],
            suffixes=('A', 'B'), validate='one_to_one')
        if pair.empty:
            continue
        pair = pair.assign(Window=pair.LapNumber.map(
            lambda lap: f'{1+20*((int(lap)-1)//20)}–{min(71,20*(1+(int(lap)-1)//20))}'),
            Difference=pair.LapTimeSecondsA-pair.LapTimeSecondsB,
            AgeDifference=pair.TyreLifeA-pair.TyreLifeB)
        for (window, compound), values in pair.groupby(['Window', 'Compound']):
            rows.append({'Team': team, 'DriverA': a, 'DriverB': b, 'Pair': f'{a} − {b}',
                         'Window': window, 'Compound': compound, 'MatchedLaps': len(values),
                         'MedianDifferenceSecondsAminusB': values.Difference.median(),
                         'MinimumTyreAgeDifference': values.AgeDifference.min(),
                         'MaximumTyreAgeDifference': values.AgeDifference.max()})
    return pd.DataFrame(rows, columns=[
        'Team', 'DriverA', 'DriverB', 'Pair', 'Window', 'Compound', 'MatchedLaps',
        'MedianDifferenceSecondsAminusB', 'MinimumTyreAgeDifference', 'MaximumTyreAgeDifference'])


def matched_pace_chart(summary: pd.DataFrame, mode: str = 'light', legend: bool = True,
                       pair_domain: list[str] | None = None, names: bool = False) -> alt.LayerChart:
    """One selected window and compound; a shared domain keeps comparisons honest across panels.

    names=True is the dashboard's plain version: each row is headed 'Antonelli vs Russell' on the left and the result
    ('0.155 s slower · 16 pairs') on the right, above its dot, and the two sides of zero are labelled. Nothing sits beside
    the dots, so it still reads on a phone. The static export keeps the A − B version."""
    diff = summary.MedianDifferenceSecondsAminusB
    if names:
        pairs = summary.DriverA.map(name)+' vs '+summary.DriverB.map(name)
        label = diff.map(lambda d: f"{abs(d):.3f} s {'slower' if d > 0 else 'faster'}")+' · '+summary.MatchedLaps.astype(str)+' pairs'
        side = pd.Series('heading', index=summary.index)
    else:
        pairs, label = summary.Pair, summary.MatchedLaps.map(lambda n: f'n={n}')
        side = diff.between(-.3, 0, inclusive='left').map({True: 'left', False: 'right'})
    data = summary.assign(Pair=pairs, Label=label, Side=side,
                          Sparse=summary.MatchedLaps.lt(5).map({True: 'Fewer than 5 pairs', False: '5 or more pairs'}))
    x = alt.X('MedianDifferenceSecondsAminusB:Q', title='Median difference per lap (s)' if names else 'Median paired difference A − B (s)',
              scale=alt.Scale(domain=[-1.1, 1.1], nice=False))
    # Include every selected value if a future dataset exceeds the current symmetric range.
    extent = max(1.1, float(data.MedianDifferenceSecondsAminusB.abs().max())+.25) if len(data) else 1.1
    x.scale = alt.Scale(domain=[-extent, extent], nice=False)
    teammates = [('HAD', 'VER'), ('ANT', 'RUS'), ('HAM', 'LEC')]
    order = pair_domain if pair_domain is not None else [
        pair for pair in ([f'{name(a)} vs {name(b)}' for a, b in teammates] if names else [f'{a} − {b}' for a, b in teammates])
        if pair in data.Pair.values]
    y = alt.Y('Pair:N', scale=alt.Scale(domain=order), title=None if names else 'A − B',
              axis=None if names else alt.Axis(labelFontWeight='bold'))   # The plain version heads each row instead.
    titles = (['Drivers', 'Median difference, first − second (s)', 'Smallest tyre age difference (laps)', 'Largest tyre age difference (laps)']
              if names else ['Pair', 'Median A − B (s)', 'Min tyre age A − B (laps)', 'Max tyre age A − B (laps)'])
    base = alt.Chart().encode(x=x, y=y, tooltip=[
        alt.Tooltip('Pair:N', title=titles[0]), 'Team:N', 'Window:N', 'Compound:N', alt.Tooltip('MatchedLaps:Q', title='Matched pairs'),
        alt.Tooltip('MedianDifferenceSecondsAminusB:Q', title=titles[1], format='.3f'),
        alt.Tooltip('MinimumTyreAgeDifference:Q', title=titles[2]),
        alt.Tooltip('MaximumTyreAgeDifference:Q', title=titles[3])])
    points = base.mark_point(filled=True, size=130, opacity=1).encode(
        color=team_color(list(data.Team.unique()), mode).legend(None),
        shape=alt.Shape('Sparse:N', scale=alt.Scale(domain=['5 or more pairs', 'Fewer than 5 pairs'],
                                                   range=['circle', 'diamond']),
                        legend=(alt.Legend(title='Sample size', symbolFillColor=INK[mode], symbolStrokeColor=INK[mode],
                                           orient='bottom' if names else 'right') if legend else None)))
    zero = alt.Chart().mark_rule(color=INK[mode], strokeDash=[4, 4]).encode(x=alt.datum(0))
    if names:   # Row headings above each dot, and what each side of zero means at the top corners.
        headings = (base.mark_text(align='left', baseline='bottom', dy=-12, fontWeight='bold', color=INK[mode]).encode(x=alt.value(0), text='Pair:N')
                    + base.mark_text(align='right', baseline='bottom', dy=-12, color=INK[mode]).encode(x=alt.value('width'), text='Label:N'))
        ends = pd.DataFrame({'x': [-extent, extent], 'Text': ['◀ first driver faster', 'first driver slower ▶'], 'Align': ['left', 'right']})
        corners = [alt.Chart(ends.iloc[[i]]).mark_text(align=ends.Align[i], baseline='bottom', dy=-4, fontStyle='italic', color=INK[mode]).encode(
            x=alt.X('x:Q'), y=alt.value(0), text='Text:N') for i in range(2)]
        return alt.layer(zero, points, headings, *corners, data=data).properties(height=56*max(1, len(order)))
    counts = (base.mark_text(dx=12, align='left', color=INK[mode]).encode(text='Label:N').transform_filter("datum.Side == 'right'")
              + base.mark_text(dx=-12, align='right', color=INK[mode]).encode(text='Label:N').transform_filter("datum.Side == 'left'"))
    return alt.layer(zero, points, counts, data=data).properties(height=150)


def descriptive_slope(rows: pd.DataFrame) -> float:
    """Straight-line change in lap time per tyre lap over a stint's eligible laps; at least five laps and two ages, else blank."""
    eligible = rows.loc[rows.EligibleForPace]
    if len(eligible) < 5 or eligible.TyreLife.nunique() < 2:
        return np.nan
    return float(np.polyfit(eligible.TyreLife, eligible.LapTimeSeconds, 1)[0])


def stint_context(laps: pd.DataFrame) -> pd.DataFrame:
    """All recorded stints, including ones with zero eligible pace observations."""
    ordered = laps.sort_values('LapNumber')
    keys = ['Team', 'Driver', 'Stint', 'Compound']
    table = ordered.groupby(keys, sort=False).agg(
        FirstLap=('LapNumber', 'min'), LastLap=('LapNumber', 'max'),
        RecordedLaps=('LapNumber', 'size'), EligibleLaps=('EligibleForPace', 'sum'),
        FreshTyreAtStart=('FreshTyre', 'first'), FirstRecordedTyreAge=('TyreLife', 'first'),
        LastRecordedTyreAge=('TyreLife', 'last')).reset_index()
    slopes = ordered.groupby(keys, sort=False)[['EligibleForPace', 'TyreLife', 'LapTimeSeconds']].apply(descriptive_slope)
    return table.assign(DescriptiveSecondsPerTyreLap=slopes.values)


def pace_chart(pace: pd.DataFrame, mode: str) -> alt.LayerChart:
    summary = pace_summary(pace)
    order = driver_order(summary)
    color = team_color(list(summary.Team.unique()), mode).legend(None)
    x = alt.X('Low:Q', title='Lap time (s)', axis=alt.Axis(tickCount=5, format='.1f'),
              scale=alt.Scale(domain=[summary.Low.min()-.3, summary.High.max()+.5], nice=False))
    y = alt.Y('Driver:N', sort=order, title=None,
              axis=alt.Axis(labelFontWeight='bold', ticks=False, domain=False, grid=False))
    tooltip = ['Driver', 'Team', alt.Tooltip('Typical', title='Typical lap (s)', format='.3f'),
               alt.Tooltip('Low', title='Middle half from (s)', format='.3f'),
               alt.Tooltip('High', title='Middle half to (s)', format='.3f'), alt.Tooltip('Laps', title='Laps')]
    base = alt.Chart(summary).encode(y=y, color=color, tooltip=tooltip)
    # A pale fill with a solid outline in the full colour, so the range edge keeps its contrast.
    spread = base.mark_bar(height=10, cornerRadius=5, fillOpacity=.35, strokeWidth=1.5, strokeOpacity=1).encode(
        x=x, x2='High:Q', stroke=color)
    typical = alt.Chart(summary).mark_point(filled=True, size=190, opacity=1, stroke=SURFACE[mode], strokeWidth=2).encode(
        x=alt.X('Typical:Q', title='Lap time (s)'), y=y, tooltip=tooltip, **driver_marks(summary, mode))
    labels = alt.Chart(summary).mark_text(align='left', dx=8, fontSize=12, color=INK[mode]).encode(
        x=alt.X('High:Q', title='Lap time (s)'), y=y, text='Label:N')
    # The bars use a team colour scale and the marks a driver one, so the layers must not share a colour scale.
    return alt.layer(spread, typical, labels).resolve_scale(color='independent', shape='independent').properties(height=52*len(order))


TYRE_PANEL = {'width': 250, 'height': 150}
CHAR_PX, LABEL_PX, DOT_PX, OFFSET_PX = 5.4, 13, 4, 7   # Bold 11 px Arial: about 5.1 px a character, plus margin.


def tyre_domains(pace: pd.DataFrame) -> tuple[list[float], list[float]]:
    """Fixed axes for the tyre-age panels, so label placement and drawing use the same scale."""
    return [0, 5*math.ceil((pace.TyreLife.max()+1)/5)], [math.floor(pace.LapTimeSeconds.min()), math.ceil(pace.LapTimeSeconds.max())]


def label_boxes(pace: pd.DataFrame, labels: pd.Series) -> pd.DataFrame:
    """Place each stint-end label beside its last dot, clear of every dot and label in the panel and inside it.

    Works in pixels: tries the right side first, then the left, moving up or down a few pixels at a time."""
    (x0, x1), (y0, y1) = tyre_domains(pace)
    w, h = TYRE_PANEL['width'], TYRE_PANEL['height']
    px = lambda age: (age-x0)/(x1-x0)*w
    py = lambda time: (y1-time)/(y1-y0)*h
    rows = []
    for driver, group in pace.groupby('Driver'):
        dots = [(px(a), py(t)) for a, t in zip(group.TyreLife, group.LapTimeSeconds)]
        placed = []
        ends = group.sort_values('TyreLife').groupby('Stint').tail(1)
        for index, end in ends.sort_values('LapTimeSeconds', ascending=False).iterrows():
            width, x, y = len(labels[index])*CHAR_PX, px(end.TyreLife), py(end.LapTimeSeconds)
            chosen = None
            for side in ('right', 'left'):
                left = x+OFFSET_PX if side == 'right' else x-OFFSET_PX-width
                for step in [0]+[s*k for k in range(1, 17) for s in (-1, 1)]:
                    top = y+step*5-LABEL_PX/2
                    box = (left, top, left+width, top+LABEL_PX)
                    inside = box[0] >= 0 and box[2] <= w and box[1] >= 0 and box[3] <= h
                    hits_dot = any(box[0]-DOT_PX < dx < box[2]+DOT_PX and box[1]-DOT_PX < dy < box[3]+DOT_PX for dx, dy in dots)
                    hits_label = any(box[0] < b[2] and b[0] < box[2] and box[1] < b[3] and b[1] < box[3] for b in placed)
                    if inside and not hits_dot and not hits_label:
                        chosen = (side, box)
                        break
                if chosen:
                    break
            side, box = chosen or ('right', (x+OFFSET_PX, y-LABEL_PX/2, x+OFFSET_PX+width, y+LABEL_PX/2))
            placed.append(box)
            rows.append({'index': index, 'Side': side, 'LabelY': y1-(box[1]+LABEL_PX/2)/h*(y1-y0), 'Box': box,
                         'Clear': chosen is not None})
    return pd.DataFrame(rows).set_index('index')


def tyre_age_chart(pace: pd.DataFrame, mode: str = 'light') -> alt.FacetChart:
    """One point per normal racing lap, so no line crosses an excluded lap; panels and stint labels carry lap counts."""
    order = driver_order(pace)
    totals = pace.groupby('Driver').size()
    stint_laps = pace.groupby(['Driver', 'Stint']).LapNumber.transform('size')
    data = pace.assign(Panel=pace.Driver+' · '+pace.Team+' · '+pace.Driver.map(totals).astype(str)+' laps',
                       Letter='S'+pace.Stint.astype(int).astype(str)+' '+pace.Compound.str[0]+' · '+stint_laps.astype(str)+' laps')
    placed = label_boxes(pace, data.Letter)
    data = data.assign(LabelY=placed.LabelY, Side=placed.Side)
    panels = sorted(data.Panel.unique(), key=lambda p: order.index(p.split(' · ')[0]))
    x_domain, y_domain = tyre_domains(pace)
    base = alt.Chart().encode(
        x=alt.X('TyreLife:Q', title='Tyre age (laps)', scale=alt.Scale(domain=x_domain, nice=False)),
        y=alt.Y('LapTimeSeconds:Q', title='Lap time (s)', scale=alt.Scale(domain=y_domain, nice=False, zero=False)),
        detail='Stint:N')
    points = base.mark_circle(size=38, opacity=1).encode(color=compound_color(), tooltip=[
        'Driver', 'Stint', alt.Tooltip('Compound', title='Tyre'), alt.Tooltip('TyreLife', title='Tyre age (laps)'),
        alt.Tooltip('LapNumber', title='Lap'), alt.Tooltip('LapTimeSeconds', title='Lap time (s)', format='.3f')])
    ends = base.transform_filter('isValid(datum.Side)')
    label_y = alt.Y('LabelY:Q', scale=alt.Scale(domain=y_domain, nice=False, zero=False))
    # A thin leader joins a label that had to move away from its stint's last dot.
    leaders = ends.transform_filter('abs(datum.LabelY - datum.LapTimeSeconds) > .15').mark_rule(
        color=INK[mode], strokeWidth=.8, opacity=.6).encode(y2='LabelY:Q')
    labels = alt.layer(*[ends.mark_text(align=side, dx=OFFSET_PX if side == 'left' else -OFFSET_PX, fontSize=11, fontWeight='bold',
                                        color=INK[mode]).encode(y=label_y, text='Letter:N').transform_filter(
                                            f"datum.Side == '{'right' if side == 'left' else 'left'}'")
                         for side in ('left', 'right')])
    return alt.layer(leaders, points, labels, data=data).properties(**TYRE_PANEL).facet(
        facet=alt.Facet('Panel:N', sort=panels, title=None, header=alt.Header(labelFontWeight='bold', labelFontSize=12)),
        columns=2).resolve_scale(x='shared', y='shared')


def position_chart(laps: pd.DataFrame, visits: pd.DataFrame, mode: str) -> alt.LayerChart:
    order = driver_order(laps)
    second = {d for d in order if order.index(d) % 2 == 1}
    data = laps.assign(Line=laps.Driver.map(lambda d: 'second' if d in second else 'first'))
    color = team_color(list(laps.Team.unique()), mode)
    y = alt.Y('Position:Q', title='Position', scale=alt.Scale(reverse=True, domain=[1, int(laps.Position.max())], nice=False),
              axis=alt.Axis(tickMinStep=1))
    x = alt.X('LapNumber:Q', title='Lap', scale=alt.Scale(domain=[1, int(laps.LapNumber.max())], nice=False))
    lines = alt.Chart(data).mark_line(strokeWidth=2).encode(
        x=x, y=y, color=color, detail='Driver:N',
        strokeDash=alt.StrokeDash('Line:N', scale=alt.Scale(domain=['first', 'second'], range=[[1, 0], [5, 3]]), legend=None))
    stops = data.merge(visits[['Driver', 'EntryLap']].astype({'EntryLap': float}), left_on=['Driver', 'LapNumber'], right_on=['Driver', 'EntryLap'])
    pits = alt.Chart(stops).mark_point(filled=True, size=70, stroke=SURFACE[mode], strokeWidth=2, opacity=1).encode(
        x=x, y=y, color=color, tooltip=['Driver', alt.Tooltip('LapNumber', title='Pit stop on lap'), 'Position'])
    hover = alt.Chart(data).mark_point(size=80, opacity=0).encode(
        x=x, y=y, tooltip=['Driver', 'Team', alt.Tooltip('LapNumber', title='Lap'), 'Position'])
    last = data.loc[data.LapNumber.eq(data.LapNumber.max())]
    labels = alt.Chart(last).mark_text(align='left', dx=6, fontSize=11, fontWeight='bold', color=INK[mode]).encode(
        x=x, y=y, text='Driver:N')
    return alt.layer(shade(vsc_bands(laps), label_y=300), lines, pits, hover, labels).properties(height=300)


def vsc_chart(laps: pd.DataFrame, mode: str) -> alt.LayerChart:
    # Lap 1 and pit laps are left out so the VSC effect is not mixed with standing starts or stops.
    data = laps.loc[~(laps.IsFirstLap | laps.IsPitInLap | laps.IsPitOutLap)].assign(
        Phase=lambda d: d.HasVSC.map({True: 'VSC lap', False: 'Other lap'}))
    dots = alt.Chart(data).mark_point(filled=True, opacity=1, stroke=SURFACE[mode], strokeWidth=1).encode(
        size=alt.Size('Phase:N', scale=alt.Scale(domain=['VSC lap', 'Other lap'], range=[110, 45]),
                      legend=alt.Legend(title='Lap type', orient='top')),
        x=alt.X('LapNumber:Q', title='Lap', scale=alt.Scale(domain=[1, int(laps.LapNumber.max())], nice=False)),
        y=alt.Y('LapTimeSeconds:Q', title='Lap time (s)', scale=alt.Scale(zero=False)),
        **driver_marks(data, mode),
        tooltip=['Driver', alt.Tooltip('LapNumber', title='Lap'), alt.Tooltip('LapTimeSeconds', title='Lap time (s)', format='.3f'),
                 alt.Tooltip('Phase', title='Lap type')])
    return alt.layer(shade(vsc_bands(laps)), dots).properties(height=260)
