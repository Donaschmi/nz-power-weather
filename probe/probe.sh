#!/usr/bin/env bash
set -u
B=https://emidatasets.blob.core.windows.net/publicdata
out=probe/out3; mkdir -p $out
listsz() { curl -sS "$B?restype=container&comp=list&prefix=$1" | grep -oE '<Name>[^<]+|<Content-Length>[0-9]+' | sed 's/<[A-Za-z-]*>//' | paste - - ; }
listsz Datasets/Environment/HydrologicalModellingDataset/3_StorageAndSpill_20251231/3.1_Storage/ > $out/storage_files.txt
listsz Datasets/Environment/HydrologicalModellingDataset/ | grep -v '/2_Flows' | grep -v '3.2_Spill' | head -80 > $out/hmd_files.txt
curl -sS "$B/Datasets/Environment/HydrologicalModellingDataset/3_StorageAndSpill_20251231/3.1_Storage/SI_TKA_Storage_LakeTekapo.csv" | tail -n 8 > $out/tekapo_tail.csv
f=$(grep -i taupo $out/storage_files.txt | head -1 | cut -f1); [ -n "$f" ] && curl -sS "$B/$f" | (head -3; tail -n 4) > $out/taupo.csv
idx=$(grep -i index $out/storage_files.txt | head -1 | cut -f1); [ -n "$idx" ] && curl -sS "$B/$idx" > $out/storage_index.csv
curl -sS "$B/Datasets/Wholesale/MappingsAndGeospatial/NetworkSupplyPointsTable/20261205_NetworkSupplyPointsTable.csv" | grep -E '^(Current|1,(OTA2201|HAY2201|ISL2201|BEN2201|WKM2201|HLY2201|SFD2201|INV2201|TWI2201|HWB2201|MAN2201|BPE2201))' | head -40 > $out/nsp_ref.csv
curl -sS "$B/Datasets/Wholesale/MappingsAndGeospatial/NetworkSupplyPointsTable/20261205_NetworkSupplyPointsTable.csv" | wc -l >> $out/nsp_ref.csv
curl -sS "$B/Datasets/Wholesale/Generation/Generation_MD/202610_Generation_MD.csv" | cut -d, -f5,6 | sort | uniq -c > $out/gen_fuels.txt
curl -sS "$B/Datasets/Wholesale/Metered_data/Grid_export/202610_Grid_export.csv" | cut -d, -f3,5,6,7 | sort | uniq -c > $out/gx_codes.txt
curl -sS "$B/Datasets/Wholesale/DispatchAndPricing/FinalEnergyPrices/ByMonth/202604_FinalEnergyPrices.csv" | grep -E '^2026-04-05,(4[5-9]|50),OTA2201' > $out/dst_end.csv
curl -sS "$B/Datasets/Wholesale/DispatchAndPricing/FinalEnergyPrices/ByMonth/202609_FinalEnergyPrices.csv" | grep -E '^2026-09-27,(4[5-9]|50),OTA2201' > $out/dst_start.csv
curl -sS "$B/Datasets/Wholesale/DispatchAndPricing/FinalEnergyPrices/ByMonth/202001_FinalEnergyPrices.csv" | head -3 > $out/prices_2020.csv
curl -sS "https://api.open-meteo.com/v1/forecast?latitude=-43.73&longitude=170.1&hourly=temperature_2m,wind_speed_100m,precipitation,shortwave_radiation&past_days=1&forecast_days=1&timezone=GMT&wind_speed_unit=ms" | head -c 600 > $out/om_forecast.json
