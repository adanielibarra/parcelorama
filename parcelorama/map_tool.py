# -*- coding: utf-8 -*-
"""Herramienta de mapa y panel de Parcel-o-rama."""

import os

from qgis.PyQt.QtCore import QCoreApplication, Qt
from qgis.PyQt.QtGui import QColor, QPixmap
from qgis.PyQt.QtWidgets import (
    QCheckBox, QComboBox, QDockWidget, QFrame, QDoubleSpinBox, QFormLayout, QHBoxLayout,
    QLabel, QPushButton, QVBoxLayout, QWidget,
)
from qgis.core import (
    Qgis, QgsCoordinateTransform, QgsFeatureRequest, QgsGeometry, QgsProject,
    QgsRectangle, QgsVectorLayer, QgsVectorLayerUtils, QgsWkbTypes, QgsPointXY,
)
from qgis.gui import QgsMapTool, QgsRubberBand

from . import core


HERE = os.path.dirname(__file__)
CREDITS = ("Daniel Ibarra Marinas<br>Facultad de Ingeniería y Ciencias<br>"
           "Universidad Autónoma de Tamaulipas<br>"
           '<a href="mailto:daniel.ibarra@uat.edu.mx">daniel.ibarra@uat.edu.mx</a>')


def _logo_label(filename, height=None, width=None):
    """QLabel con un logo del plugin; None si el archivo no existe."""
    path = os.path.join(HERE, filename)
    if not os.path.exists(path):
        return None
    pix = QPixmap(path)
    if pix.isNull():
        return None
    if width:
        pix = pix.scaledToWidth(width, Qt.TransformationMode.SmoothTransformation)
    elif height:
        pix = pix.scaledToHeight(height, Qt.TransformationMode.SmoothTransformation)
    lbl = QLabel()
    lbl.setPixmap(pix)
    lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
    return lbl


def tr(text):
    return QCoreApplication.translate("ParcelORama", text)


class ParcelDock(QDockWidget):
    """Panel con las opciones del corte."""

    def __init__(self, parent=None):
        super().__init__("Parcel-o-rama", parent)
        w = QWidget()
        lay = QVBoxLayout(w)

        # franja clara con los logos: UAT, FIC y Parcel-o-rama
        strip = QFrame()
        strip.setObjectName("logoStrip")
        strip.setStyleSheet("#logoStrip { background-color: #ffffff; border-radius: 4px; }")
        srow = QHBoxLayout(strip)
        srow.setContentsMargins(6, 6, 6, 6)
        srow.setSpacing(10)
        n_logos = 0
        for fn, h in (("logo_uat.png", 50), ("logo_fic.png", 50), ("logo.png", 54)):
            lbl = _logo_label(fn, height=h)
            if lbl is not None:
                srow.addWidget(lbl)
                n_logos += 1
        srow.addStretch()
        if n_logos:
            lay.addWidget(strip)

        self.info = QLabel(tr("Click a parcel of the active layer / Haz clic en una parcela de la capa activa"))
        self.info.setWordWrap(True)
        lay.addWidget(self.info)

        form = QFormLayout()
        self.side_combo = QComboBox()
        form.addRow(tr("Side / Lado"), self.side_combo)

        self.area_spin = QDoubleSpinBox()
        self.area_spin.setDecimals(3)
        self.area_spin.setRange(0, 1e12)
        self.area_spin.setSuffix(" m²")
        form.addRow(tr("Requested area / Área pedida"), self.area_spin)

        self.keep_combo = QComboBox()
        self.keep_combo.addItems([tr("Next to the chosen side / Pegada al lado elegido"), tr("On the opposite side / En el lado contrario")])
        form.addRow(tr("Area goes / El área queda"), self.keep_combo)

        self.mode_combo = QComboBox()
        self.mode_combo.addItems([tr("Ellipsoidal / Elipsoidal"), tr("Planar, CRS units / Plana, unidades del SRC")])
        form.addRow(tr("Area type / Tipo de área"), self.mode_combo)

        self.new_combo = QComboBox()
        self.new_combo.addItems([tr("The requested piece / La pieza pedida"), tr("The remainder / El resto")])
        form.addRow(tr("New feature / Entidad nueva"), self.new_combo)

        self.sagitta_spin = QDoubleSpinBox()
        self.sagitta_spin.setDecimals(3)
        self.sagitta_spin.setRange(0, 1000)
        self.sagitta_spin.setValue(0.10)
        form.addRow(tr("Sagitta / Flecha"), self.sagitta_spin)

        self.topo_check = QCheckBox(tr("Insert vertices into neighbours (layers in edit mode) / Insertar vértices en vecinas (capas en edición)"))
        self.topo_check.setChecked(True)
        form.addRow(self.topo_check)
        lay.addLayout(form)

        row = QHBoxLayout()
        self.preview_btn = QPushButton(tr("Preview / Vista previa"))
        self.apply_btn = QPushButton(tr("Apply / Aplicar"))
        self.clear_btn = QPushButton(tr("Clear / Limpiar"))
        for b in (self.preview_btn, self.apply_btn, self.clear_btn):
            row.addWidget(b)
        lay.addLayout(row)

        self.result = QLabel("")
        self.result.setWordWrap(True)
        lay.addWidget(self.result)
        lay.addStretch()

        credits = QLabel(CREDITS)
        credits.setAlignment(Qt.AlignmentFlag.AlignCenter)
        credits.setOpenExternalLinks(True)
        credits.setStyleSheet("color: gray; font-size: 9pt;")
        lay.addWidget(credits)
        self.setWidget(w)


class ParcelMapTool(QgsMapTool):
    """
    Clic dentro de una parcela: la selecciona.
    Clic cerca del borde de la parcela ya elegida: elige ese lado.
    """

    def __init__(self, iface, dock):
        self.iface = iface
        self.canvas = iface.mapCanvas()
        super().__init__(self.canvas)
        self.dock = dock
        self.layer = None
        self.feature = None
        self.sides = []
        self.last = None  # último resultado de vista previa

        self.rb_parcel = self._band(QColor(0, 0, 255, 0), 2, QgsWkbTypes.PolygonGeometry)
        self.rb_parcel.setStrokeColor(QColor(0, 0, 255, 200))
        self.rb_side = self._band(QColor(255, 140, 0, 255), 5, QgsWkbTypes.LineGeometry)
        self.rb_target = self._band(QColor(0, 180, 0, 90), 1, QgsWkbTypes.PolygonGeometry)
        self.rb_line = self._band(QColor(220, 0, 0, 255), 2, QgsWkbTypes.LineGeometry)

        d = self.dock
        d.side_combo.currentIndexChanged.connect(self._side_changed)
        d.sagitta_spin.valueChanged.connect(self._recompute_sides)
        d.preview_btn.clicked.connect(self.preview)
        d.apply_btn.clicked.connect(self.apply)
        d.clear_btn.clicked.connect(self.clear)
        for wdg in (d.area_spin, d.keep_combo, d.mode_combo):
            sig = wdg.valueChanged if hasattr(wdg, "valueChanged") else wdg.currentIndexChanged
            sig.connect(self._invalidate)

    # ------------------------------------------------------------------ util
    def _band(self, color, width, gtype):
        rb = QgsRubberBand(self.canvas, gtype)
        rb.setColor(color)
        if gtype == QgsWkbTypes.PolygonGeometry:
            rb.setFillColor(color)
            rb.setStrokeColor(QColor(0, 120, 0, 255))
        rb.setWidth(width)
        return rb

    def _reset_bands(self, keep_parcel=False):
        self.rb_side.reset(QgsWkbTypes.LineGeometry)
        self.rb_target.reset(QgsWkbTypes.PolygonGeometry)
        self.rb_line.reset(QgsWkbTypes.LineGeometry)
        if not keep_parcel:
            self.rb_parcel.reset(QgsWkbTypes.PolygonGeometry)

    def _tolerance_layer_units(self):
        """Radio de búsqueda en unidades de la capa."""
        r = QgsMapTool.searchRadiusMU(self.canvas)
        c = self.canvas.extent().center()
        p1 = self.toLayerCoordinates(self.layer, c)
        p2 = self.toLayerCoordinates(self.layer, QgsPointXY(c.x() + r, c.y()))
        return p1.distance(p2)

    def _msg(self, text, level=Qgis.MessageLevel.Info):
        self.iface.messageBar().pushMessage("Parcel-o-rama", text, level=level, duration=6)

    # --------------------------------------------------------------- eventos
    def canvasReleaseEvent(self, event):
        layer = self.iface.activeLayer()
        if not isinstance(layer, QgsVectorLayer) or \
                layer.geometryType() != QgsWkbTypes.PolygonGeometry:
            self._msg(tr("The active layer must be a polygon layer / La capa activa tiene que ser de polígonos"), Qgis.MessageLevel.Warning)
            return

        # ¿clic cerca del borde de la parcela actual? -> elegir lado
        if self.feature is not None and layer == self.layer:
            pt = self.toLayerCoordinates(layer, event.mapPoint())
            ring = QgsGeometry.fromPolylineXY(
                [p for p in core.single_polygon(self.feature.geometry())[0]])
            if ring.distance(QgsGeometry.fromPointXY(pt)) <= self._tolerance_layer_units():
                side = core.side_near_point(self.sides, pt)
                self.dock.side_combo.setCurrentIndex(side.rank - 1)
                return

        # si no, seleccionar la parcela bajo el cursor
        self.layer = layer
        pt = self.toLayerCoordinates(layer, event.mapPoint())
        tol = self._tolerance_layer_units()
        rect = QgsRectangle(pt.x() - tol, pt.y() - tol, pt.x() + tol, pt.y() + tol)
        req = QgsFeatureRequest().setFilterRect(rect)
        ptg = QgsGeometry.fromPointXY(pt)
        hit = None
        for f in layer.getFeatures(req):
            if f.geometry().contains(ptg):
                hit = f
                break
        if hit is None:
            return
        self.set_feature(hit)

    # -------------------------------------------------------------- lógica
    def set_feature(self, feat):
        self.feature = feat
        self.last = None
        self._reset_bands()
        self.rb_parcel.setToGeometry(feat.geometry(), self.layer)
        self._recompute_sides()

    def _recompute_sides(self):
        d = self.dock
        d.side_combo.blockSignals(True)
        d.side_combo.clear()
        d.side_combo.blockSignals(False)
        self.sides = []
        if self.feature is None:
            return
        try:
            self.sides = core.merged_sides(self.feature.geometry(), d.sagitta_spin.value())
        except core.ParcelError as e:
            d.info.setText(str(e))
            return
        try:
            calc = self._calc()
            area = calc.area(self.feature.geometry())
            d.info.setText(tr("Parcel / Parcela %s: %.3f m², %d sides / lados. Click a boundary to pick "
                              "the side / Clic en un borde para elegir lado") % (self.feature.id(), area, len(self.sides)))
        except core.ParcelError as e:
            d.info.setText(str(e))
        d.side_combo.blockSignals(True)
        for s in self.sides:
            d.side_combo.addItem(tr("Side / Lado %d  (%.2f m)") % (s.rank, s.length))
        d.side_combo.blockSignals(False)
        d.side_combo.setCurrentIndex(0)
        self._side_changed()

    def _side_changed(self, *args):
        self._invalidate()
        i = self.dock.side_combo.currentIndex()
        self.rb_side.reset(QgsWkbTypes.LineGeometry)
        if 0 <= i < len(self.sides):
            self.rb_side.setToGeometry(self.sides[i].geometry(), self.layer)

    def _invalidate(self, *args):
        self.last = None
        self.rb_target.reset(QgsWkbTypes.PolygonGeometry)
        self.rb_line.reset(QgsWkbTypes.LineGeometry)
        self.dock.result.setText("")

    def _calc(self):
        ctx = QgsProject.instance().transformContext()
        ell = QgsProject.instance().ellipsoid()
        if not ell or ell.upper() == "NONE":
            ell = None
        return core.AreaCalculator(self.dock.mode_combo.currentIndex(),
                                   self.layer.crs(), ctx, ell)

    def preview(self):
        d = self.dock
        if self.feature is None or not self.sides:
            self._msg(tr("Pick a parcel first / Primero elige una parcela"), Qgis.MessageLevel.Warning)
            return None
        side = self.sides[d.side_combo.currentIndex()]
        geom = self.feature.geometry()
        try:
            res = core.cut_by_area(geom, side, d.area_spin.value(), self._calc(),
                                   d.keep_combo.currentIndex())
        except core.ParcelError as e:
            d.result.setText("<b>%s</b>" % e)
            return None
        self.last = (res, side)
        self.rb_target.reset(QgsWkbTypes.PolygonGeometry)
        self.rb_target.setToGeometry(res["target_geom"], self.layer)
        self.rb_line.reset(QgsWkbTypes.LineGeometry)
        self.rb_line.setToGeometry(core.cut_line(side, geom, res["offset"]), self.layer)
        txt = tr("Requested / Pedida: %.3f m²  ·  Remainder / Resto: %.3f m²  ·  Offset / Paralela a: %.3f m") % (
            res["target_area_result"], res["rest_area_result"], res["offset"])
        if res["warnings"]:
            txt += "<br><b>" + "<br>".join(res["warnings"]) + "</b>"
        d.result.setText(txt)
        return res

    def apply(self):
        if self.last is None and self.preview() is None:
            return
        res, _side = self.last
        layer = self.layer
        if not layer.isEditable():
            if not layer.startEditing():
                self._msg(tr("The layer cannot be edited / No se puede editar la capa"), Qgis.MessageLevel.Critical)
                return
        new_is_target = self.dock.new_combo.currentIndex() == 0
        g_old = res["rest_geom"] if new_is_target else res["target_geom"]
        g_new = res["target_geom"] if new_is_target else res["rest_geom"]
        wkb = layer.wkbType()
        if not QgsWkbTypes.isMultiType(wkb):
            for g in (g_old, g_new):
                if g.isMultipart() and len(g.asGeometryCollection()) > 1:
                    self._msg(tr("One of the pieces is in several bits and the layer only takes single "
                                 "polygons: the cut is not applied, so no area is lost. Use Split "
                                 "in Processing / Una de las piezas ha quedado en varios trozos y "
                                 "la capa solo admite polígonos simples: no se aplica el corte "
                                 "para no perder área. Usa Split de Processing"), Qgis.MessageLevel.Critical)
                    return

        layer.beginEditCommand(tr("Parcel-o-rama: split parcel / cortar parcela"))
        try:
            ok = layer.changeGeometry(self.feature.id(), core.match_wkb(g_old, wkb))
            pk = set(layer.primaryKeyAttributes())
            attrs = {i: v for i, v in enumerate(self.feature.attributes()) if i not in pk}
            nf = QgsVectorLayerUtils.createFeature(layer, core.match_wkb(g_new, wkb), attrs)
            ok = ok and layer.addFeature(nf)
            if not ok:
                raise RuntimeError(tr("The layer did not accept the change / La capa no aceptó el cambio"))
            if self.dock.topo_check.isChecked():
                self._add_topo_points(layer, [g_old, g_new])
        except Exception as e:  # noqa
            layer.destroyEditCommand()
            self._msg(str(e), Qgis.MessageLevel.Critical)
            return
        layer.endEditCommand()
        layer.triggerRepaint()
        self._msg(tr("Parcel split. Check and save the layer edits / Parcela cortada. Revisa y guarda los cambios de la capa"), Qgis.MessageLevel.Success)
        self.clear()

    def _add_topo_points(self, src_layer, geoms):
        """Añade los vértices del corte a las entidades que los tocan."""
        targets = [src_layer] + [
            l for l in QgsProject.instance().mapLayers().values()
            if isinstance(l, QgsVectorLayer) and l is not src_layer and l.isEditable()
            and l.geometryType() == QgsWkbTypes.PolygonGeometry]
        for lyr in targets:
            for g in geoms:
                gg = QgsGeometry(g)
                if lyr.crs() != src_layer.crs():
                    gg.transform(QgsCoordinateTransform(
                        src_layer.crs(), lyr.crs(), QgsProject.instance()))
                lyr.addTopologicalPoints(gg)

    def clear(self):
        self.feature = None
        self.sides = []
        self.last = None
        self.dock.side_combo.clear()
        self.dock.result.setText("")
        self.dock.info.setText(tr("Click a parcel of the active layer / Haz clic en una parcela de la capa activa"))
        for rb, t in ((self.rb_parcel, QgsWkbTypes.PolygonGeometry),
                      (self.rb_side, QgsWkbTypes.LineGeometry),
                      (self.rb_target, QgsWkbTypes.PolygonGeometry),
                      (self.rb_line, QgsWkbTypes.LineGeometry)):
            rb.reset(t)

    def unload(self):
        self.clear()
        for rb in (self.rb_parcel, self.rb_side, self.rb_target, self.rb_line):
            self.canvas.scene().removeItem(rb)
