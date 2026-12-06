#!/usr/bin/env bash
# Temporary: record what the upstream files look like. Not merged.
set -u
B=https://emidatasets.blob.core.windows.net/publicdata
out=probe/out; mkdir -p $out
list() { curl -sS "$B?restype=container&comp=list&delimiter=/&prefix=$1" | grep -oE '<(Name|Prefix)>[^<]+' | sed 's/<[A-Za-z]*>//' | tail -n ${2:-60}; }
head_of() { curl -sS --max-time 120 "$B/$1" | head -n ${2:-6}; }
{
echo "## Wholesale folders"; list Datasets/Wholesale/ 200
echo "## FinalEnergyPrices root (tail)"; list Datasets/Wholesale/DispatchAndPricing/FinalEnergyPrices/ 40
echo "## FinalEnergyPrices 2026 (tail)"; list Datasets/Wholesale/DispatchAndPricing/FinalEnergyPrices/2026/ 40
echo "## Generation folder"; list Datasets/Wholesale/Generation/ 40
echo "## Metered_data Grid_export"; list Datasets/Wholesale/Metered_data/Grid_export/ 40
echo "## Reference info"; list Datasets/Wholesale/Reference_information/ 80
echo "## Environment HMD"; list Datasets/Environment/HydrologicalModellingDataset/ 40
echo "## HMD storage 2024"; list Datasets/Environment/HydrologicalModellingDataset/3_StorageAndSpill_20241231/3_1_Storage/ 40
} > $out/listing.txt 2>&1
head_of Datasets/Wholesale/DispatchAndPricing/FinalEnergyPrices/ByMonth/202611_FinalEnergyPrices.csv > $out/final_prices_month.csv
head_of Datasets/Wholesale/Generation/Generation_MD/202611_Generation_MD.csv 4 > $out/generation_md.csv
head_of Datasets/Environment/HydrologicalModellingDataset/3_StorageAndSpill_20241231/3_1_Storage/FileIndex_Storage.csv 30 > $out/storage_index.csv
head_of Datasets/Environment/HydrologicalModellingDataset/3_StorageAndSpill_20241231/3_1_Storage/SI_TKA_Storage_LakeTekapo.csv 15 > $out/storage_tekapo.csv
curl -sS -o /dev/null -w '%{http_code} %{size_download}\n' "$B/Datasets/Wholesale/DispatchAndPricing/FinalEnergyPrices/ByMonth/202611_FinalEnergyPrices.csv" > $out/sizes.txt
curl -sS "https://archive-api.open-meteo.com/v1/archive?latitude=-43.73&longitude=170.1&start_date=2026-11-01&end_date=2026-11-01&hourly=temperature_2m,wind_speed_100m,precipitation&timezone=GMT" | head -c 1500 > $out/openmeteo_archive.json
