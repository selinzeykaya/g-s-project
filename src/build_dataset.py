"""Join all features to the listing points and test spatial autocorrelation.

Outputs (data/processed/):
  value_points.gpkg / .geojson / shp/value_points.shp   points with all public attributes + features
  value_points.csv                                      same table without geometry
  regression_dataset.csv                                rows used by the models (model_kullan = True)
  lisa.gpkg + outputs/figures/lisa_map.png, moran.json  Global Moran's I and LISA
Only public variables are written: ilan_no / URL / ada-parsel stay in the private file.
"""
import json
import sys
from pathlib import Path

import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from esda.moran import Moran, Moran_Local  # noqa: E402
from libpysal.weights import KNN  # noqa: E402

sys.path.insert(0, str(Path(__file__).parent))
import features as F  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "value_points_raw.csv"
OUT = ROOT / "data" / "processed"
FIG = ROOT / "outputs" / "figures"

KEEP = ["id", "ilan_tarihi", "ilan_yasi_gun", "ilce", "mahalle", "imar_durumu", "imar_grup", "m2",
        "fiyat_tl", "unit_tl_m2", "kaks_emsal", "gabari", "tapu_durumu", "koord_yontemi",
        "latitude", "longitude", "x", "y", "model_kullan", "eleme_nedeni"]


def build():
    OUT.mkdir(parents=True, exist_ok=True)
    FIG.mkdir(parents=True, exist_ok=True)
    raw = pd.read_csv(RAW)
    raw = raw[raw["calisma_alani"]].copy()
    df = raw[KEEP].reset_index(drop=True)
    feats = F.compute_features(df)
    # ad-detail features are already columns of df; add the derived / GIS ones
    add = feats.drop(columns=["imar_grup", "kaks_emsal", "gabari"])
    add = add.rename(columns={"tapu_durumu": "tapu_grup"})
    full = pd.concat([df, add], axis=1)
    full["log_unit"] = np.log(full["unit_tl_m2"])

    gdf = gpd.GeoDataFrame(full, geometry=gpd.points_from_xy(full.x, full.y), crs=F.CRS)
    gdf.to_file(OUT / "value_points.gpkg", layer="value_points", driver="GPKG")
    gdf.to_crs(4326).to_file(OUT / "value_points.geojson", driver="GeoJSON")
    (OUT / "shp").mkdir(exist_ok=True)
    shp = gdf.copy()
    shp["model_kullan"] = shp["model_kullan"].astype(int)
    shp.rename(columns=lambda c: c[:10]).to_file(OUT / "shp" / "value_points.shp", encoding="utf-8")
    full.to_csv(OUT / "value_points.csv", index=False, encoding="utf-8-sig")

    reg = full[full["model_kullan"]].copy()
    cols = ["id", "latitude", "longitude", "x", "y", "unit_tl_m2", "ilce", "mahalle", "ilan_tarihi",
            "imar_grup", "kaks_emsal", "gabari", "m2", "log_m2", "tapu_grup"] + \
           [c for c in F.ALL_FEATURES if c not in F.AD_FEATURES]
    reg = reg[cols].rename(columns={"tapu_grup": "tapu_durumu"})
    reg.to_csv(OUT / "regression_dataset.csv", index=False, encoding="utf-8-sig")
    print("value_points:", len(full), "regression rows:", len(reg))
    return gdf[gdf["model_kullan"]].reset_index(drop=True)


def spatial_autocorrelation(g):
    y = g["log_unit"].values
    w = KNN.from_array(np.column_stack([g.x, g.y]), k=8)
    w.transform = "r"
    mi = Moran(y, w, permutations=999)
    lisa = Moran_Local(y, w, permutations=999, seed=42)
    labels = {1: "High-High", 2: "Low-High", 3: "Low-Low", 4: "High-Low"}
    sig = lisa.p_sim < 0.05
    g = g.copy()
    g["lisa_I"] = lisa.Is
    g["lisa_p"] = lisa.p_sim
    g["lisa_cluster"] = [labels[q] if s else "Not significant" for q, s in zip(lisa.q, sig)]
    g[["id", "unit_tl_m2", "imar_grup", "lisa_I", "lisa_p", "lisa_cluster", "geometry"]].to_file(
        OUT / "lisa.gpkg", layer="lisa", driver="GPKG")
    res = {"variable": "log(unit_tl_m2)", "weights": "KNN k=8, row-standardised", "n": int(len(y)),
           "moran_I": round(float(mi.I), 4), "expected_I": round(float(mi.EI), 4),
           "z": round(float(mi.z_sim), 2), "p_sim": float(mi.p_sim), "permutations": 999,
           "lisa_counts": g["lisa_cluster"].value_counts().to_dict()}
    (OUT / "moran.json").write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(res, indent=2, ensure_ascii=False))

    colors = {"High-High": "#d7191c", "Low-Low": "#2c7bb6", "High-Low": "#fdae61",
              "Low-High": "#abd9e9", "Not significant": "#d9d9d9"}
    ilce = gpd.read_file(F.OSM, layer="ilceler").to_crs(F.CRS)
    fig, ax = plt.subplots(figsize=(10, 7))
    ilce.boundary.plot(ax=ax, color="#555", lw=0.8)
    for k, c in colors.items():
        s = g[g["lisa_cluster"] == k]
        s.plot(ax=ax, color=c, markersize=14 if k != "Not significant" else 6,
               label=f"{k} ({len(s)})", edgecolor="k" if k != "Not significant" else "none", linewidth=0.3)
    ax.set_title(f"LISA clusters of land value (log TL/m²) — Global Moran's I = {mi.I:.3f}, p = {mi.p_sim:.3f}")
    ax.legend(loc="lower left", fontsize=8)
    ax.set_axis_off()
    fig.tight_layout()
    fig.savefig(FIG / "lisa_map.png", dpi=200)
    plt.close(fig)


if __name__ == "__main__":
    spatial_autocorrelation(build())
