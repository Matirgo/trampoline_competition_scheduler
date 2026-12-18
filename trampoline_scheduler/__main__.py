"""Command line: python -m trampoline_scheduler [--data-dir data] [--output-dir DIR] [--settings FILE] [-v]"""

import argparse
import logging

from .pipeline import COMPETITORS_EXPORT, JUDGES_EXPORT, run
from .settings import load_settings


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="python -m trampoline_scheduler",
        description="Plan a trampoline competition from the TrampOnline exports: flights, timetable, judging panels, display and medals.",
    )
    parser.add_argument("--data-dir", default="data", help="Folder with the TrampOnline .xls files.")
    parser.add_argument("--output-dir", help="Where to write the output files (default: DATA_DIR/created_files).")
    parser.add_argument("--competitors", default=COMPETITORS_EXPORT, help="Competitor .xls file name.")
    parser.add_argument("--judges", default=JUDGES_EXPORT, help="Judge .xls file name.")
    parser.add_argument("--settings", help="Competition settings file (default: config/competition.toml).")
    parser.add_argument("--preferences", help="Organiser judge preferences: the app's Excel preferences sheet, or "
                                              "a CSV with Name, Club and pref_ columns (default: "
                                              "DATA_DIR/judge_preferences.csv or .xlsx, if it exists).")
    parser.add_argument("-v", "--verbose", action="store_true", help="Show debug output.")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(levelname)s %(name)s: %(message)s")

    result = run(args.data_dir, args.output_dir, args.competitors, args.judges,
                 settings=load_settings(args.settings), preferences_file=args.preferences)
    print(f"Wrote {len(result.people)} people and all outputs to {result.output_dir}")
    if not result.match_report.is_clean:
        print(f"{len(result.match_report.rows())} records need checking: see 08_Match_Report.csv")


if __name__ == "__main__":
    main()
