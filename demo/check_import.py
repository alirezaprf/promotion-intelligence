"""Check reordered CSV headers and rollback on a disposable PostgreSQL instance."""

import csv
from pathlib import Path
from tempfile import TemporaryDirectory

import psycopg2

from import_csv import TABLES, load


def check(cursor, folder):
    # Derive tiny, header-only inputs from the schema without keeping the tables.
    cursor.execute("SAVEPOINT headers")
    cursor.execute(Path(__file__).with_name("raw.sql").read_text(encoding="utf-8"))
    for stem, table in TABLES.items():
        cursor.execute(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = 'raw' AND table_name = %s ORDER BY ordinal_position DESC",
            (table,),
        )
        with (folder / f"{stem}.csv").open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow([name.upper() for name, in cursor.fetchall()])
            if stem == "causal_data":
                writer.writerow(["0", "A", 9, 2, 123])
    cursor.execute("ROLLBACK TO SAVEPOINT headers")
    load(cursor, folder)
    cursor.execute("SELECT product_id, store_id, week_no, display, mailer FROM raw.causal_data")
    assert cursor.fetchall() == [(123, 2, 9, "A", "0")]


if __name__ == "__main__":
    with TemporaryDirectory() as tmp, psycopg2.connect("") as connection:
        with connection.cursor() as cursor:
            check(cursor, Path(tmp))
        connection.rollback()
