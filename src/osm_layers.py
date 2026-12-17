"""Download OpenStreetMap layers for the study area once and store them locally.

The web application never calls OSM: it only reads data/layers/osm.gpkg.
Run:  python src/osm_layers.py
"""
from pathlib import Path

import geopandas as gpd
import osmnx as ox
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "layers" / "osm.gpkg"
CRS = "EPSG:32637"  # UTM 37N

DISTRICTS = ["Ortahisar, Trabzon, Türkiye", "Akçaabat, Trabzon, Türkiye", "Yomra, Trabzon, Türkiye"]

ox.settings.use_cache = True
ox.settings.cache_folder = str(ROOT / "data" / "cache" / "osmnx")
ox.settings.requests_timeout = 300


def study_area():
    parts = []
    for name in DISTRICTS:
        g = ox.geocode_to_gdf(name)[["geometry"]]
        g["ilce"] = name.split(",")[0]
        parts.append(g)
    return gpd.GeoDataFrame(pd.concat(parts, ignore_index=True), crs=4326)


def features(poly, tags):
    g = ox.features_from_polygon(poly, tags)
    g = g[["geometry"]].reset_index(drop=True)
    return g.to_crs(CRS)


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    ilce = study_area()
    ilce.to_crs(CRS).to_file(OUT, layer="ilceler", driver="GPKG")
    # 3 km buffer so distances near the boundary are not cut off
    area = ilce.to_crs(CRS).union_all().buffer(3000)
    poly = gpd.GeoSeries([area], crs=CRS).to_crs(4326).iloc[0]
    print("study area km2:", round(ilce.to_crs(CRS).area.sum() / 1e6, 1))

    layers = {
        "ana_yollar": {"highway": ["motorway", "trunk", "primary", "secondary"]},
        "toplu_tasima": {"highway": "bus_stop", "public_transport": ["platform", "stop_position", "station"]},
        "okullar": {"amenity": ["school", "kindergarten"]},
        "universite": {"amenity": ["university", "college"]},
        "hastaneler": {"amenity": ["hospital", "clinic"]},
        "parklar": {"leisure": ["park", "garden", "playground"]},
        "carsi_market": {"shop": ["supermarket", "mall", "convenience"]},
        "dereler": {"waterway": ["river", "stream"]},
        "kiyi": {"natural": "coastline"},
        "havalimani": {"aeroway": "aerodrome"},
    }
    for name, tags in layers.items():
        try:
            g = features(poly, tags)
        except Exception as e:  # noqa: BLE001
            print(f"{name}: FAILED {e}")
            continue
        # points are enough for distance; keep lines for roads/rivers/coast
        if name not in ("ana_yollar", "dereler", "kiyi"):
            g["geometry"] = g.geometry.representative_point()
        g.to_file(OUT, layer=name, driver="GPKG")
        print(f"{name}: {len(g)}")

    # all roads (for road density)
    roads = ox.graph_from_polygon(poly, network_type="drive", simplify=True)
    edges = ox.graph_to_gdfs(roads, nodes=False)[["highway", "geometry"]]
    edges["highway"] = edges["highway"].astype(str)
    edges.to_crs(CRS).to_file(OUT, layer="tum_yollar", driver="GPKG")
    print("tum_yollar:", len(edges))

    # city centre: Atatürk Alanı (Meydan), Trabzon
    centre = gpd.GeoDataFrame({"ad": ["Atatürk Alanı (Meydan)"]},
                              geometry=gpd.points_from_xy([39.7303], [41.0050]), crs=4326)
    centre.to_crs(CRS).to_file(OUT, layer="sehir_merkezi", driver="GPKG")


if __name__ == "__main__":
    main()
