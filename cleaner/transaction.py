import csv

input_file = "data/transaction_data.csv"
output_file = "data/transaction_data_clean.csv"

expected_columns = [
    "household_key",
    "BASKET_ID",
    "DAY",
    "PRODUCT_ID",
    "QUANTITY",
    "SALES_VALUE",
    "STORE_ID",
    "RETAIL_DISC",
    "TRANS_TIME",
    "WEEK_NO",
    "COUPON_DISC",
    "COUPON_MATCH_DISC"
]

bad_rows = 0
fixed_rows = 0

with open(input_file, "r", newline="", encoding="utf-8") as infile, \
     open(output_file, "w", newline="", encoding="utf-8") as outfile:

    reader = csv.reader(infile)
    writer = csv.writer(outfile)

    header = next(reader)
    writer.writerow(expected_columns)

    for row in reader:
        if len(row) == 12:
            writer.writerow(row)

        elif len(row) > 12:
            # keep first 12 fields only
            writer.writerow(row[:12])
            fixed_rows += 1

        else:
            # skip incomplete rows
            bad_rows += 1

print("Cleaning finished")
print("Fixed rows:", fixed_rows)
print("Skipped rows:", bad_rows)
print("Output:", output_file)