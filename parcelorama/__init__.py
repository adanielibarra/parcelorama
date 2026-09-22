# -*- coding: utf-8 -*-
def classFactory(iface):
    from .plugin import ParcelORamaPlugin
    return ParcelORamaPlugin(iface)
