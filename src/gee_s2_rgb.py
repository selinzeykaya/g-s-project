"""Recent cloud-free Sentinel-2 RGB image of the study area from Google Earth Engine (report Figure 2).

Picks the acquisition date with the smallest cloud share over the study area between June and
December 2026, mosaics that day's tiles and saves a true-colour (B4-B3-B2) image with the image date.

    python src/gee_s2_rgb.py --project <your-cloud-project-id>
"""
import argparse
from pathlib import Path

import ee
import requests

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs" / "figures" / "sentinel2_rgb.jpg"
BBOX = [39.3935, 40.7311, 39.9038, 41.1017]  # Ortahisar, Akçaabat, Yomra (lon/lat)
START, END = "2026-06-01", "2026-12-15"
VIS = {"bands": ["B4", "B3", "B2"], "min": 0, "max": 2500, "gamma": 1.2}


def cloud_share(col, region, d):
    day = col.filterDate(ee.Date(d), ee.Date(d).advance(1, "day"))
    scl = day.mosaic().select("SCL")
    cloud = scl.eq(3).Or(scl.eq(8)).Or(scl.eq(9)).Or(scl.eq(10)).Or(scl.mask().Not()).unmask(1)
    frac = cloud.reduceRegion(ee.Reducer.mean(), region, 300, maxPixels=1e9).values().get(0)
    return ee.Feature(None, {"date": d, "cloud": frac})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", required=True)
    ee.Initialize(project=ap.parse_args().project)
    region = ee.Geometry.Rectangle(BBOX)
    col = ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED").filterBounds(region).filterDate(START, END)
    dates = col.aggregate_array("system:time_start").map(lambda t: ee.Date(t).format("YYYY-MM-dd")).distinct()
    best = ee.FeatureCollection(dates.map(lambda d: cloud_share(col, region, d))).sort("cloud").first()
    date = best.get("date").getInfo()
    img = col.filterDate(date, ee.Date(date).advance(1, "day")).mosaic().clip(region)
    url = img.visualize(**VIS).getThumbURL({"region": region, "dimensions": 2400, "format": "png"})
    OUT.parent.mkdir(parents=True, exist_ok=True)
    from io import BytesIO
    from PIL import Image
    Image.open(BytesIO(requests.get(url, timeout=300).content)).convert("RGB").save(OUT, quality=90)
    print(f"image date {date} -> {OUT}")


if __name__ == "__main__":
    main()
