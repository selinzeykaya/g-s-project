import sys
from qgis.core import QgsApplication, QgsProject, QgsMapSettings, QgsMapRendererParallelJob
from qgis.PyQt.QtCore import QSize
from qgis.PyQt.QtGui import QColor
app = QgsApplication([], False); app.initQgis()
p = QgsProject.instance(); p.read(sys.argv[1])
ms = QgsMapSettings()
ms.setLayers([l for l in p.layerTreeRoot().checkedLayers() if l.isSpatial()])
ms.setDestinationCrs(p.crs()); ms.setExtent(p.viewSettings().defaultViewExtent())
ms.setOutputSize(QSize(1400, 1000)); ms.setBackgroundColor(QColor("white"))
j = QgsMapRendererParallelJob(ms); j.start(); j.waitForFinished()
j.renderedImage().save(sys.argv[2]); print("ok", ms.extent().toString(0))
app.exitQgis()
