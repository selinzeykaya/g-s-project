"""ESA WorldCover v200 (GEE) at native 10 m -> local 30 m landcover (mode) and built_share (%)."""
import io, sys, zipfile
from pathlib import Path
import ee, numpy as np, rasterio, requests
from rasterio.transform import Affine
sys.path.insert(0, str(Path(__file__).parent))
from gee_export import study_region, OUT, CRS

def main(project):
    ee.Initialize(project=project)
    region = study_region()
    wc = ee.ImageCollection("ESA/WorldCover/v200").first().select("Map").toByte()
    url = wc.getDownloadURL({"region": region, "scale": 10, "crs": CRS, "format": "GEO_TIFF"})
    r = requests.get(url, timeout=900)
    if not r.ok:
        raise RuntimeError(r.text[:500])
    raw = OUT / "worldcover_10m.tif"
    data = r.content
    if data[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            data = z.read(z.namelist()[0])
    raw.write_bytes(data)
    with rasterio.open(raw) as src:
        a = src.read(1); tr = src.transform; prof = src.profile
    h, w = (a.shape[0] // 3) * 3, (a.shape[1] // 3) * 3
    blocks = a[:h, :w].reshape(h // 3, 3, w // 3, 3).transpose(0, 2, 1, 3).reshape(h // 3, w // 3, 9)
    built = (blocks == 50).mean(axis=2) * 100
    classes = np.array([10, 20, 30, 40, 50, 60, 70, 80, 90, 95, 100])
    counts = np.stack([(blocks == c).sum(axis=2) for c in classes], axis=2)
    mode = classes[counts.argmax(axis=2)].astype("float32")
    mode[blocks.max(axis=2) == 0] = np.nan
    tr30 = tr * Affine.scale(3)
    prof.update(height=h // 3, width=w // 3, transform=tr30, dtype="float32", count=1, nodata=np.nan, compress="deflate")
    for name, arr in (("landcover", mode), ("built_share", built.astype("float32"))):
        with rasterio.open(OUT / f"{name}.tif", "w", **prof) as dst:
            dst.write(arr, 1)
        print(name, arr.shape)

if __name__ == "__main__":
    main(sys.argv[1])
