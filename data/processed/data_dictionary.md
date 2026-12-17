# Data dictionary

Files: `value_points.gpkg` / `.geojson` / `shp/value_points.shp` / `value_points.csv` (665 listings in the study area, all attributes) and `regression_dataset.csv` (572 listings used by the models).

Remote-sensing values are the **mean inside a 100 m radius** around each point (categorical land cover: the class of the 30 m cell). Distances are Euclidean, in UTM 37N.
Raster layers were exported once from Google Earth Engine (`src/gee_export.py`, `src/gee_worldcover.py`) and are stored in `data/layers/`; the application never calls GEE.

| Column | Unit | Source | Date | Resolution | In regression_dataset |
|---|---|---|---|---|---|
| `id` | — | Project listing id (links to the private appendix that holds İlan No / URL) | — | — | ✔ |
| `ilan_tarihi` | date | Emlakjet & Hepsiemlak 'Satılık Arsa' listings, collected 2026-12-09 | listing date | — | ✔ |
| `ilan_yasi_gun` | days | Derived: collection date − listing date | — | — |  |
| `ilce` | text | Emlakjet & Hepsiemlak 'Satılık Arsa' listings, collected 2026-12-09 | — | district | ✔ |
| `mahalle` | text | Emlakjet & Hepsiemlak 'Satılık Arsa' listings, collected 2026-12-09 | — | neighbourhood | ✔ |
| `imar_durumu` | text | Emlakjet & Hepsiemlak 'Satılık Arsa' listings, collected 2026-12-09 (original zoning label, 14 values) | — | parcel |  |
| `imar_grup` | category | Listing (Emlakjet / Hepsiemlak) | 2025-12 … 2026-12 | parcel | ✔ |
| `m2` | m² | Emlakjet & Hepsiemlak 'Satılık Arsa' listings, collected 2026-12-09 | — | parcel | ✔ |
| `fiyat_tl` | TL | Emlakjet & Hepsiemlak 'Satılık Arsa' listings, collected 2026-12-09 | asking price at collection | parcel |  |
| `unit_tl_m2` | TL/m² | Derived: fiyat_tl / m2 — TARGET (label) | — | parcel | ✔ |
| `kaks_emsal` | ratio | Listing | 2025-12 … 2026-12 | parcel | ✔ |
| `gabari` | m | Listing | 2025-12 … 2026-12 | parcel | ✔ |
| `tapu_durumu` | category | Listing | 2025-12 … 2026-12 | parcel | ✔ |
| `koord_yontemi` | text | TKGM parcel centroid (697 of 992) or listing map pin | — | point |  |
| `latitude` | degree | WGS 84 (EPSG:4326) | — | point | ✔ |
| `longitude` | degree | WGS 84 (EPSG:4326) | — | point | ✔ |
| `x` | m | UTM zone 37N (EPSG:32637) | — | point | ✔ |
| `y` | m | UTM zone 37N (EPSG:32637) | — | point | ✔ |
| `model_kullan` | bool | Cleaning result: True = used by the models | — | — |  |
| `eleme_nedeni` | text | Cleaning rule that removed the listing | — | — |  |
| `log_m2` | log(m²) | Listing (parcel area) | 2025-12 … 2026-12 | parcel | ✔ |
| `tapu_grup` | category | Derived: Müstakil / Hisseli / Bilinmiyor / Diğer | — | parcel |  |
| `ndvi` | index (-1…1) | Sentinel-2 SR Harmonized, GEE | 2026-04-01 … 2026-10-31 median | 10 m → 30 m | ✔ |
| `ndbi` | index (-1…1) | Sentinel-2 SR Harmonized, GEE | 2026-04-01 … 2026-10-31 median | 20 m → 30 m | ✔ |
| `mndwi` | index (-1…1) | Sentinel-2 SR Harmonized, GEE | 2026-04-01 … 2026-10-31 median | 20 m → 30 m | ✔ |
| `night_lights` | nW/cm²/sr | NOAA VIIRS DNB annual V2.2, GEE | latest annual composite | ~463 m | ✔ |
| `elevation` | m | Copernicus DEM GLO-30, GEE | 2011–2015 (TanDEM-X) | 30 m | ✔ |
| `slope` | degree | Copernicus DEM GLO-30 (ee.Terrain.slope), GEE | 2011–2015 | 30 m | ✔ |
| `landcover` | ESA class code | ESA WorldCover v200, GEE | 2021 | 10 m → 30 m (mode) | ✔ |
| `built_share` | % of area | ESA WorldCover v200 class 50, GEE | 2021 | 10 m → 30 m | ✔ |
| `built_change` | m² built per 100 m cell | JRC GHSL GHS-BUILT-S 2020 − 2000, GEE | 2000 → 2020 | 100 m | ✔ |
| `dist_centre` | m | Atatürk Alanı (Meydan) point | — | vector | ✔ |
| `dist_main_road` | m | OSM highway=motorway/trunk/primary/secondary | OSM extract 2026-12 | vector | ✔ |
| `dist_transit` | m | OSM bus stops / public transport | OSM extract 2026-12 | vector | ✔ |
| `dist_school` | m | OSM amenity=school/kindergarten | OSM extract 2026-12 | vector | ✔ |
| `dist_university` | m | OSM amenity=university/college | OSM extract 2026-12 | vector | ✔ |
| `dist_hospital` | m | OSM amenity=hospital/clinic | OSM extract 2026-12 | vector | ✔ |
| `dist_park` | m | OSM leisure=park/garden/playground | OSM extract 2026-12 | vector | ✔ |
| `dist_market` | m | OSM shop=supermarket/mall/convenience | OSM extract 2026-12 | vector | ✔ |
| `dist_coast` | m | OSM natural=coastline | OSM extract 2026-12 | vector | ✔ |
| `dist_river` | m | OSM waterway=river/stream | OSM extract 2026-12 | vector | ✔ |
| `dist_airport` | m | OSM aeroway=aerodrome (Trabzon Airport) | OSM extract 2026-12 | vector | ✔ |
| `road_density` | km/km² | OSM drivable road network within 500 m | OSM extract 2026-12 | vector | ✔ |
| `log_unit` | log(TL/m²) | Derived: ln(unit_tl_m2) — model target | — | parcel |  |

Not published: İlan No, URL, ada/parsel numbers (kept in the private report appendix).
