"""Predict land value (TL/m²) on a regular 30 m grid over the study area with the current model.

Reference parcel for the map: imar = Konut, 500 m², Müstakil Tapulu, emsal/gabari unknown.
Outputs (outputs/maps/):
  value_<ver>.tif         predicted TL/m² (EPSG:32637, 30 m)
  index_<ver>.tif         price index, study-area median = 100
  value_<ver>.png / index_<ver>.png + overlay_<ver>.json  (EPSG:4326 colour overlays for the web map)
  listings_predicted_<ver>.csv  prediction for every listing (fair-price check)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import rasterio  # noqa: E402
from rasterio.features import rasterize  # noqa: E402
from rasterio.warp import Resampling, calculate_default_transform, reproject  # noqa: E402

sys.path.insert(0, str(Path(__file__).parent))
import features as F  # noqa: E402
import train as T  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs" / "maps"
REF = {"imar_grup": "Konut", "m2": 500.0, "tapu_durumu": "Müstakil Tapulu", "kaks_emsal": np.nan,
       "gabari": np.nan}
INDEX_BREAKS = [0, 50, 80, 120, 200, np.inf]
INDEX_LABELS = ["Çok düşük (<50)", "Düşük (50–80)", "Orta (80–120)", "Yüksek (120–200)", "Çok yüksek (>200)"]


def grid_cells():
    with rasterio.open(F.FOCAL / "elevation.tif") as src:
        prof, tr, shape = src.profile, src.transform, (src.height, src.width)
    ilce = gpd.read_file(F.OSM, layer="ilceler").to_crs(F.CRS)
    mask = rasterize(((g, 1) for g in ilce.geometry), out_shape=shape, transform=tr, fill=0).astype(bool)
    rows, cols = np.nonzero(mask)
    x = tr.c + (cols + 0.5) * tr.a
    y = tr.f + (rows + 0.5) * tr.e
    lc = F.raster_features(x, y)["landcover"]
    keep = ((lc != "80") & (lc != "NA")).values  # drop permanent water / no data
    return prof, shape, rows[keep], cols[keep], x[keep], y[keep]


def value_class(index):
    return pd.cut(index, INDEX_BREAKS, labels=INDEX_LABELS, right=False).astype(str)


def predict_grid(extra_points=None, ref=None, model=None, meta=None, write=True):
    model, meta = (model, meta) if model is not None else T.load_current()
    prof, shape, rows, cols, x, y = grid_cells()
    # predict in chunks so the 890 000-cell grid fits in 512 MB (free hosting)
    pred = np.empty(len(x), dtype="float32")
    step = 100_000
    for i in range(0, len(x), step):
        base = pd.DataFrame({"x": x[i:i + step], "y": y[i:i + step], **(ref or REF)})
        feats = F.compute_features(base, extra_points=extra_points)
        pred[i:i + step] = T.predict(feats, model, meta)
        del base, feats
    val = np.full(shape, np.nan, "float32")
    val[rows, cols] = pred
    if not write:
        return val, prof
    tag = meta["version"]
    OUT.mkdir(parents=True, exist_ok=True)
    med = float(np.nanmedian(val))
    idx = (val / med * 100).astype("float32")
    prof.update(dtype="float32", nodata=np.nan, compress="deflate")
    for name, arr in (("value", val), ("index", idx)):
        with rasterio.open(OUT / f"{name}_{tag}.tif", "w", **prof) as dst:
            dst.write(arr, 1)
    overlay = {"median_tl_m2": med, "version": tag, "reference_parcel": {k: (None if pd.isna(v) else v)
                                                                       for k, v in REF.items()}}
    overlay.update(make_png(val, prof, OUT / f"value_{tag}.png", "magma", log=True))
    make_png(idx, prof, OUT / f"index_{tag}.png", "RdYlBu_r", vmin=0, vmax=300)
    (OUT / f"overlay_{tag}.json").write_text(json.dumps(overlay, indent=2, ensure_ascii=False), encoding="utf-8")
    static_map(val, prof, tag, med)
    predict_listings(model, meta, med)
    print(f"grid cells: {len(pred):,}  median: {med:,.0f} TL/m²  saved {tag}")
    return val, prof


def make_png(arr, prof, path, cmap, log=False, vmin=None, vmax=None):
    """Reproject to EPSG:4326 and write an RGBA PNG for a Leaflet ImageOverlay."""
    dst_crs = "EPSG:4326"
    west_south_east_north = rasterio.transform.array_bounds(prof["height"], prof["width"], prof["transform"])
    tr, w, h = calculate_default_transform(prof["crs"], dst_crs, prof["width"], prof["height"],
                                           *west_south_east_north)
    out = np.full((h, w), np.nan, "float32")
    reproject(arr, out, src_transform=prof["transform"], src_crs=prof["crs"], dst_transform=tr,
              dst_crs=dst_crs, resampling=Resampling.nearest, src_nodata=np.nan, dst_nodata=np.nan)
    a = np.log10(out) if log else out
    lo = np.nanpercentile(a, 2) if vmin is None else vmin
    hi = np.nanpercentile(a, 98) if vmax is None else vmax
    rgba = plt.get_cmap(cmap)(np.clip((a - lo) / (hi - lo), 0, 1))
    rgba[..., 3] = np.where(np.isfinite(out), 0.75, 0)
    plt.imsave(path, rgba)
    west, north = tr.c, tr.f
    east, south = west + tr.a * w, north + tr.e * h
    return {"bounds": [[south, west], [north, east]], "vmin": float(10 ** lo if log else lo),
            "vmax": float(10 ** hi if log else hi)}


def static_map(val, prof, tag, med):
    tr = prof["transform"]
    ext = [tr.c, tr.c + tr.a * prof["width"], tr.f + tr.e * prof["height"], tr.f]
    ilce = gpd.read_file(F.OSM, layer="ilceler").to_crs(F.CRS)
    fig, axes = plt.subplots(1, 2, figsize=(16, 7))
    from matplotlib.colors import LogNorm
    im = axes[0].imshow(val, extent=ext, cmap="magma", norm=LogNorm(np.nanpercentile(val, 2), np.nanpercentile(val, 98)))
    fig.colorbar(im, ax=axes[0], shrink=0.7, label="Tahmini birim değer (TL/m²)")
    axes[0].set_title(f"Arazi değeri — 30 m ızgara ({tag}, referans: Konut, 500 m²)")
    im2 = axes[1].imshow(val / med * 100, extent=ext, cmap="RdYlBu_r", vmin=0, vmax=300)
    fig.colorbar(im2, ax=axes[1], shrink=0.7, label="Fiyat endeksi (medyan = 100)")
    axes[1].set_title("Arsa fiyat endeksi (çalışma alanı medyanı = 100)")
    for ax in axes:
        ilce.boundary.plot(ax=ax, color="k", lw=0.6)
        ax.set_axis_off()
    fig.tight_layout()
    (ROOT / "outputs" / "figures").mkdir(parents=True, exist_ok=True)
    fig.savefig(ROOT / "outputs" / "figures" / f"land_value_map_{tag}.png", dpi=180)
    plt.close(fig)


def predict_listings(model, meta, med):
    vp = pd.read_csv(ROOT / "data" / "processed" / "value_points.csv")
    feats = F.compute_features(vp)
    vp["tahmin_tl_m2"] = T.predict(feats, model, meta)
    # listings used in training: use the out-of-fold (spatial CV) prediction, i.e. a model that
    # never saw the listing, otherwise the fair-price check would be optimistic
    cvp = T.TAB / f"cv_predictions_{meta['version']}.csv"
    if cvp.exists():
        oof = pd.read_csv(cvp).dropna(subset=["id"])
        oof["id"] = oof["id"].astype(str)
        m = dict(zip(oof["id"], oof["predicted_cv"]))
        cv = vp["id"].astype(str).map(m)
        vp["tahmin_kaynagi"] = np.where(cv.notna(), "mekânsal CV (ilan görülmeden)", "nihai model")
        vp["tahmin_tl_m2"] = cv.fillna(vp["tahmin_tl_m2"])
    vp["tahmin_fiyat_tl"] = vp["tahmin_tl_m2"] * vp["m2"]
    vp["fiyat_orani"] = vp["unit_tl_m2"] / vp["tahmin_tl_m2"]
    band = 0.15
    vp["degerlendirme"] = np.select([vp["fiyat_orani"] < 1 - band, vp["fiyat_orani"] > 1 + band],
                                    ["Ucuz (değerinin altında)", "Pahalı (değerinin üstünde)"], "Makul")
    vp["endeks"] = vp["tahmin_tl_m2"] / med * 100
    vp["deger_sinifi"] = value_class(vp["endeks"])
    vp.to_csv(OUT / f"listings_predicted_{meta['version']}.csv", index=False, encoding="utf-8-sig")


if __name__ == "__main__":
    predict_grid()
