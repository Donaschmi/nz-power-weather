from nzpower.publish import dump_raw, load_raw
from nzpower.warehouse import load_prices


def test_dump_and_restore_round_trip(con, fixtures, tmp_path):
    load_prices(con, fixtures / "prices_monthly_sample.csv", "F", "a.csv")
    con.execute("create schema snapshots")
    con.execute("create table snapshots.snap_nodes as select 'OTA2201' as poc, 1 as v")
    con.close()  # the helpers open their own connection

    dump_raw(tmp_path / "dump")
    assert (tmp_path / "dump" / "raw__emi_final_prices.parquet").exists()
    assert (tmp_path / "dump" / "snapshots__snap_nodes.parquet").exists()

    load_raw(tmp_path / "dump")
    load_raw(tmp_path / "dump")  # idempotent
    import duckdb

    from nzpower.config import warehouse_path

    c = duckdb.connect(str(warehouse_path()))
    assert c.execute("select count(*) from raw.emi_final_prices").fetchone()[0] == 5
    assert c.execute("select * from snapshots.snap_nodes").fetchall() == [("OTA2201", 1)]
