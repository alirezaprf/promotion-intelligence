"""Load a local eight-file Complete Journey extract into a fresh PostgreSQL database."""

import argparse
import csv
from pathlib import Path

import psycopg2
from psycopg2 import sql

TABLES = {
    "transaction_data": "transactions",
    "causal_data": "causal_data",
    "product": "product",
    "hh_demographic": "hh_demographic",
    "campaign_desc": "campaign_desc",
    "campaign_table": "campaign_table",
    "coupon": "coupon",
    "coupon_redempt": "coupon_redempt",
}


def load(cursor, folder):
    cursor.execute(Path(__file__).with_name("raw.sql").read_text(encoding="utf-8"))
    for stem, table in TABLES.items():
        relation = sql.Identifier("raw", table)
        cursor.execute(sql.SQL("SELECT * FROM {} LIMIT 0").format(relation))
        expected = sorted(field.name for field in cursor.description)
        with (folder / f"{stem}.csv").open(encoding="utf-8-sig", newline="") as stream:
            fields = [name.strip().lower() for name in next(csv.reader(stream), [])]
            if sorted(fields) != expected:
                raise ValueError(f"{stem}.csv requires these headers in any order: {expected}")
            stream.seek(0)
            command = sql.SQL("COPY {} ({}) FROM STDIN WITH (FORMAT CSV, HEADER TRUE)").format(
                relation, sql.SQL(", ").join(map(sql.Identifier, fields))
            )
            cursor.copy_expert(command.as_string(cursor), stream)
        print(f"Loaded {stem}.csv")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    # libpq uses PGHOST, PGPORT, PGDATABASE, PGUSER and PGPASSWORD.
    with psycopg2.connect("") as connection, connection.cursor() as cursor:
        load(cursor, args.folder)
