"""Curate the raw 980-row smartphone dataset into the 192-row article sample.

The article evaluates six purposive brands (Infinix, POCO, Realme, Samsung,
Vivo, Xiaomi) in the converted price band Rp2.0-3.5 million. The raw ``price``
column is not rupiah; it is converted with the fixed technical factor 198.5258
recorded in the article. This script is kept next to the curated CSV so the
sample can be audited and rebuilt.

Usage: python scripts/curate_dataset.py
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW_PATH = ROOT / "Untitled spreadsheet - smartphones.csv"
OUT_PATH = ROOT / "data" / "smartphones_curated.csv"

PRICE_FACTOR = 198.5258
BRANDS = ("infinix", "poco", "realme", "samsung", "vivo", "xiaomi")
PRICE_MIN_IDR = 2_000_000
PRICE_MAX_IDR = 3_500_000

SOURCE_COLUMNS = {
    "brand_name": "brand",
    "model": "model",
    "price": "price_raw",
    "ram_capacity": "ram_gb",
    "internal_memory": "rom_gb",
    "battery_capacity": "battery_mah",
    "primary_camera_rear": "camera_mp",
    "num_cores": "cores",
}


def main() -> None:
    raw = pd.read_csv(RAW_PATH)
    frame = raw.loc[raw["brand_name"].isin(BRANDS), list(SOURCE_COLUMNS)].rename(
        columns=SOURCE_COLUMNS
    )
    frame["price_idr"] = (frame["price_raw"] * PRICE_FACTOR).round(2)
    frame = frame.loc[frame["price_idr"].between(PRICE_MIN_IDR, PRICE_MAX_IDR)]
    frame = frame.dropna().copy()

    # Keep only the first occurrence of a model name, matching the article's
    # unique-alternative requirement.
    frame = frame.drop_duplicates(subset="model", keep="first")
    frame = frame.sort_values(["brand", "model"], kind="stable").reset_index(drop=True)
    frame.insert(0, "id", [f"HP{index:03d}" for index in range(1, len(frame) + 1)])

    # C1-C6 are the criteria columns used by the ranking engine. Source
    # columns stay alongside them so every derived value is auditable.
    frame["C1"] = frame["price_idr"]
    frame["C2"] = frame["ram_gb"]
    frame["C3"] = frame["rom_gb"]
    frame["C4"] = frame["battery_mah"]
    frame["C5"] = frame["camera_mp"]
    frame["C6"] = frame["cores"]

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(OUT_PATH, index=False, float_format="%.2f")
    print(f"Wrote {len(frame)} rows to {OUT_PATH.relative_to(ROOT)}")
    print(frame["brand"].value_counts().sort_index().to_string())


if __name__ == "__main__":
    main()
