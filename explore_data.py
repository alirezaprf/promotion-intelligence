"""One-command data exploration: profile every table and analyse how they connect.

This is a thin orchestrator around the reusable modules. It never modifies the
raw files. Run it with::

    uv run python explore_data.py --data-dir data --output-dir artifacts
    uv run python explore_data.py --skip-profile   # reuse an existing profile

Outputs (under the output directory):

    reports/data_analysis.md    per-table profile (rows, columns, missingness, ranges)
    reports/relationships.md    join keys, overlap/coverage, cardinality, ERD
    reports/data_dictionary.md  column-by-column dictionary with descriptions
    metrics/data_profile.json   machine-readable profile
"""

from __future__ import annotations

import argparse
from pathlib import Path

from promo_intelligence import data_analysis, relationships


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--output-dir", type=Path, default=Path("artifacts"))
    parser.add_argument("--chunk-size", type=int, default=200_000)
    parser.add_argument(
        "--skip-profile",
        action="store_true",
        help="Skip the full chunked profile scan and reuse an existing data_profile.json.",
    )
    parser.add_argument(
        "--skip-grain",
        action="store_true",
        help="Skip the composite-key grain check (saves one scan of the big tables).",
    )
    args = parser.parse_args()

    profile_path = args.output_dir / "metrics" / "data_profile.json"
    if args.skip_profile:
        if not profile_path.exists():
            raise FileNotFoundError(
                f"{profile_path} not found; run without --skip-profile first."
            )
        print(f"[1/2] Reusing existing profile: {profile_path}")
    else:
        print("[1/2] Profiling all tables (chunked, read-only) ...")
        data_analysis.analyze(args.data_dir, args.output_dir, args.chunk_size)

    print("[2/2] Analysing joins and building the data dictionary ...")
    relationships.analyze_and_report(
        args.data_dir, args.output_dir, args.chunk_size, skip_grain=args.skip_grain
    )
    print("Done. Inspect artifacts/reports/ to understand the data.")


if __name__ == "__main__":
    main()
