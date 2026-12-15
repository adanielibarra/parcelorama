# -*- coding: utf-8 -*-
"""Clase principal del plugin Parcel-o-rama."""

import os

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import QAction
from qgis.core import QgsApplication

from .processing_provider import ParcelORamaProvider

ICON = os.path.join(os.path.dirname(__file__), "icon.png")


class ParcelORamaPlugin:

    def __init__(self, iface):
        self.iface = iface
        self.provider = None
        self.action = None
        self.dock = None
        self.tool = None

    def initProcessing(self):
        self.provider = ParcelORamaProvider()
        QgsApplication.processingRegistry().addProvider(self.provider)

    def initGui(self):
        self.initProcessing()
        self.action = QAction(QIcon(ICON), "Parcel-o-rama: split by area / cortar por área",
                              self.iface.mainWindow())
        self.action.setCheckable(True)
        self.action.triggered.connect(self.toggle_tool)
        self.iface.addToolBarIcon(self.action)
        self.iface.addPluginToVectorMenu("Parcel-o-rama", self.action)

    def toggle_tool(self, checked):
        from .map_tool import ParcelDock, ParcelMapTool
        canvas = self.iface.mapCanvas()
        if checked:
            if self.dock is None:
                self.dock = ParcelDock(self.iface.mainWindow())
                self.iface.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.dock)
                self.tool = ParcelMapTool(self.iface, self.dock)
                self.tool.setAction(self.action)
            self.dock.show()
            canvas.setMapTool(self.tool)
        else:
            if self.tool is not None and canvas.mapTool() == self.tool:
                canvas.unsetMapTool(self.tool)
            if self.dock is not None:
                self.dock.hide()

    def unload(self):
        if self.provider is not None:
            QgsApplication.processingRegistry().removeProvider(self.provider)
        if self.tool is not None:
            self.iface.mapCanvas().unsetMapTool(self.tool)
            self.tool.unload()
        if self.dock is not None:
            self.iface.removeDockWidget(self.dock)
            self.dock.deleteLater()
        if self.action is not None:
            self.iface.removePluginVectorMenu("Parcel-o-rama", self.action)
            self.iface.removeToolBarIcon(self.action)
