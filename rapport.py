"""Le tableau de bord de l'observatoire, tiré de l'entrepôt : python rapport.py"""
import duckdb

con = duckdb.connect("var/warehouse.duckdb", read_only=True)
q = lambda sql: con.execute(sql).fetchall()

print("OBSERVATOIRE MACROÉCONOMIQUE DU MAROC")
print("=" * 60)

print("\nDirham (Bank Al-Maghrib, cours virement moyen)")
for serie, first, last, d0, d1 in q("""
    SELECT series_id, arg_min(value, period), arg_max(value, period), min(period), max(period)
    FROM observations_latest WHERE series_id IN ('FX_EUR_MAD', 'FX_USD_MAD') GROUP BY 1 ORDER BY 1"""):
    print(f"  {serie[3:6]}/MAD  {first:.4f} le {d0}  ->  {last:.4f} le {d1}  ({(last / first - 1) * 100:+.2f} %)")

print("\nPrix à la consommation (HCP)")
for serie, period, value in q("""
    SELECT series_id, period, value FROM observations_latest
    WHERE series_id IN ('CPI_TOTAL', 'NOTE_DIV_ENSEMBLE') ORDER BY series_id, period"""):
    print(f"  {serie:<18} {period:%Y-%m}  {value:6.1f}")
revised = q("SELECT count(*) FROM (SELECT series_id, period FROM observations GROUP BY ALL HAVING count(*) > 1)")[0][0]
print(f"  chiffres révisés par la source et gardés en plusieurs versions : {revised}")

print("\nInflation 2025 (Banque mondiale, %)")
for serie, value in q("""
    SELECT series_id, value FROM observations_latest
    WHERE series_id LIKE 'WB_FP.CPI.TOTL.ZG_%' AND year(period) = 2025 ORDER BY value"""):
    print(f"  {serie[-3:]}  {value:6.1f}" + ("   <- Maroc" if serie.endswith("MAR") else ""))
    
print("\nLots d'ingestion")
for source, n, ok, rows in q("""
    SELECT source, count(*), count(*) FILTER (WHERE status = 'chargé'), sum(rows_loaded)
    FROM ingestion_batches GROUP BY 1 ORDER BY 1"""):
    print(f"  {source:<10} {n:>3} lots, {ok:>3} chargés, {rows:>5} lignes")
failed = q("SELECT count(*) FROM ingestion_batches WHERE status IN ('échec', 'quarantaine')")[0][0]
print(f"\nLots en échec ou en quarantaine : {failed}")

