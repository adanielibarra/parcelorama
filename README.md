<img src="parcelorama/logo.png" alt="Parcel-o-rama" height="90">

# Parcel-o-rama

QGIS plugin to split parcels by area. / Plugin de QGIS para dividir parcelas por área.

Daniel Ibarra Marinas · Universidad Autónoma de Tamaulipas, Facultad de Ingeniería y Ciencias · [daniel.ibarra@uat.edu.mx](mailto:daniel.ibarra@uat.edu.mx) · [ORCID 0000-0003-3683-4456](https://orcid.org/0000-0003-3683-4456)

**Manual (English and Spanish) / Manual (inglés y español):** [docs/Parcel-o-rama_manual.pdf](docs/Parcel-o-rama_manual.pdf)

## English

Parcel-o-rama cuts a parcel so that the pieces have the areas you ask for, and it finds the exact position of the cut by itself. It is meant for cadastral and planning work: segregations, subdivisions, road cessions and fitting parcels to the areas of a reference table. The seven tools are in the Processing Toolbox under **Parcel-o-rama**, and a map tool lets you work parcel by parcel with a preview.

| Tool | What it does |
| --- | --- |
| Split | One piece with a given area, cut parallel to a side |
| Equal | N pieces of equal area, cuts parallel to a side |
| Percent | Pieces with given percentages, cuts parallel to a side |
| Strip | A strip of fixed width along a side |
| Perpendicular | One piece with a given area, cut perpendicular to a side |
| Pivot | One piece with a given area, cut from a fixed point that rotates |
| Boundary | Moves the common boundary of two neighbours until one has a given area |

**Requirements.** QGIS 3.22 or later. Polygon layers in a projected coordinate system in metres (UTM, for example); layers in degrees, in feet or in Mercator (EPSG:3857) are refused.

**Installation.** Download the ZIP of the latest release, then in QGIS go to *Plugins › Manage and Install Plugins › Install from ZIP*.

## Español

Parcel-o-rama corta una parcela para que las piezas tengan las áreas que pides, y encuentra solo la posición exacta del corte. Está pensado para el trabajo de catastro y urbanismo: segregaciones, divisiones, cesiones para viario y ajuste de parcelas a las superficies de una tabla de referencia. Las siete herramientas están en la Caja de herramientas de Processing, dentro de **Parcel-o-rama**, y una herramienta de mapa permite trabajar parcela a parcela con vista previa.

| Herramienta | Qué hace |
| --- | --- |
| Split | Una pieza con un área dada, corte paralelo a un lado |
| Equal | N piezas de igual área, cortes paralelos a un lado |
| Percent | Piezas con los porcentajes indicados, cortes paralelos a un lado |
| Strip | Una franja de ancho fijo a lo largo de un lado |
| Perpendicular | Una pieza con un área dada, corte perpendicular a un lado |
| Pivot | Una pieza con un área dada, corte desde un punto fijo que gira |
| Boundary | Mueve el lindero común de dos vecinas hasta que una tiene el área dada |

**Requisitos.** QGIS 3.22 o superior. Capas de polígonos en un sistema proyectado en metros (UTM, por ejemplo); se rechazan las capas en grados, en pies o en Mercator (EPSG:3857).

**Instalación.** Descarga el ZIP de la última versión (*release*) y en QGIS ve a *Complementos › Administrar e instalar complementos › Instalar a partir de ZIP*.

## Citation / Cita

See [CITATION.cff](CITATION.cff) or the "Cite this repository" button. / Consulta [CITATION.cff](CITATION.cff) o el botón "Cite this repository".

## License / Licencia

GNU General Public License v2 or later / GPL v2 o posterior ([LICENSE](LICENSE)).
