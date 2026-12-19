# Data / Veri

Raw listing data (listing numbers, URLs, parcel ids) is **not published**. Following the course rule, only the
variables the model needs are in the repo: an anonymous `id`, coordinates, price, m², imar, date and the features.
Ham ilan verisi (ilan no, URL, ada/parsel) yayımlanmaz; repoda yalnızca modelin ihtiyaç duyduğu değişkenler var.

| File | Content |
|---|---|
| `data/processed/regression_dataset.csv` | 572 cleaned listings: id, latitude, longitude, x, y (EPSG:32637), unit_tl_m2 (label) and all feature columns. Used by the web app for retraining. |
| `data/processed/value_points.gpkg` / `.geojson` / `.csv`, `shp/value_points.shp` | all 665 value points with attributes (`model_kullan` marks the 572 used by the model) |
| `data/processed/data_dictionary.md` | name, unit and source of every column |
| `data/layers/osm.gpkg` | OpenStreetMap layers (ODbL) |
| `data/layers/rasters_focal/` | Copernicus / ESA / NASA rasters (30 m, EPSG:32637) |

| Folder | Content | How to recreate |
|---|---|---|
| `data/layers/osm.gpkg` | OpenStreetMap layers (roads, POIs, coast, zoning) | `python src/osm_layers.py` |
| `data/layers/rasters/` | Sentinel-2 NDVI/NDBI/MNDWI, DEM, slope, WorldCover, VIIRS, GHSL (30 m, EPSG:32637) | `python src/gee_export.py`, `src/gee_worldcover.py` (Google Earth Engine) |
| `outputs/figures/sentinel2_rgb.jpg` | Sentinel-2 RGB image of the study area, 13 September 2026 (report Figure 2) | `python src/gee_s2_rgb.py --project <id>` (Google Earth Engine) |
| `data/layers/rasters_focal/` | neighbourhood (focal) versions of the rasters | `notebooks/02_oznitelikler_gee_osm.ipynb` |
| `data/processed/` | value points with features, Moran's I / LISA | `python src/build_dataset.py`, `notebooks/03_mekansal_otokorelasyon.ipynb` |

Full dataset (public, view with the link): https://drive.google.com/drive/folders/1YmlvAZUHtpF-eLn4aP1S3MMeAVAiSIrS
Listing numbers, URLs and parcel ids are private and are never published.
