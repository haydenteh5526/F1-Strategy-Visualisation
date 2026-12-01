# F1 Strategy Visualisation

A group data visualisation project for F1 fans, initially studying the 2026 Austrian Grand Prix at the Red Bull Ring. We compare both drivers from Red Bull Racing, Mercedes and Ferrari.

[Open the live F1 Strategy Visualisation dashboard](https://f1-strategy-visualisation.streamlit.app/)

## Current status

The audience brief, data audit, preparation pipeline and story prototype are available. We retain all 426 selected laps and mark 361 as eligible for normal-racing pace comparisons. Pit/VSC and pace/tyre exploration are merged. The dashboard offers whole-race pace context and matched race-window comparisons, with stint accounting alongside the tyre-age view. No audience sessions were recorded (#8 closed as not planned). After the class demo, the lecturer said the Virtual Safety Car chart and some other charts were too confusing, so the pit-stop chart was redesigned and some others simplified; see the [story review](docs/story-review.md#simplification-after-the-lecturers-feedback).

## Research questions

- How do lap times and pace consistency differ during comparable normal racing conditions?
- How does lap time vary with tyre age within stints and compounds?
- How do lap-boundary intervals and positions change around pit stops?
- How do Virtual Safety Car periods affect interpretation?

Fuel load, traffic and conditions also affect lap times. The data cannot isolate causal tyre degradation or prove an optimal strategy.

## Setup and reproduction

Use Python 3.11 or later:

```powershell
py -3.11 -m venv .venv
& ".\.venv\Scripts\python.exe" -m pip install -r requirements.txt
& ".\.venv\Scripts\python.exe" scripts\prepare_race.py
& ".\.venv\Scripts\python.exe" -m unittest discover -s tests -v
```

Hayden can substitute `C:\venv\f1-race-replay\Scripts\python.exe`. The first download requires internet access. The retrieval date is recorded in audit_summary.json.

After downloading, reprocess offline:

```powershell
& ".\.venv\Scripts\python.exe" scripts\prepare_race.py --from-snapshot
```

The preparation tests use the local raw snapshot; without it, they are skipped. Run the download first. The prepared-data tests check the committed files in `data/processed/austria-2026/` against each other and against audit_summary.json, and run without a download.

Open the story interface prototype in a browser:

```powershell
& ".\.venv\Scripts\python.exe" -m streamlit run app\story.py
```

Save the charts as images in `figures/austria-2026/` for slides and the static story:

```powershell
& ".\.venv\Scripts\python.exe" scripts\export_figures.py
```

The story page follows the design plan: slides 1 to 5 are its five views (stints, pace, tyre age, pit visits and the VSC clock, event context), then an extra positions view. The static images of the pit and VSC views are in `figures/austria-2026/pit-vsc/`, made by `scripts/explore_pit_vsc.py`.

On slide 2, choose **Matched race windows**, then a race window and compound. Each row compares two team-mates on the same laps and tyre: left of zero, the first-named driver was faster, and the label gives the difference and the number of lap pairs. The table reports the same pairs and the range of tyre-age differences; the static export keeps the A − B notation (negative A − B means A was faster). Empty selections are stated explicitly. Slide 3 includes every recorded stint with eligible/recorded counts and starting tyre ages. See the [dashboard integration note](docs/dashboard-integration.md) for the view audit and static outputs.

The [draft visual report](docs/visual-report/README.md) connects the five primary views to the evidence, design choices and limitations. The [visual package preparation note](docs/submission-package/README.md) lists the technical contents and remaining acceptance work. Both use the merged integration baseline; pending story/accessibility changes and audience results are not presented as completed work.

## Data and documentation

Raw laps, weather, results, race-control messages and track-status events remain locally in ignored `data/raw/austria-2026/`. Download caches are also ignored.

Prepared files in `data/processed/austria-2026/`:

| File | Purpose |
| --- | --- |
| selected_laps.csv | All 426 selected laps, explicit units, flags and eligibility |
| pace_laps.csv | 361 initial normal-racing pace laps |
| flagged_laps.csv | 55 FastF1 accuracy-flagged laps retained for review |
| pit_visits.csv | 14 paired entry/exit records; elapsed pit-lane time, not stationary stop time |
| stints.csv | Driver-level stint boundaries, compounds and eligible-lap counts |
| audit_summary.json | Coverage, validation, source versions, provenance and raw-laps hash |

`GapToEarliestLapCompletionSeconds` compares timestamps for the same lap number against the earliest eligible field completion. It is not an instantaneous/live gap. The known unaligned driver 77 is excluded from the reference pool; this leaves the current selected intervals unchanged. See the [timing investigation](docs/timing-validation/README.md) for the warning disposition, independent finishing checks and chart limitations.

After placing the original snapshot locally, reproduce the timing investigation without a download:

```powershell
& ".\.venv\Scripts\python.exe" scripts\validate_timing.py
```

Reproduce the [pit-stop and VSC exploration](docs/pit-vsc-exploration/README.md) from the same snapshot, including its track-status and race-control files:

```powershell
& ".\.venv\Scripts\python.exe" scripts\explore_pit_vsc.py
```

The report includes derived event windows, all 14 pit visits, same-lap before/after comparisons and three static figures. Whole-lap VSC flags are distinguished from actual pit timestamp overlaps; near-boundary ordering is qualified. These observations do not estimate causal pit-stop gains.

No missing values are imputed or slow laps automatically removed. Every selected source lap is retained. Columns ending in `Seconds` distinguish durations (LapTimeSeconds) from session-relative timestamps (TimeSeconds). Further comparisons need attention to stint phase, compound, traffic and fuel load.

See `docs/audience-brief/` and `docs/data-audit/`. Public documents omit student IDs. Keep identification details in coursework submission copies.

## Team workflow

Hayden is Head Developer, Roy Second Developer and Sebastian/Tan Shyi Sheng Third Developer. Hayden reviews Sebastian; Roy reviews Hayden; Sebastian reviews Roy. Use feature branches and approved PRs; see [CONTRIBUTING.md](CONTRIBUTING.md).

## Sources

- [FastF1 core documentation](https://docs.fastf1.dev/core.html)
- [Official Austrian GP 2026 result](https://www.formula1.com/en/results/2026/races/1288/austria/race-result)
- [F1 Race Replay](https://github.com/IAmTomShaw/f1-race-replay) as a presentation reference. No reference code has been copied. Attribute future adaptations and retain applicable licence notices.
