#!/usr/bin/env bash
# Temporary: record what the upstream files look like. Not merged.
set -u
B=https://emidatasets.blob.core.windows.net/publicdata
out=probe/out2; mkdir -p $out
list() { curl -sS "$B?restype=container&comp=list&delimiter=/&prefix=$1" | grep -oE '<(Name|Prefix)>[^<]+' | sed 's/<[A-Za-z]*>//' | tail -n ${2:-60}; }
listsz() { curl -sS "$B?restype=container&comp=list&prefix=$1" | grep -oE '<Name>[^<]+|<Content-Length>[0-9]+' | sed 's/<[A-Za-z-]*>//' | paste - - | tail -n ${2:-60}; }
head_of() { curl -sS --max-time 300 "$B/$1" | head -n ${2:-6}; }
{
echo "## Generation_MD"; listsz Datasets/Wholesale/Generation/Generation_MD/ 8
echo "## FinalEnergyPrices/2026"; list Datasets/Wholesale/DispatchAndPricing/FinalEnergyPrices/2026/ 10
echo "## Grid_export sizes"; listsz Datasets/Wholesale/Metered_data/Grid_export/ 6
echo "## Reference_information"; listsz Datasets/Wholesale/Reference_information/ 60
echo "## MappingsAndGeospatial"; listsz Datasets/Wholesale/MappingsAndGeospatial/ 80
echo "## HMD storage 2025"; listsz Datasets/Environment/HydrologicalModellingDataset/3_StorageAndSpill_20251231/ 40
echo "## HMD flows 2025"; listsz Datasets/Environment/HydrologicalModellingDataset/2_Flows_20251231/ 40
echo "## GenerationFleet"; listsz Datasets/Wholesale/Generation/GenerationFleet/ 20
} > $out/listing.txt 2>&1
G=$(listsz Datasets/Wholesale/Generation/Generation_MD/ 1 | cut -f1)
head_of "$G" 4 > $out/generation_md.csv
head_of Datasets/Wholesale/Metered_data/Grid_export/202610_Grid_export.csv 6 > $out/grid_export.csv
head_of Datasets/Wholesale/DispatchAndPricing/FinalEnergyPrices/20261205_FinalEnergyPrices_I.csv 4 > $out/interim.csv
for f in $(listsz Datasets/Environment/HydrologicalModellingDataset/3_StorageAndSpill_20251231/ 40 | cut -f1 | grep -iE 'index|tekapo|\.csv' | head -3); do echo "### $f"; head_of "$f" 12; done > $out/storage.txt
for f in $(listsz Datasets/Wholesale/MappingsAndGeospatial/ 80 | cut -f1 | grep -iE 'network.?supply|nsp|node' | grep -iE '\.csv$' | head -2); do echo "### $f"; head_of "$f" 5; done > $out/nsp.txt
