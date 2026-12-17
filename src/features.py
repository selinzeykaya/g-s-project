"""Compute every model feature for ANY location from the layers stored in data/layers/.

This module is the single source of truth for features. It is used for:
  * the training dataset (listing points),
  * the 30 m prediction grid,
  * the web application (map click, fair-price check, scenarios, uploads).
It needs no internet access: only the local GeoPackage and GeoTIFF files.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from scipy import ndimage
from scipy.spatial import cKDTree
from shapely.geometry import LineString, MultiLineString, Point

ROOT = Path(__file__).resolve().parents[1]
LAYERS = ROOT / "data" / "layers"
OSM = LAYERS / "osm.gpkg"
RASTERS = LAYERS / "rasters"
FOCAL = LAYERS / "rasters_focal"
CRS = "EPSG:32637"
BUFFER_M = 100  # "mean around each point"

# --- feature catalogue: name -> (unit, source, date, resolution) ---------------------------
FEATURE_INFO = {
    # ad details
    "imar_grup": ("category", "Listing (Emlakjet / Hepsiemlak)", "2025-12 … 2026-12", "parcel"),
    "kaks_emsal": ("ratio", "Listing", "2025-12 … 2026-12", "parcel"),
    "gabari": ("m", "Listing", "2025-12 … 2026-12", "parcel"),
    "log_m2": ("log(m²)", "Listing (parcel area)", "2025-12 … 2026-12", "parcel"),
    "tapu_durumu": ("category", "Listing", "2025-12 … 2026-12", "parcel"),
    # remote sensing (GEE, mean in a 100 m radius)
    "ndvi": ("index (-1…1)", "Sentinel-2 SR Harmonized, GEE", "2026-04-01 … 2026-10-31 median", "10 m → 30 m"),
    "ndbi": ("index (-1…1)", "Sentinel-2 SR Harmonized, GEE", "2026-04-01 … 2026-10-31 median", "20 m → 30 m"),
    "mndwi": ("index (-1…1)", "Sentinel-2 SR Harmonized, GEE", "2026-04-01 … 2026-10-31 median", "20 m → 30 m"),
    "night_lights": ("nW/cm²/sr", "NOAA VIIRS DNB annual V2.2, GEE", "latest annual composite", "~463 m"),
    "elevation": ("m", "Copernicus DEM GLO-30, GEE", "2011–2015 (TanDEM-X)", "30 m"),
    "slope": ("degree", "Copernicus DEM GLO-30 (ee.Terrain.slope), GEE", "2011–2015", "30 m"),
    "landcover": ("ESA class code", "ESA WorldCover v200, GEE", "2021", "10 m → 30 m (mode)"),
    "built_share": ("% of area", "ESA WorldCover v200 class 50, GEE", "2021", "10 m → 30 m"),
    "built_change": ("m² built per 100 m cell", "JRC GHSL GHS-BUILT-S 2020 − 2000, GEE", "2000 → 2020", "100 m"),
    # GIS / accessibility (OpenStreetMap)
    "dist_centre": ("m", "Atatürk Alanı (Meydan) point", "—", "vector"),
    "dist_main_road": ("m", "OSM highway=motorway/trunk/primary/secondary", "OSM extract 2026-12", "vector"),
    "dist_transit": ("m", "OSM bus stops / public transport", "OSM extract 2026-12", "vector"),
    "dist_school": ("m", "OSM amenity=school/kindergarten", "OSM extract 2026-12", "vector"),
    "dist_university": ("m", "OSM amenity=university/college", "OSM extract 2026-12", "vector"),
    "dist_hospital": ("m", "OSM amenity=hospital/clinic", "OSM extract 2026-12", "vector"),
    "dist_park": ("m", "OSM leisure=park/garden/playground", "OSM extract 2026-12", "vector"),
    "dist_market": ("m", "OSM shop=supermarket/mall/convenience", "OSM extract 2026-12", "vector"),
    "dist_coast": ("m", "OSM natural=coastline", "OSM extract 2026-12", "vector"),
    "dist_river": ("m", "OSM waterway=river/stream", "OSM extract 2026-12", "vector"),
    "dist_airport": ("m", "OSM aeroway=aerodrome (Trabzon Airport)", "OSM extract 2026-12", "vector"),
    "road_density": ("km/km²", "OSM drivable road network within 500 m", "OSM extract 2026-12", "vector"),
}

DIST_LAYERS = {
    "dist_centre": "sehir_merkezi", "dist_main_road": "ana_yollar", "dist_transit": "toplu_tasima",
    "dist_school": "okullar", "dist_university": "universite", "dist_hospital": "hastaneler",
    "dist_park": "parklar", "dist_market": "carsi_market", "dist_coast": "kiyi",
    "dist_river": "dereler", "dist_airport": "havalimani",
}
RASTER_FEATURES = ["ndvi", "ndbi", "mndwi", "night_lights", "elevation", "slope",
                   "built_share", "built_change", "landcover", "road_density"]
AD_FEATURES = ["imar_grup", "kaks_emsal", "gabari", "log_m2", "tapu_durumu"]
CATEGORICAL = ["imar_grup", "tapu_durumu", "landcover"]
NUMERIC = [f for f in FEATURE_INFO if f not in CATEGORICAL]
ALL_FEATURES = list(FEATURE_INFO)

IMAR_GROUPS = ["Konut", "Villa", "Ticari", "Ticari+Konut", "Turizm", "Sanayi/Depo",
               "Tarla/Arazi", "Bağ-Bahçe", "Diğer"]
TAPU_GROUPS = ["Müstakil Tapulu", "Hisseli Tapu", "Bilinmiyor", "Diğer"]


# --- helpers -----------------------------------------------------------------------------------
def _vertices(geoms, step=20.0):
    """Points along geometries (lines densified every `step` m) for nearest-distance queries."""
    pts = []
    for g in geoms:
        if g is None or g.is_empty:
            continue
        if isinstance(g, Point):
            pts.append((g.x, g.y))
            continue
        lines = []
        if isinstance(g, LineString):
            lines = [g]
        elif isinstance(g, MultiLineString):
            lines = list(g.geoms)
        elif hasattr(g, "exterior"):
            lines = [LineString(g.exterior.coords)]
        elif hasattr(g, "geoms"):
            for p in g.geoms:
                lines.extend([p] if isinstance(p, LineString) else [LineString(p.exterior.coords)] if hasattr(p, "exterior") else [])
        for ln in lines:
            n = max(int(ln.length // step), 1)
            pts.extend((ln.interpolate(i / n, normalized=True).coords[0]) for i in range(n + 1))
    return np.asarray(pts, dtype=float)


EXTRA = ROOT / "data" / "uploads" / "extra_features.gpkg"  # feature data uploaded in the app


def extra_layer(layer: str):
    """Points/lines uploaded through the application for an OSM layer (may be empty)."""
    import pyogrio
    if EXTRA.exists() and layer in [n for n, _ in pyogrio.list_layers(EXTRA)]:
        return gpd.read_file(EXTRA, layer=layer).to_crs(CRS)
    return None


@lru_cache(maxsize=None)
def _tree(layer: str):
    g = gpd.read_file(OSM, layer=layer).to_crs(CRS)
    ex = extra_layer(layer)
    if ex is not None and len(ex):
        g = pd.concat([g[["geometry"]], ex[["geometry"]]], ignore_index=True)
    return cKDTree(_vertices(g.geometry))


def clear_caches():
    _tree.cache_clear()
    _raster.cache_clear()


@lru_cache(maxsize=1)
def _road_tree():
    g = gpd.read_file(OSM, layer="tum_yollar").to_crs(CRS)
    # two-way streets are stored twice (u→v and v→u): keep one copy
    g = g.loc[~g.geometry.normalize().to_wkb().duplicated()]
    # 25 m spaced vertices: each vertex stands for 25 m of road
    return cKDTree(_vertices(g.geometry, step=25.0))


def distance_features(x, y, extra_points: dict | None = None) -> pd.DataFrame:
    """Nearest distance (m) from each (x, y) to every OSM layer.

    extra_points: {"dist_transit": [(x, y), ...]} adds scenario objects (new metro station, park…).
    """
    xy = np.column_stack([x, y])
    out = {}
    for feat, layer in DIST_LAYERS.items():
        d, _ = _tree(layer).query(xy, k=1)
        if extra_points and extra_points.get(feat):
            d2, _ = cKDTree(np.asarray(extra_points[feat], float)).query(xy, k=1)
            d = np.minimum(d, d2)
        out[feat] = d
    return pd.DataFrame(out)


# --- rasters -----------------------------------------------------------------------------------
def build_focal_rasters(radius_m: int = BUFFER_M):
    """Mean of each raster inside a `radius_m` circle (computed once and stored)."""
    FOCAL.mkdir(parents=True, exist_ok=True)
    for name in RASTER_FEATURES:
        if name == "road_density":
            build_road_density_raster()
            continue
        src_path = RASTERS / f"{name}.tif"
        if not src_path.exists():
            print("missing raster:", src_path)
            continue
        with rasterio.open(src_path) as src:
            a = src.read(1).astype("float32")
            nod = src.nodata
            prof = src.profile
            res = src.res[0]
        valid = np.isfinite(a) if nod is None else (a != nod) & np.isfinite(a)
        if name == "landcover":
            out = a  # categorical: keep the class at the cell (already 30 m mode)
        else:
            r = max(int(round(radius_m / res)), 1)
            yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
            k = ((xx ** 2 + yy ** 2) <= r ** 2).astype("float32")
            num = ndimage.convolve(np.where(valid, a, 0), k, mode="nearest")
            den = ndimage.convolve(valid.astype("float32"), k, mode="nearest")
            out = np.where(den > 0, num / np.maximum(den, 1e-6), np.nan).astype("float32")
        prof.update(dtype="float32", nodata=np.nan, compress="deflate")
        with rasterio.open(FOCAL / f"{name}.tif", "w", **prof) as dst:
            dst.write(out.astype("float32"), 1)
        print("focal:", name)


def build_road_density_raster(radius_m: int = 500):
    """Drivable road length (km) per km² inside a 500 m circle, on the 30 m raster grid."""
    with rasterio.open(RASTERS / "elevation.tif") as src:
        prof = src.profile
        tr = src.transform
        shape = (src.height, src.width)
    pts = _road_tree().data  # one vertex = 25 m of road
    col = ((pts[:, 0] - tr.c) / tr.a).astype(int)
    row = ((pts[:, 1] - tr.f) / tr.e).astype(int)
    ok = (row >= 0) & (row < shape[0]) & (col >= 0) & (col < shape[1])
    cnt = np.zeros(shape, "float32")
    np.add.at(cnt, (row[ok], col[ok]), 1)
    r = int(round(radius_m / tr.a))
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
    k = ((xx ** 2 + yy ** 2) <= r ** 2).astype("float32")
    dens = ndimage.convolve(cnt, k, mode="constant") * 0.025 / (k.sum() * (tr.a / 1000) ** 2)
    prof.update(dtype="float32", nodata=np.nan, compress="deflate")
    FOCAL.mkdir(parents=True, exist_ok=True)
    with rasterio.open(FOCAL / "road_density.tif", "w", **prof) as dst:
        dst.write(dens.astype("float32"), 1)
    print("focal: road_density")


@lru_cache(maxsize=None)
def _raster(name: str):
    path = FOCAL / f"{name}.tif"
    if not path.exists():
        return None
    with rasterio.open(path) as src:
        return src.read(1), src.transform


def raster_features(x, y) -> pd.DataFrame:
    out = {}
    x = np.asarray(x, float)
    y = np.asarray(y, float)
    for name in RASTER_FEATURES:
        r = _raster(name)
        if r is None:
            out[name] = np.full(len(x), np.nan)
            continue
        a, tr = r
        col = ((x - tr.c) / tr.a).astype(int)
        row = ((y - tr.f) / tr.e).astype(int)
        ok = (row >= 0) & (row < a.shape[0]) & (col >= 0) & (col < a.shape[1])
        v = np.full(len(x), np.nan, dtype="float32")
        v[ok] = a[row[ok], col[ok]]
        out[name] = v
    df = pd.DataFrame(out)
    df["landcover"] = df["landcover"].round().astype("Int64").astype(str).replace("<NA>", "NA")
    return df


# --- ad features ------------------------------------------------------------------------------
def normalise_tapu(s: pd.Series) -> pd.Series:
    s = s.fillna("Bilinmiyor").astype(str)
    return s.where(s.isin(TAPU_GROUPS[:3]), "Diğer")


def ad_features(df: pd.DataFrame) -> pd.DataFrame:
    out = pd.DataFrame(index=df.index)
    out["imar_grup"] = df["imar_grup"].where(df["imar_grup"].isin(IMAR_GROUPS), "Diğer")
    out["kaks_emsal"] = pd.to_numeric(df.get("kaks_emsal"), errors="coerce")
    out["gabari"] = pd.to_numeric(df.get("gabari"), errors="coerce")
    out["log_m2"] = np.log(pd.to_numeric(df["m2"], errors="coerce"))
    out["tapu_durumu"] = normalise_tapu(df.get("tapu_durumu", pd.Series("Bilinmiyor", index=df.index)))
    return out


def compute_features(df: pd.DataFrame, extra_points: dict | None = None) -> pd.DataFrame:
    """df needs x, y (EPSG:32637), imar_grup, m2 and optionally kaks_emsal, gabari, tapu_durumu."""
    df = df.reset_index(drop=True)
    parts = [ad_features(df),
             raster_features(df["x"].values, df["y"].values),
             distance_features(df["x"].values, df["y"].values, extra_points)]
    feats = pd.concat(parts, axis=1)
    return feats[ALL_FEATURES]


def lonlat_to_xy(lon, lat):
    g = gpd.GeoSeries(gpd.points_from_xy(np.atleast_1d(lon), np.atleast_1d(lat)), crs=4326).to_crs(CRS)
    return g.x.values, g.y.values


if __name__ == "__main__":
    build_focal_rasters()
