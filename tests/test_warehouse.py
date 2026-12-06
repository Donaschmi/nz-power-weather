from datetime import date, datetime

from nzpower.warehouse import load_nsp, load_prices, load_storage, load_wide_tp_file, upsert_weather


def _prices(con):
    return con.execute(
        "SELECT trading_date, trading_period, poc, price_nzd_mwh, price_status FROM raw.emi_final_prices "
        "ORDER BY ALL"
    ).fetchall()


def test_price_load_is_idempotent(con, fixtures):
    f = fixtures / "prices_monthly_sample.csv"
    assert load_prices(con, f, "F", "a.csv") == 5
    load_prices(con, f, "F", "a.csv")
    rows = _prices(con)
    assert len(rows) == 5
    assert rows[0] == (date(2026, 11, 1), 1, "ABY0111", 11.97, "F")


def test_interim_prices_never_overwrite_final_ones(con, fixtures, tmp_path):
    final = tmp_path / "final.csv"
    final.write_text(
        "TradingDate,TradingPeriod,PointOfConnection,DollarsPerMegawattHour\n2026-12-05,1,ABY0111,2.00\n"
    )
    load_prices(con, final, "F", "final.csv")
    load_prices(con, fixtures / "prices_interim_sample.csv", "I", "interim.csv")
    assert _prices(con) == [(date(2026, 12, 5), 1, "ABY0111", 2.0, "F")]


def test_final_file_replaces_the_whole_interim_day(con, fixtures, tmp_path):
    load_prices(con, fixtures / "prices_interim_sample.csv", "I", "interim.csv")
    assert len(_prices(con)) == 3
    final = tmp_path / "final.csv"
    final.write_text(
        "TradingDate,TradingPeriod,PointOfConnection,DollarsPerMegawattHour\n2026-12-05,1,ABY0111,1.10\n"
    )
    load_prices(con, final, "F", "final.csv")
    # Partition overwrite: periods missing from the new file are gone too.
    assert _prices(con) == [(date(2026, 12, 5), 1, "ABY0111", 1.1, "F")]


def test_wide_generation_file(con, fixtures):
    n = load_wide_tp_file(con, "raw.emi_generation", fixtures / "generation_md_sample.csv", "gen.csv")
    assert n == 3
    row = con.execute(
        "SELECT trading_date, gen_code, fuel_code, tp1, tp48, tp49 FROM raw.emi_generation ORDER BY 1 LIMIT 1"
    ).fetchone()
    assert row == (date(2026, 10, 1), "aratiatia", "Hydro", 8270.0, 8340.0, None)


def test_wide_grid_export_file(con, fixtures):
    load_wide_tp_file(con, "raw.emi_grid_export", fixtures / "grid_export_sample.csv", "gx.csv")
    load_wide_tp_file(con, "raw.emi_grid_export", fixtures / "grid_export_sample.csv", "gx.csv")
    sql = "SELECT count(*), max(status), min(generation_type) FROM raw.emi_grid_export"
    assert con.execute(sql).fetchone() == (5, "F", "GN")


def test_wide_file_with_missing_columns_loads_nulls(con, tmp_path):
    f = tmp_path / "old.csv"
    f.write_text(
        "POC_Code,Nwk_Code,Gen_Code,Fuel_Code,Tech_Code,Trading_Date,TP1,TP2\nX,N,g,Hydro,Hydro,2020-01-01,1,2\n"
    )
    load_wide_tp_file(con, "raw.emi_generation", f, "old.csv")
    assert con.execute("SELECT site_code, tp2, tp3 FROM raw.emi_generation").fetchone() == (None, 2.0, None)


def test_nsp_load_converts_coordinates_and_fully_refreshes(con, fixtures):
    load_nsp(con, fixtures / "nsp_sample.csv", "nsp.csv")
    n = load_nsp(con, fixtures / "nsp_sample.csv", "nsp.csv")
    assert con.execute("SELECT count(*) FROM raw.emi_network_supply_points").fetchone()[0] == n == 6
    lat, lon, island = con.execute(
        "SELECT latitude, longitude, island FROM raw.emi_network_supply_points WHERE poc = 'HLY2201'"
    ).fetchone()
    assert round(lat, 1) == -37.5 and round(lon, 1) == 175.2 and island == "NI"


def test_storage_load(con, fixtures):
    n = load_storage(con, fixtures / "storage_taupo_sample.csv", "TPO", "NI", "Taupo", "20251231")
    assert n == 6
    assert con.execute(
        "SELECT max(observed_date), max(active_storage_mm3) FROM raw.emi_hydro_storage"
    ).fetchone() == (date(2025, 9, 13), 568.693)


def test_weather_upsert_replaces_overlapping_hours(con):
    row = {"point_id": "akl", "source": "archive", "valid_at": datetime(2026, 1, 1), "temperature_2m": 20.0}
    upsert_weather(con, [row])
    upsert_weather(con, [{**row, "temperature_2m": 21.0}, {**row, "temperature_2m": 21.5}])
    sql = "SELECT count(*), max(temperature_2m) FROM raw.openmeteo_weather"
    assert con.execute(sql).fetchone() == (1, 21.5)
