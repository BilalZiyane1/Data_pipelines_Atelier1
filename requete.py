"""Interroge l'entrepôt : python requete.py "SELECT ..." """
import sys

import duckdb
import pandas as pd

pd.set_option("display.width", 160)
pd.set_option("display.max_columns", 12)
con = duckdb.connect("var/warehouse.duckdb", read_only=True)
print(con.execute(sys.argv[1]).fetchdf().to_string(index=False))