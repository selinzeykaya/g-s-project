"""Write data/processed/data_dictionary.md: name, unit and source of every column."""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import features as F  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "processed" / "data_dictionary.md"

LISTING = "Emlakjet & Hepsiemlak 'Satılık Arsa' listings, collected 2026-12-09"
BASE = {
    "id": ("—", "Project listing id (links to the private appendix that holds İlan No / URL)", "—", "—"),
    "ilan_tarihi": ("date", LISTING, "listing date", "—"),
    "ilan_yasi_gun": ("days", "Derived: collection date − listing date", "—", "—"),
    "ilce": ("text", LISTING, "—", "district"),
    "mahalle": ("text", LISTING, "—", "neighbourhood"),
    "imar_durumu": ("text", LISTING + " (original zoning label, 14 values)", "—", "parcel"),
    "imar_grup": ("category", "Derived from imar_durumu (9 groups)", "—", "parcel"),
    "m2": ("m²", LISTING, "—", "parcel"),
    "fiyat_tl": ("TL", LISTING, "asking price at collection", "parcel"),
    "unit_tl_m2": ("TL/m²", "Derived: fiyat_tl / m2 — TARGET (label)", "—", "parcel"),
    "log_unit": ("log(TL/m²)", "Derived: ln(unit_tl_m2) — model target", "—", "parcel"),
    "kaks_emsal": ("ratio", LISTING + " (only 24 of 665 listings; >5 or 0 set empty)", "—", "parcel"),
    "gabari": ("m", LISTING + " (only 30 of 665 listings)", "—", "parcel"),
    "tapu_durumu": ("text", LISTING, "—", "parcel"),
    "tapu_grup": ("category", "Derived: Müstakil / Hisseli / Bilinmiyor / Diğer", "—", "parcel"),
    "koord_yontemi": ("text", "TKGM parcel centroid (697 of 992) or listing map pin", "—", "point"),
    "latitude": ("degree", "WGS 84 (EPSG:4326)", "—", "point"),
    "longitude": ("degree", "WGS 84 (EPSG:4326)", "—", "point"),
    "x": ("m", "UTM zone 37N (EPSG:32637)", "—", "point"),
    "y": ("m", "UTM zone 37N (EPSG:32637)", "—", "point"),
    "model_kullan": ("bool", "Cleaning result: True = used by the models", "—", "—"),
    "eleme_nedeni": ("text", "Cleaning rule that removed the listing", "—", "—"),
}


def main():
    cols = pd.read_csv(ROOT / "data" / "processed" / "value_points.csv", nrows=1).columns
    reg = pd.read_csv(ROOT / "data" / "processed" / "regression_dataset.csv", nrows=1).columns
    info = {**BASE, **F.FEATURE_INFO}
    lines = ["# Data dictionary", "",
             "Files: `value_points.gpkg` / `.geojson` / `shp/value_points.shp` / `value_points.csv` (665 listings "
             "in the study area, all attributes) and `regression_dataset.csv` (572 listings used by the models).",
             "", "Remote-sensing values are the **mean inside a 100 m radius** around each point "
             "(categorical land cover: the class of the 30 m cell). Distances are Euclidean, in UTM 37N.",
             "Raster layers were exported once from Google Earth Engine (`src/gee_export.py`, "
             "`src/gee_worldcover.py`) and are stored in `data/layers/`; the application never calls GEE.", "",
             "| Column | Unit | Source | Date | Resolution | In regression_dataset |",
             "|---|---|---|---|---|---|"]
    for c in list(cols) + [c for c in reg if c not in cols]:
        unit, src, date, res = info.get(c, ("", "", "", ""))
        lines.append(f"| `{c}` | {unit} | {src} | {date} | {res} | {'✔' if c in reg else ''} |")
    lines += ["", "Not published: İlan No, URL, ada/parsel numbers (kept in the private report appendix)."]
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("written", OUT)


if __name__ == "__main__":
    main()
