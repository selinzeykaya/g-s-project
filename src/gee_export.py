"""Export the remote-sensing feature rasters from Google Earth Engine ONCE.

The rasters are written to data/layers/rasters/*.tif (UTM 37N, 30 m) and the web
application reads only these local files: no GEE call happens while it runs.

Run (after `earthengine authenticate`):
    python src/gee_export.py --project <your-cloud-project-id>
"""
import argparse
import io
import zipfile
from pathlib import Path

import ee
import geopandas as gpd
import requests

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "layers" / "rasters"
CRS = "EPSG:32637"
SCALE = 30

S2_START, S2_END = "2026-04-01", "2026-10-31"  # leaf-on season of the collection year


def study_region():
    ilce = gpd.read_file(ROOT / "data" / "layers" / "osm.gpkg", layer="ilceler")
    geom = ilce.union_all().buffer(3000).envelope  # rectangle around the 3 districts
    geom = gpd.GeoSeries([geom], crs=ilce.crs).to_crs(4326).iloc[0]
    return ee.Geometry.Rectangle(list(geom.bounds), proj="EPSG:4326", geodesic=False)


def mask_s2(img):
    scl = img.select("SCL")
    ok = scl.neq(3).And(scl.neq(8)).And(scl.neq(9)).And(scl.neq(10)).And(scl.neq(11))
    return img.updateMask(ok).divide(10000)


def build_layers(region):
    s2 = (ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED")
          .filterBounds(region).filterDate(S2_START, S2_END)
          .filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", 30))
          .map(mask_s2).median())
    ndvi = s2.normalizedDifference(["B8", "B4"]).rename("ndvi")
    ndbi = s2.normalizedDifference(["B11", "B8"]).rename("ndbi")
    mndwi = s2.normalizedDifference(["B3", "B11"]).rename("mndwi")

    dem = ee.ImageCollection("COPERNICUS/DEM/GLO30").filterBounds(region).select("DEM").mosaic() \
        .setDefaultProjection("EPSG:4326", None, 30).rename("elevation")
    slope = ee.Terrain.slope(dem).rename("slope")

    viirs = (ee.ImageCollection("NOAA/VIIRS/DNB/ANNUAL_V22").filterBounds(region)
             .sort("system:time_start", False).first().select("average").rename("night_lights"))

    wc = ee.ImageCollection("ESA/WorldCover/v200").first().select("Map").clip(region)
    landcover = wc.rename("landcover")
    built_share = wc.eq(50).reduceResolution(ee.Reducer.mean(), maxPixels=16) \
        .reproject(crs=CRS, scale=SCALE).multiply(100).rename("built_share")

    ghsl = ee.ImageCollection("JRC/GHSL/P2023A/GHS_BUILT_S")
    b2000 = ghsl.filter(ee.Filter.eq("system:index", "2000")).first().select("built_surface")
    b2020 = ghsl.filter(ee.Filter.eq("system:index", "2020")).first().select("built_surface")
    built_change = b2020.subtract(b2000).clip(region).rename("built_change")  # m2 built per 100 m cell

    return {
        "ndvi": ndvi, "ndbi": ndbi, "mndwi": mndwi,
        "elevation": dem, "slope": slope, "night_lights": viirs,
        "landcover": landcover, "built_share": built_share, "built_change": built_change,
    }


def download(img, name, region):
    url = img.toFloat().getDownloadURL({
        "region": region, "scale": SCALE, "crs": CRS, "format": "GEO_TIFF",
        "filePerBand": False,
    })
    r = requests.get(url, timeout=600)
    if not r.ok:
        raise RuntimeError(f"{name}: {r.status_code} {r.text[:500]}")
    path = OUT / f"{name}.tif"
    if r.content[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(r.content)) as z:
            path.write_bytes(z.read(z.namelist()[0]))
    else:
        path.write_bytes(r.content)
    print(f"{name}: {path.stat().st_size / 1e6:.1f} MB")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", required=True)
    args = ap.parse_args()
    ee.Initialize(project=args.project)
    OUT.mkdir(parents=True, exist_ok=True)
    region = study_region()
    for name, img in build_layers(region).items():
        if (OUT / f"{name}.tif").exists():
            print(name, "already downloaded")
            continue
        if name == "landcover":
            img = img.reduceResolution(ee.Reducer.mode(), maxPixels=16).reproject(crs=CRS, scale=SCALE)
        download(img, name, region)


if __name__ == "__main__":
    main()
