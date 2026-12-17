"""Build a styled QGIS project (qgis/trabzon_arsa_degeri.qgz) with PyQGIS.

Run with QGIS's Python:
  "<QGIS>\\bin\\python-qgis-ltr.bat" qgis\\make_qgis_project.py
"""
import json
import sys
from pathlib import Path

from qgis.core import (QgsApplication, QgsCategorizedSymbolRenderer, QgsColorRampShader, QgsCoordinateReferenceSystem,
                       QgsFillSymbol, QgsLayerTreeGroup, QgsMarkerSymbol, QgsProject, QgsRasterLayer,
                       QgsRasterShader, QgsRendererCategory, QgsSingleBandPseudoColorRenderer, QgsVectorLayer,
                       QgsGraduatedSymbolRenderer, QgsRendererRange, QgsPalLayerSettings,
                       QgsVectorLayerSimpleLabeling, QgsTextFormat)
from qgis.PyQt.QtGui import QColor

ROOT = Path(__file__).resolve().parents[1]
reg = json.loads((ROOT / "models" / "registry.json").read_text(encoding="utf-8"))
VER = reg["current"]

app = QgsApplication([], False)
app.initQgis()
proj = QgsProject.instance()
proj.setCrs(QgsCoordinateReferenceSystem("EPSG:32637"))
proj.setTitle("Trabzon Arsa Değeri — CME434")
root = proj.layerTreeRoot()


def raster(path, name, stops, group, visible=True):
    lyr = QgsRasterLayer(str(path), name)
    assert lyr.isValid(), path
    shader = QgsRasterShader()
    ramp = QgsColorRampShader()
    ramp.setColorRampType(QgsColorRampShader.Interpolated)
    ramp.setColorRampItemList([QgsColorRampShader.ColorRampItem(v, QColor(c), lbl) for v, c, lbl in stops])
    vmin, vmax = stops[0][0], stops[-1][0]
    ramp.setMinimumValue(vmin)
    ramp.setMaximumValue(vmax)
    shader.setMinimumValue(vmin)
    shader.setMaximumValue(vmax)
    shader.setRasterShaderFunction(ramp)
    r = QgsSingleBandPseudoColorRenderer(lyr.dataProvider(), 1, shader)
    r.setClassificationMin(vmin)
    r.setClassificationMax(vmax)
    lyr.setRenderer(r)
    lyr.setOpacity(0.85)
    proj.addMapLayer(lyr, False)
    node = group.addLayer(lyr)
    node.setItemVisibilityChecked(visible)
    return lyr


def vector(path, name, group, layer=None, visible=True):
    uri = f"{path}|layername={layer}" if layer else str(path)
    lyr = QgsVectorLayer(uri, name, "ogr")
    assert lyr.isValid(), uri
    proj.addMapLayer(lyr, False)
    group.addLayer(lyr).setItemVisibilityChecked(visible)
    return lyr


def categorized(lyr, field, colors, size=2.6):
    cats = []
    for val, col in colors.items():
        s = QgsMarkerSymbol.createSimple({"name": "circle", "color": col, "outline_color": "#222222",
                                          "outline_width": "0.2", "size": str(size)})
        cats.append(QgsRendererCategory(val, s, val))
    lyr.setRenderer(QgsCategorizedSymbolRenderer(field, cats))


g_res = root.addGroup("Sonuçlar (model " + VER + ")")
g_pts = root.addGroup("İlanlar ve mekânsal analiz")
g_osm = root.addGroup("OSM katmanları")
g_rs = root.addGroup("Uydu öznitelikleri (GEE, 100 m ortalama)")

# --- vectors
ilce = vector(ROOT / "data/layers/osm.gpkg", "İlçe sınırları", g_res, "ilceler")
ilce.setRenderer(ilce.renderer().__class__(QgsFillSymbol.createSimple(
    {"color": "0,0,0,0", "outline_color": "#111111", "outline_width": "0.6"})))
ilce_lbl = QgsPalLayerSettings()
ilce_lbl.fieldName = "ilce"
fmt = QgsTextFormat()
fmt.setSize(11)
ilce_lbl.setFormat(fmt)
ilce.setLabeling(QgsVectorLayerSimpleLabeling(ilce_lbl))
ilce.setLabelsEnabled(True)

pred_csv = ROOT / "outputs/maps" / f"listings_predicted_{VER}.csv"
uri = (f"file:///{pred_csv.as_posix()}?type=csv&delimiter=,&xField=longitude&yField=latitude"
       f"&crs=EPSG:4326&encoding=UTF-8")
lst = QgsVectorLayer(uri, "İlanlar — adil fiyat değerlendirmesi", "delimitedtext")
proj.addMapLayer(lst, False)
g_pts.addLayer(lst)
categorized(lst, "degerlendirme", {"Ucuz (değerinin altında)": "#1a9641", "Makul": "#bdbdbd",
                                   "Pahalı (değerinin üstünde)": "#d7191c"})

vp = vector(ROOT / "data/processed/value_points.gpkg", "value_points — birim fiyat (TL/m²)", g_pts,
            "value_points", visible=False)
breaks = [(0, 1000, "#2c7bb6"), (1000, 2500, "#abd9e9"), (2500, 5000, "#ffffbf"), (5000, 15000, "#fdae61"),
          (15000, 1e7, "#d7191c")]
ranges = [QgsRendererRange(lo, hi, QgsMarkerSymbol.createSimple(
    {"name": "circle", "color": c, "outline_color": "#222", "size": "2.4"}), f"{lo:,.0f} – {hi:,.0f}" if hi < 1e7 else f"> {lo:,.0f}")
          for lo, hi, c in breaks]
vp.setRenderer(QgsGraduatedSymbolRenderer("unit_tl_m2", ranges))

lisa = vector(ROOT / "data/processed/lisa.gpkg", "LISA kümeleri (log TL/m²)", g_pts, "lisa", visible=False)
categorized(lisa, "lisa_cluster", {"High-High": "#d7191c", "Low-Low": "#2c7bb6", "High-Low": "#fdae61",
                                   "Low-High": "#abd9e9", "Not significant": "#e0e0e0"})

# --- result rasters
ov = json.loads((ROOT / "outputs/maps" / f"overlay_{VER}.json").read_text(encoding="utf-8"))
raster(ROOT / "outputs/maps" / f"index_{VER}.tif", "Fiyat endeksi (medyan = 100)",
       [(0, "#313695", "0"), (50, "#74add1", "50"), (100, "#ffffbf", "100 = medyan"),
        (200, "#f46d43", "200"), (300, "#a50026", "≥300")], g_res, visible=False)
lo, hi = ov["vmin"], ov["vmax"]
import math
steps = [lo * (hi / lo) ** (i / 4) for i in range(5)]
raster(ROOT / "outputs/maps" / f"value_{VER}.tif", "Tahmini arsa değeri (TL/m², 30 m)",
       [(v, c, f"{v:,.0f}") for v, c in zip(steps, ["#000004", "#51127c", "#b73779", "#fc8961", "#fcfdbf"])], g_res)

# --- OSM
for layer, name, col in [("ana_yollar", "Ana yollar", "#e31a1c"), ("toplu_tasima", "Toplu taşıma durakları", "#6a3d9a"),
                         ("okullar", "Okullar", "#ff7f00"), ("hastaneler", "Hastaneler", "#e7298a"),
                         ("parklar", "Parklar", "#33a02c"), ("universite", "Üniversiteler", "#1f78b4"),
                         ("kiyi", "Kıyı çizgisi", "#08519c"), ("dereler", "Dereler", "#6baed6")]:
    l = vector(ROOT / "data/layers/osm.gpkg", name, g_osm, layer, visible=False)
    sym = l.renderer().symbol()
    sym.setColor(QColor(col))

# --- remote sensing
rs = [("ndvi", "NDVI", -0.2, 0.9, ["#a50026", "#fee08b", "#1a9850"]),
      ("ndbi", "NDBI", -0.4, 0.2, ["#1a9850", "#ffffbf", "#a50026"]),
      ("night_lights", "Gece ışıkları VIIRS", 0, 40, ["#000000", "#fee391", "#ffffff"]),
      ("elevation", "Yükseklik (m)", 0, 2000, ["#1a9850", "#fee08b", "#8c510a"]),
      ("slope", "Eğim (°)", 0, 45, ["#ffffcc", "#fd8d3c", "#800026"]),
      ("built_share", "Yapılaşma oranı (%)", 0, 100, ["#f7f7f7", "#fc9272", "#67000d"]),
      ("road_density", "Yol yoğunluğu (km/km²)", 0, 30, ["#f7f7f7", "#9e9ac8", "#3f007d"])]
for f, name, a, b, cols in rs:
    p = ROOT / "data/layers/rasters_focal" / f"{f}.tif"
    if p.exists():
        raster(p, name, [(a, cols[0], f"{a}"), ((a + b) / 2, cols[1], f"{(a + b) / 2:g}"), (b, cols[2], f"{b}")],
               g_rs, visible=False)

# --- model result tables (open with right click → Open Attribute Table)
g_model = root.insertGroup(0, "Model sonuçları — sağ tık › Öznitelik tablosunu aç")
meta = reg["versions"][-1]
tables = [
    (f"cv_all_trials_{VER}.csv", "1) Tüm denemeler: algoritma, parametre, doğruluk (mekânsal CV)",
     "RandomForest, XGBoost ve LightGBM her biri 3 parametre setiyle denendi. Doğrulama: 2 km x 2 km "
     "mekânsal bloklarla 5 katlı GroupKFold. Hedef log(TL/m²). R2_log: log ölçeğinde R²; R2_TL, RMSE_TL, MAE_TL: "
     "TL/m² ölçeğinde; MAPE_%: medyan mutlak yüzde hata."),
    (f"model_comparison_{VER}.csv", "2) Model karşılaştırma (her algoritmanın en iyi ayarı)",
     f"Seçilen model: {meta['model']} {json.dumps(meta['params'])}. CV R² (log) = {meta['cv']['R2_log']:.3f}, "
     f"RMSE = {meta['cv']['RMSE_TL']:,.0f} TL/m², MAE = {meta['cv']['MAE_TL']:,.0f} TL/m², "
     f"medyan hata = %{meta['cv']['MAPE_%']:.0f}."),
    (f"shap_importance_{VER}.csv", "3) SHAP öznitelik önemi (en iyi model)",
     "Ortalama |SHAP| değeri: özniteliğin log(TL/m²) tahminine ortalama etkisi. Büyük = daha önemli."),
]
for fname, name, abstract in tables:
    p = ROOT / "outputs" / "tables" / fname
    t = QgsVectorLayer(f"file:///{p.as_posix()}?type=csv&delimiter=,&geomType=none&encoding=UTF-8", name,
                       "delimitedtext")
    md = t.metadata()
    md.setAbstract(abstract)
    t.setMetadata(md)
    proj.addMapLayer(t, False)
    g_model.addLayer(t)

# --- descriptions for every map layer (Properties › Metadata, and tooltip in the Layers panel)
DESC = {
    "Tahmini arsa değeri (TL/m², 30 m)": "En iyi modelin (" + meta["model"] + ") 30 m ızgarada tahmin ettiği arsa "
        "birim değeri. Referans parsel: Konut imarlı, 500 m², müstakil tapu. 890 bin hücre.",
    "Fiyat endeksi (medyan = 100)": f"Tahmini değer / çalışma alanı medyanı ({ov['median_tl_m2']:,.0f} TL/m²) x 100.",
    "İlanlar — adil fiyat değerlendirmesi": "İlan birim fiyatı / model tahmini. ±%15 içi Makul, altı Ucuz, "
        "üstü Pahalı. Eğitim ilanları için ilanı görmemiş modelin (mekânsal CV) tahmini kullanıldı.",
    "value_points — birim fiyat (TL/m²)": "Emlakjet/Hepsiemlak ilanlarındaki gerçek birim fiyat (fiyat / m²), "
        "tüm öznitelikleriyle.",
    "LISA kümeleri (log TL/m²)": "Yerel Moran's I (KNN k=8, 999 permütasyon, p<0.05). High-High: pahalı arsalar "
        "kümelenmiş; Low-Low: ucuzlar kümelenmiş. Global Moran's I = 0.53, p = 0.001.",
}
for lyr in proj.mapLayers().values():
    if lyr.name() in DESC:
        md = lyr.metadata()
        md.setAbstract(DESC[lyr.name()])
        lyr.setMetadata(md)
        lyr.serverProperties().setAbstract(DESC[lyr.name()])

pmd = proj.metadata()
pmd.setAbstract("CME434 Trabzon arsa değeri projesi. Model: " + meta["model"] + " " + json.dumps(meta["params"])
                + f". Mekânsal CV R² (log) {meta['cv']['R2_log']:.3f}, RMSE {meta['cv']['RMSE_TL']:,.0f} TL/m².")
proj.setMetadata(pmd)

# draw listings above the rasters: move the listings group right under the model tables
moved = g_pts.clone()
root.insertChildNode(root.children().index(g_res), moved)
root.removeChildNode(g_pts)

# start view: the three districts (also stored as <mapcanvas> extent below)
from qgis.core import QgsReferencedRectangle
ext = ilce.extent()
ext.scale(1.05)
proj.viewSettings().setDefaultViewExtent(QgsReferencedRectangle(ext, ilce.crs()))

out = ROOT / "qgis" / "trabzon_arsa_degeri.qgz"
qgs = ROOT / "qgis" / "trabzon_arsa_degeri.qgs"
proj.write(str(qgs))
# headless projects have no map canvas: add one so QGIS opens zoomed to Trabzon
import re, zipfile
xml = qgs.read_text(encoding="utf-8")
srs = re.search(r"<projectCrs>\s*(<spatialrefsys.*?</spatialrefsys>)\s*</projectCrs>", xml, re.S).group(1)
canvas = (f'<mapcanvas name="theMapCanvas" annotationsVisible="1"><units>meters</units><extent>'
          f'<xmin>{ext.xMinimum()}</xmin><ymin>{ext.yMinimum()}</ymin><xmax>{ext.xMaximum()}</xmax>'
          f'<ymax>{ext.yMaximum()}</ymax></extent><rotation>0</rotation><destinationsrs>{srs}</destinationsrs>'
          f'<rendermaptile>0</rendermaptile><expressionContextScope/></mapcanvas>')
xml = re.sub(r'<mapcanvas name="theMapCanvas".*?</mapcanvas>', "", xml, flags=re.S)
xml = xml.replace("</qgis>", canvas + "</qgis>")
qgs.write_text(xml, encoding="utf-8")
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    z.write(qgs, qgs.name)
qgs.unlink()
print("saved", out)
app.exitQgis()
