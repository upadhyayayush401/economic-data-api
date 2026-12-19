"""Load World Bank data into the database.

From the World Bank API (needs internet):
    python scripts/load_data.py

From CSV files downloaded at data.worldbank.org (works offline):
    python scripts/load_data.py --csv API_FP.CPI.TOTL.ZG_DS2_en_csv_v2.csv

Safe to run repeatedly: existing rows are updated, never duplicated.
"""

import argparse
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import etl  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--countries", nargs="+", default=list(etl.DEFAULT_COUNTRIES),
                        help="ISO3 codes (default: %(default)s)")
    parser.add_argument("--indicators", nargs="+", default=list(etl.DEFAULT_INDICATORS),
                        help="World Bank indicator codes (default: %(default)s)")
    parser.add_argument("--start-year", type=int, default=1990)
    parser.add_argument("--end-year", type=int, default=date.today().year)
    parser.add_argument("--csv", nargs="+", type=Path, metavar="FILE",
                        help="load these World Bank CSV downloads instead of calling the API")
    args = parser.parse_args()

    Base.metadata.create_all(bind=engine)
    records: list[etl.Record] = []

    if args.csv:
        for path in args.csv:
            found = etl.parse_worldbank_wide_csv(path, args.countries, args.start_year, args.end_year)
            print(f"{path.name}: {len(found)} values")
            records.extend(found)
    else:
        for indicator in args.indicators:
            try:
                found = etl.fetch_worldbank(args.countries, indicator, args.start_year, args.end_year)
            except Exception as exc:  # network down, blocked, API error
                print(f"Could not fetch {indicator}: {exc}", file=sys.stderr)
                print("Tip: download the CSV from data.worldbank.org and use --csv instead.", file=sys.stderr)
                return 1
            print(f"{indicator}: {len(found)} values")
            records.extend(found)

    with SessionLocal() as db:
        inserted, updated = etl.upsert_records(db, records)
    print(f"Done. {inserted} inserted, {updated} updated.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
