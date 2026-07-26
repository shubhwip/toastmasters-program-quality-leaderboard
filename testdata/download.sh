#!/bin/bash

# Usage: ./download.sh <startyear> <endyear> <district_number> <report_type> [cadence]
# Example: ./download.sh 2025 2026 91 clubperformance weekly
#
# cadence:
#   weekly  - every Monday of the program year, plus all 12 month-ends (default)
#   monthly - the 12 month-ends only
#   yearend - the single 06/30 snapshot
#   settled - the current standing for that year, whenever it is asked for
#
# Prefer `settled` over `yearend` for a program year that has already finished.
# Toastmasters keeps adjusting a year's records after 30 June (late award credits,
# charters and suspensions), so the 06/30 snapshot is not the final word: D91's
# 2025-2026 President's Distinguished count went from 15 on 30 June to 16 by late
# July. `settled` is stored under its real as-of date, so it always sorts last.
#
# NOTE: the dashboard needs the as-of date in BOTH the 3rd and 4th tilde fields.
# Sending it in only one (or neither) silently returns the latest snapshot instead,
# which is why every file downloaded by earlier versions of this script was identical.

set -e

startyear="$1"
endyear="$2"
district_number="$3"
report_type="$4"
cadence="${5:-weekly}"

if [[ -z "$startyear" || -z "$endyear" || -z "$district_number" || -z "$report_type" ]]; then
    echo "Usage: $0 <startyear> <endyear> <district_number> <report_type> [weekly|monthly|yearend]"
    exit 1
fi

folder="${report_type}/${startyear}-${endyear}"
mkdir -p "$folder"

base_url="https://dashboards.toastmasters.org/${startyear}-${endyear}/export.aspx?type=CSV&report=${report_type}~${district_number}"

# `settled` is a single request with an empty date pair, which returns the standing as
# it is right now. Its as-of date is not known until the file comes back, so the name
# is taken from the footer the dashboard writes on the last line.
if [[ "$cadence" == "settled" ]]; then
    tmp=$(mktemp)
    curl -sSL "${base_url}~~~${startyear}-${endyear}" -o "$tmp"
    as_of=$(tail -1 "$tmp" | sed -n 's/.*As of \([0-9]\{2\}\)\/\([0-9]\{2\}\)\/\([0-9]\{4\}\).*/\3-\1-\2/p')
    if [[ -z "$as_of" ]]; then
        rm -f "$tmp"
        echo "Could not read an 'As of' date from the response; aborting." >&2
        exit 1
    fi
    outfile="${folder}/${as_of}.csv"
    mv "$tmp" "$outfile"
    echo "Downloaded settled standing as of $as_of -> $outfile"
    exit 0
fi

# Emit the as-of dates for the requested cadence, one MM/DD/YYYY per line.
dates=$(python3 - "$startyear" "$endyear" "$cadence" <<'PY'
import calendar, datetime, sys

start, end, cadence = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]

# A Toastmasters program year runs July (start) through June (end).
month_ends = []
for month in list(range(7, 13)) + list(range(1, 7)):
    year = start if month >= 7 else end
    month_ends.append(datetime.date(year, month, calendar.monthrange(year, month)[1]))

if cadence == "yearend":
    wanted = month_ends[-1:]
elif cadence == "monthly":
    wanted = month_ends
elif cadence == "weekly":
    # Every Monday in the year, unioned with the month-ends. The month-ends matter:
    # the weekly series stops before 06/30, and clubs do cross thresholds on that day.
    first, last = month_ends[0].replace(day=1), month_ends[-1]
    day = first + datetime.timedelta(days=(7 - first.weekday()) % 7)
    weeks = []
    while day <= last:
        weeks.append(day)
        day += datetime.timedelta(days=7)
    wanted = sorted(set(weeks) | set(month_ends))
else:
    sys.exit("unknown cadence: " + cadence)

for d in wanted:
    print(d.strftime("%m/%d/%Y"))
PY
)

count=0
skipped=0
while read -r as_of; do
    [[ -z "$as_of" ]] && continue
    outfile="${folder}/$(echo "$as_of" | awk -F/ '{print $3"-"$1"-"$2}').csv"

    # Re-runs are incremental: an existing non-empty snapshot is immutable history.
    if [[ -s "$outfile" ]]; then
        skipped=$((skipped + 1))
        continue
    fi

    url="${base_url}~${as_of}~${as_of}~${startyear}-${endyear}"
    echo "Downloading $as_of -> $outfile"
    curl -sSL "$url" -o "$outfile"
    count=$((count + 1))
done <<< "$dates"

echo "Downloaded $count snapshot(s), skipped $skipped already present, into $folder"
