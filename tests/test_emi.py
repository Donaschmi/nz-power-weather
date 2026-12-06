from datetime import date

from nzpower import emi

P = "Datasets/Wholesale/DispatchAndPricing/FinalEnergyPrices"


def test_parse_blob_list_reads_names_and_continuation(fixtures):
    names, marker = emi.parse_blob_list((fixtures / "blob_list_sample.xml").read_text(encoding="utf-8"))
    assert names == [f"{P}/20261203_FinalEnergyPrices.csv", f"{P}/20261204_FinalEnergyPrices_I.csv"]
    assert marker == "2!abc"


def test_final_file_wins_over_interim_for_the_same_day():
    names = [
        f"{P}/20261202_FinalEnergyPrices_I.csv",
        f"{P}/20261202_FinalEnergyPrices.csv",
        f"{P}/20261203_FinalEnergyPrices_I.csv",
        f"{P}/ByMonth/202611_FinalEnergyPrices.csv",
        f"{P}/20261101_FinalEnergyPrices.csv",
    ]
    files = emi.pick_daily_price_files(names, since=date(2026, 12, 1))
    assert [(f.trading_date, f.status) for f in files] == [
        (date(2026, 12, 2), "F"),
        (date(2026, 12, 3), "I"),
    ]


def test_only_the_newest_storage_release_is_used():
    base = "Datasets/Environment/HydrologicalModellingDataset"
    names = [
        f"{base}/3_StorageAndSpill_20241231/3_1_Storage/SI_TKA_Storage_LakeTekapo.csv",
        f"{base}/3_StorageAndSpill_20251231/3.1_Storage/SI_TKA_Storage_LakeTekapo.csv",
        f"{base}/3_StorageAndSpill_20251231/3.1_Storage/NI_TPO_Storage_LakeTaupo.csv",
        f"{base}/3_StorageAndSpill_20251231/3.1_Storage/FileIndex_Storage.csv",
        f"{base}/3_StorageAndSpill_20251231/3.2_Spill/SI_TKA_Spill_LakeTekapoGate17.csv",
    ]
    files = emi.pick_storage_files(names)
    assert [(f.release, f.island, f.lake_code, f.lake_name) for f in files] == [
        ("20251231", "SI", "TKA", "Tekapo"),
        ("20251231", "NI", "TPO", "Taupo"),
    ]


def test_latest_nsp_table():
    d = "Datasets/Wholesale/MappingsAndGeospatial/NetworkSupplyPointsTable"
    names = [f"{d}/20261204_NetworkSupplyPointsTable.csv", f"{d}/20261205_NetworkSupplyPointsTable.csv"]
    assert emi.latest_nsp_path(names).endswith("20261205_NetworkSupplyPointsTable.csv")
