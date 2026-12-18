# Data / Veri

The listing data is **not stored on GitHub**. Only the GIS layers the web app needs are in the repo:
`data/layers/osm.gpkg` (OpenStreetMap, ODbL) and `data/layers/rasters_focal/` (Copernicus / ESA / NASA open data).
İlan verisi GitHub'a **konmaz**; uygulamanın çalışması için gereken katmanlar (osm.gpkg ve rasters_focal) repoda.

| Folder | Content | How to recreate |
|---|---|---|
| `data/raw/` | value points collected from public listings (public columns only) | collected by Sena Öz |
| `data/layers/osm.gpkg` | OpenStreetMap layers (roads, POIs, coast, zoning) | `python src/osm_layers.py` |
| `data/layers/rasters/` | Sentinel-2 NDVI/NDBI/MNDWI, DEM, slope, WorldCover, VIIRS, GHSL (30 m, EPSG:32637) | `python src/gee_export.py`, `src/gee_worldcover.py` (Google Earth Engine) |
| `data/layers/rasters_focal/` | neighbourhood (focal) versions of the rasters | `notebooks/02_oznitelikler_gee_osm.ipynb` |
| `data/processed/` | value points with features, Moran's I / LISA | `python src/build_dataset.py`, `notebooks/03_mekansal_otokorelasyon.ipynb` |

Full dataset (public, view with the link): https://drive.google.com/drive/folders/1YmlvAZUHtpF-eLn4aP1S3MMeAVAiSIrS
Listing numbers, URLs and parcel ids are private and are never published.
