# Distinguished Awards: Early-10 and First-Time

How the two Excellence Champions awards are computed, and the dashboard quirks that
shape the design. Written for whoever maintains this next.

| Award | Points | Meaning |
| ----- | ----- | ----- |
| `Early10_Distinguished` | 30 | Among the first 10 clubs **in its size group** to meet the Distinguished criteria |
| `FirstTime_Distinguished` | 20 | Distinguished this year, and in none of the previous three |

Both feed the Excellence Champions tier total in `prepare_excellence_champions_data()`
([utils/helpers.py](../utils/helpers.py)).

---

## Three things about the dashboard you need to know

These are not obvious, and each one caused a bug. They are the reason the pipeline is
shaped the way it is.

### 1. The as-of date must be sent twice

The export URL looks like this:

```
https://dashboards.toastmasters.org/2025-2026/export.aspx
  ?type=CSV&report=clubperformance~91~MM/DD/YYYY~MM/DD/YYYY~2025-2026
                   ^report type  ^district ^as-of      ^as-of again
```

The date goes in **both** the 3rd and 4th tilde fields. Sending it in only one -- or
neither -- is not an error: the dashboard silently returns the *latest* snapshot.

An earlier `download.sh` left the 4th field empty, so every file it wrote was the same
year-end snapshot. All 12 committed "quarterly" files were byte-identical, and nobody
noticed because they all looked like plausible data.

### 2. `Club Distinguished Status` is blank until April

This column cannot tell you who got Distinguished early, because it is empty for every
club until roughly April, then populates in bulk:

| Month | Clubs with a status | Clubs actually meeting the criteria |
| ----- | ----- | ----- |
| Jul-Mar | 0 | 1 rising to 80 |
| Apr | 71 | 70 |
| Jun | 109 | 103 |

Verified in both 2025-2026 and 2024-2025, so it is the dashboard's normal behaviour,
not a one-off. Early detection therefore derives Distinguished status from the
underlying DCP data instead:

```python
Goals Met >= 5 AND (Active Members >= 20 OR Active Members - Mem. Base >= 5)
```

That is the official Toastmasters Distinguished bar: five DCP goals plus the
membership requirement. `Club Distinguished Status` is still used for the *first-time*
award, where only the year-end answer matters.

### 3. A program year keeps changing after 30 June

Late award credits, charters and suspensions land for months afterwards. D91's
2025-2026 President's Distinguished count was 15 on 30 June and 16 by 24 July --
Medidata EMEA finalised late.

So **30 June is not the final standing**. Use `download.sh ... settled`, which requests
the current standing and files it under its real as-of date. The build script treats
the chronologically last snapshot in a folder as final, so a settled file is picked up
automatically.

### Status codes

`D` Distinguished · `S` **Select** Distinguished · `P` President's Distinguished ·
`M` **Smedley** Distinguished

`S` is Select, not Smedley. Smedley is `M`, which is new in 2025-2026 and appears in no
earlier year. Code that treats `S` as Smedley both over-scores 28 Select clubs and
gives the 31 genuine Smedley clubs nothing.

---

## Pipeline

Precomputed offline, read at runtime. The awards need ~65 snapshots spanning four
program years; fetching those on a Streamlit rerun would make every page load crawl.

```
testdata/download.sh                    → testdata/clubperformance/<year>/<YYYY-MM-DD>.csv
scripts/build_distinguished_awards.py   → testdata/derived/distinguished_awards_<year>.csv
utils/metrics.py (cached read)          → early_distinguished_scores()
                                          first_time_distinguished_scores()
utils/helpers.py                        → merged into Excellence Champions
```

### Regenerating

```bash
# Current year: weekly snapshots (Mondays + every month-end)
./testdata/download.sh 2025 2026 91 clubperformance weekly

# Completed years: settled standing, for the first-time lookback
./testdata/download.sh 2024 2025 91 clubperformance settled
./testdata/download.sh 2023 2024 91 clubperformance settled
./testdata/download.sh 2022 2023 91 clubperformance settled

python scripts/build_distinguished_awards.py 2025-2026
```

Downloads are incremental -- existing snapshots are skipped -- so it is safe to re-run
mid-year to top up the series. Only the small derived CSV needs to be read by the app;
if the snapshots are too bulky to commit, the derived file is the one that matters.

### Why weekly rather than monthly

Resolution decides the ranking. At monthly resolution the top-10 cut landed in the
middle of a tie in all three contested groups -- January alone had 24 Powerhouse clubs
qualify at once -- so the award was effectively decided by club number, i.e. "older
club wins". At weekly resolution every group's cut separates on real data and the
club-number fallback never fires.

The month-ends are unioned in because the weekly series stops at 06-29, and at least
one club crosses the line on 30 June.

### Ranking and ties

Within each size group, clubs sort by:

1. earliest qualifying date
2. `Goals Met` on that date, descending -- how decisively they cleared the bar
3. club number, ascending -- for deterministic output only

Top 10 per group, hard cap. `warn_on_arbitrary_cut()` prints a warning if ranks 10 and
11 are identical on both date and goals, because the award would then rest on club
number alone. If that fires, the fix is a finer snapshot cadence, not a different
tie-break. It currently does not fire for any group.

---

## 2025-2026 results

**Early-10 — 33 clubs.** Earliest: Sustainable Speakers Online (2025-07-31), City
Limits Speakers (08-11), London Victorians (09-29).

| Group | Awarded | Qualified all year |
| ----- | ----- | ----- |
| Spark | 3 | 3 |
| Rising Stars | 10 | 31 |
| Powerhouse | 10 | 54 |
| Pinnacle | 10 | 18 |

**First-time — 10 of 110 distinguished clubs**, heavily skewed small: 7 Rising Stars,
2 Spark, 1 Powerhouse, **zero Pinnacle**. One newly chartered (UK Speakers and
Leaders); two more are recent charters distinguishing in their first full year.

### Spark clubs award 3, not 10

Only three Spark clubs met the Distinguished criteria all year, so the group cannot
fill its ten places. This is a property of the rule, not a bug: the
`>= 20 members OR +5 net growth` half of the TI requirement is hard for a club with
fewer than 16 members to satisfy at all. Worth deciding whether Spark should have its
own threshold -- the current setup quietly excludes the group the incentive is most
meant to help.

### Deviation from the published rules

[README.md](../README.md) describes Early-10 as "the first 10 clubs to reach
Distinguished status" district-wide. This implementation awards the first 10 **per size
group**, a deliberate choice: district-wide, large clubs dominate almost completely --
no Spark club qualifies before February, and the district-wide top 10 was 7/10
Powerhouse and Pinnacle. Per-group is consistent with how the rest of the program is
grouped for fairness.

---

## Gotchas for whoever edits this

- **`Club Number` types are inconsistent.** The raw CSV has zero-padded 8-character
  text (`"00005774"`); `helpers.py` uses `int`; `get_quarter_delta` coerces to
  uppercase string. The build script normalises to padded string internally and the
  reader casts to `int` on the way out. Convert at merge boundaries only.
- **Every export has a footer row** (`Month of Jun, As of 07/24/2026`) that survives as
  a junk row unless filtered on `Club Name`.
- **A missing derived CSV degrades to zero**, it does not raise. If awards are
  unexpectedly 0 across the board, check the file exists before debugging the merge.
- **The raw export's column names differ** from the Drive-hosted variant the app
  normally loads: the export has `Level 4s, Level 5s, or DTM award` and no `Net Growth`
  or `CSP` column.
