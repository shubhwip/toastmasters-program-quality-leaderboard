## Test Data
Test data is downloaded from Toastmasters International Dashboard for following years
- 2022-2023
- 2023-2024
- 2024-2025
- 2025-2026

Snapshots are named by their as-of date (`YYYY-MM-DD.csv`) under
`<report_type>/<startyear>-<endyear>/`.

## Run Download Script
```
chmod +x download.sh
```

### Download Specific Reports
#### Usage: ./download.sh \<startyear\> \<endyear\> \<district_number\> \<report_type\> [cadence]

Cadence is `weekly` (default), `monthly`, `yearend`, or `settled`.

```
./download.sh 2025 2026 91 clubperformance weekly
./download.sh 2024 2025 91 clubperformance settled
./download.sh 2024 2025 91 districtperformance monthly
```

Re-runs skip snapshots already on disk, so it is safe to run repeatedly during a
program year to top up the series.

### Use `settled` for finished years

Toastmasters keeps adjusting a program year's records after 30 June -- late award
credits, charters and suspensions all land afterwards. D91's 2025-2026 President's
Distinguished count was 15 on 30 June and 16 by late July. So the 06/30 snapshot is
*not* the final standing for a completed year; `settled` asks for the standing as it
is now and files it under its real as-of date, which keeps it sorting last.

`scripts/build_distinguished_awards.py` treats the chronologically last snapshot in a
folder as that year's final standing, so a `settled` file is picked up automatically.

### Why the as-of date is sent twice

The dashboard expects the date in **both** the 3rd and 4th tilde-separated fields of
the `report` parameter. Passing it in only one field (or neither) is not an error --
the dashboard silently returns the *latest* snapshot instead. An earlier version of
this script left the 4th field empty, so every file it produced was the same year-end
snapshot regardless of the requested date.

## Derived data

`derived/distinguished_awards_<year>.csv` is generated from these snapshots by
`scripts/build_distinguished_awards.py` and read by the app at runtime. Regenerate it
after downloading new snapshots:

```
python scripts/build_distinguished_awards.py 2025-2026
```

