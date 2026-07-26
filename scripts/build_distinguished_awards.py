"""Precompute the Early-10 and First-Time Distinguished awards for a program year.

Run this offline, not from the Streamlit app. It reads the snapshot CSVs that
testdata/download.sh pulls from the Toastmasters dashboard and writes a single
small table that utils/metrics.py reads at runtime, so the app never has to
fetch ~67 dashboard files on a rerun.

    ./testdata/download.sh 2025 2026 91 clubperformance weekly
    ./testdata/download.sh 2024 2025 91 clubperformance yearend   # and 23-24, 22-23
    python scripts/build_distinguished_awards.py 2025-2026

Re-run when the program year rolls over, or mid-year to refresh standings.
"""

import os
import sys

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from utils.metrics import assign_grouping  # noqa: E402

REPO_ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SNAPSHOT_DIR = os.path.join(REPO_ROOT, "testdata", "clubperformance")
OUTPUT_DIR = os.path.join(REPO_ROOT, "testdata", "derived")

# D = Distinguished, S = Select, P = President's, M = Smedley.
# M is new in 2025-2026 and does not appear in earlier years.
DISTINGUISHED_CODES = {"D", "S", "P", "M"}

TOP_N_PER_GROUP = 10
LOOKBACK_YEARS = 3


def load_snapshot(path):
    """Read one dashboard export into a normalised frame."""
    df = pd.read_csv(path, dtype=str, encoding="utf-8-sig")

    # The last row of every export is a footer ("Month of Jun, As of ...").
    df = df[df["Club Name"].notna()].copy()

    df["Club Number"] = df["Club Number"].astype(str).str.strip().str.zfill(8)
    df["Club Name"] = df["Club Name"].str.strip()
    for col in ("Goals Met", "Active Members", "Mem. Base"):
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0).astype(int)
    df["Club Distinguished Status"] = (
        df["Club Distinguished Status"].fillna("").str.strip().str.upper()
    )
    return df


def snapshots_for(program_year):
    """All snapshots for a program year, oldest first, keyed by as-of date."""
    folder = os.path.join(SNAPSHOT_DIR, program_year)
    if not os.path.isdir(folder):
        raise SystemExit(
            f"No snapshots at {folder}. Run testdata/download.sh for {program_year} first."
        )
    paths = sorted(f for f in os.listdir(folder) if f.endswith(".csv"))
    return [(f[:-4], load_snapshot(os.path.join(folder, f))) for f in paths]


def meets_distinguished_criteria(df):
    """The Toastmasters Distinguished bar: 5+ DCP goals AND the membership requirement.

    We derive this rather than reading 'Club Distinguished Status' because the
    dashboard leaves that column blank for every club until April, which makes it
    useless for detecting who got there *early*.
    """
    return (df["Goals Met"] >= 5) & (
        (df["Active Members"] >= 20) | (df["Active Members"] - df["Mem. Base"] >= 5)
    )


def first_qualifying(snapshots):
    """Each club's earliest qualifying date and its goal count on that date."""
    first = {}
    for as_of, df in snapshots:
        qualified = df[meets_distinguished_criteria(df)]
        for club_number, goals in zip(qualified["Club Number"], qualified["Goals Met"]):
            first.setdefault(club_number, (as_of, goals))
    return first


def compute_early_awards(snapshots, final):
    """Top N per club-size group, ranked by who got there first. Hard cap at N."""
    first = first_qualifying(snapshots)

    ranked = final[final["Club Number"].isin(first)][
        ["Club Number", "Club Name", "Group", "Club Group"]
    ].copy()
    ranked["First Qualifying Date"] = ranked["Club Number"].map(lambda c: first[c][0])
    ranked["Goals At Qualifying"] = ranked["Club Number"].map(lambda c: first[c][1])

    # Earliest wins; ties broken by how decisively the club cleared the bar, then
    # by club number purely so the output is deterministic.
    ranked = ranked.sort_values(
        ["Group", "First Qualifying Date", "Goals At Qualifying", "Club Number"],
        ascending=[True, True, False, True],
    )
    ranked["Group Rank"] = ranked.groupby("Group").cumcount() + 1

    warn_on_arbitrary_cut(ranked)
    return ranked[ranked["Group Rank"] <= TOP_N_PER_GROUP]


def warn_on_arbitrary_cut(ranked):
    """Flag any group whose 10th and 11th clubs are indistinguishable on the data.

    If that happens the award is being decided by club number alone, which is not
    defensible; the fix is a finer snapshot cadence, not a different tie-break.
    """
    for group, rows in ranked.groupby("Group"):
        if len(rows) <= TOP_N_PER_GROUP:
            continue
        last_in = rows.iloc[TOP_N_PER_GROUP - 1]
        first_out = rows.iloc[TOP_N_PER_GROUP]
        if (
            last_in["First Qualifying Date"] == first_out["First Qualifying Date"]
            and last_in["Goals At Qualifying"] == first_out["Goals At Qualifying"]
        ):
            print(
                f"  WARNING: {group} cut is arbitrary - {last_in['Club Name']} is in and "
                f"{first_out['Club Name']} is out on club number alone "
                f"(both {last_in['First Qualifying Date']}, "
                f"{last_in['Goals At Qualifying']} goals)"
            )


def compute_first_time(final, program_year):
    """Clubs distinguished this year but in none of the prior LOOKBACK_YEARS.

    A club with no prior-year row at all (newly chartered) counts as first-time.
    """
    start = int(program_year.split("-")[0])
    previously = set()
    for offset in range(1, LOOKBACK_YEARS + 1):
        year = f"{start - offset}-{start - offset + 1}"
        folder = os.path.join(SNAPSHOT_DIR, year)
        if not os.path.isdir(folder):
            raise SystemExit(
                f"Missing history for {year}. Run: testdata/download.sh "
                f"{start - offset} {start - offset + 1} 91 clubperformance yearend"
            )
        # The latest snapshot on hand is the year-end standing.
        latest = sorted(f for f in os.listdir(folder) if f.endswith(".csv"))[-1]
        df = load_snapshot(os.path.join(folder, latest))
        previously |= set(
            df.loc[
                df["Club Distinguished Status"].isin(DISTINGUISHED_CODES), "Club Number"
            ]
        )

    distinguished_now = final[
        final["Club Distinguished Status"].isin(DISTINGUISHED_CODES)
    ]
    return set(distinguished_now["Club Number"]) - previously


def main():
    program_year = sys.argv[1] if len(sys.argv) > 1 else "2025-2026"

    snapshots = snapshots_for(program_year)
    print(f"{program_year}: {len(snapshots)} snapshots, "
          f"{snapshots[0][0]} to {snapshots[-1][0]}")

    final = assign_grouping(snapshots[-1][1].copy())

    early = compute_early_awards(snapshots, final)
    first_time = compute_first_time(final, program_year)

    out = final[["Club Number", "Club Name", "Group", "Club Group"]].copy()
    out = out.merge(
        early[["Club Number", "First Qualifying Date", "Group Rank"]],
        on="Club Number",
        how="left",
    )
    out["Early10_Distinguished"] = out["Group Rank"].notna().astype(int)
    out["FirstTime_Distinguished"] = out["Club Number"].isin(first_time).astype(int)

    out = out[
        (out["Early10_Distinguished"] == 1) | (out["FirstTime_Distinguished"] == 1)
    ].sort_values(["Group", "Group Rank", "Club Name"])

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    path = os.path.join(OUTPUT_DIR, f"distinguished_awards_{program_year}.csv")
    out.to_csv(path, index=False)

    print(f"\nEarly-10 awards: {int(out['Early10_Distinguished'].sum())}")
    for group, rows in early.groupby("Club Group", sort=False):
        print(f"  {group}: {len(rows)}")
    print(f"First-time distinguished: {int(out['FirstTime_Distinguished'].sum())}")
    print(f"\nWrote {path} ({len(out)} rows)")


if __name__ == "__main__":
    main()
