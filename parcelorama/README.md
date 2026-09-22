![Parcel-o-rama](logo.png)

# Parcel-o-rama

## English

Split parcels by area. QGIS plugin (3.22 or later).

## Two ways to use it

**Processing, Split** (Toolbox > Parcel-o-rama > Split): one piece with a given area. Batch mode, usable in models. The area can be a fixed value or a field. Output: two features per parcel, with `po_part` (1 = requested piece, 2 = remainder, 0 = could not be split), `po_area`, `po_side_len`, `po_offset` and `po_status`.

**Map tool** (toolbar button or Vector menu). Click inside a parcel of the active layer to pick it; click near its boundary to pick the side. Preview in green (requested piece) and red (cut line). "Aplicar" edits the original feature and creates a new one with the same attributes (except the primary key). It does not save the layer.

## How it works

- **Sides**: consecutive segments are merged into one side while their inner vertices stay within the "sagitta" of the chord (0.10 by default, CRS units). Sides are then ranked by length: side 1 is the longest.
- **Parallel**: drawn parallel to the side chord (first to last vertex).
- **Cut**: the parcel is intersected with the half-plane behind the parallel (including whatever lies behind the line of the side); if several pieces appear (concave parcel), the one touching the side is kept and a warning is shown.
- **Position**: bisection on the offset until the area is within tolerance (0.001 m² by default).
- **Area**: ellipsoidal (project ellipsoid, or the layer CRS ellipsoid if none) or planar (CRS units). Both need a projected CRS.
- **Neighbours**: optionally, the new vertices are inserted into touching features of the same layer and of polygon layers in edit mode.

## Current limitations

- Single-part parcels only.
- Projected CRS in metres only (e.g. UTM); CRS in degrees or feet, and Mercator (EPSG:3857, Web Mercator), are rejected.
- The map tool covers Split only.
- Boundary works on exactly two selected parcels, not on the whole layer.

**Processing, Equal** (Toolbox > Parcel-o-rama > Equal): N pieces of equal area, all cuts parallel to the chosen side, computed on the original parcel. Map tool support for Equal: coming.

**Processing, Percent** (Toolbox > Parcel-o-rama > Percent): pieces by percentages written as `43.2;20.5;2.3` (decimal comma also works); the rest up to 100 becomes one more piece; if they add up to more than 100 the algorithm does not run.

**Processing, Strip**: a strip of fixed width (CRS units) along the chosen side.

**Processing, Perpendicular**: one piece with a given area, cut perpendicular to the chosen side; the piece goes left or right (standing on the side, looking in).

**Processing, Pivot**: one piece with a given area, cut by a straight line that starts at a fixed boundary point (corner number or a point clicked on the map) and rotates.

**Processing, Boundary**: two neighbouring parcels; their common boundary is moved parallel to itself until one of them has the requested area. The outline of both together does not change.

---

## Español

División de parcelas por área. Plugin de QGIS (3.22 o superior).

## Dos formas de usarlo

**Processing, Split** (Caja de herramientas > Parcel-o-rama > Split): una pieza con un área dada. Trabaja por lotes y se puede meter en modelos. El área puede ser un valor fijo o un campo. Salida: dos entidades por parcela, con `po_part` (1 = pieza pedida, 2 = resto, 0 = no se pudo cortar), `po_area`, `po_side_len`, `po_offset` y `po_status`.

**Herramienta de mapa** (botón en la barra o menú Vectorial). Clic dentro de una parcela de la capa activa para elegirla; clic cerca de su borde para elegir el lado. Vista previa en verde (pieza pedida) y rojo (línea de corte). "Aplicar" modifica la entidad original y crea una nueva con los mismos atributos (sin la clave primaria). No guarda la capa: eso lo decides tú.

## Cómo decide

- **Lados**: los segmentos consecutivos se fusionan en un lado mientras sus vértices intermedios no se separen de la cuerda más que la "flecha" (0,10 por defecto, unidades del SRC). Luego se ordenan por longitud: lado 1 es el más largo.
- **Paralela**: se traza paralela a la cuerda del lado (del primer al último vértice). Si el lado es curvo, la referencia es esa cuerda.
- **Corte**: la parcela se interseca con el semiplano por detrás de la paralela (incluido lo que quede por detrás de la recta del lado); si salen varios trozos (parcela cóncava) se toma el que toca el lado y se avisa.
- **Posición**: bisección sobre la distancia hasta que el área cae dentro de la tolerancia (0,001 m² por defecto).
- **Área**: elipsoidal (elipsoide del proyecto; si no hay, el del SRC de la capa) o plana (unidades del SRC). Las dos necesitan un SRC proyectado.
- **Vecinas**: con la casilla activada, los vértices nuevos se insertan en las entidades de la misma capa y de las capas de polígonos que estén en edición.

## Limitaciones de esta versión

- Solo parcelas de una parte.
- Solo SRC proyectado en metros (p. ej. UTM); los SRC en grados o en pies, y Mercator (EPSG:3857, Web Mercator), se rechazan.
- La herramienta de mapa solo hace Split.
- Boundary trabaja con dos parcelas seleccionadas, no con toda la capa.

**Processing, Equal** (Caja de herramientas > Parcel-o-rama > Equal): N piezas de igual área, todos los cortes paralelos al lado elegido y calculados sobre la parcela original. En la herramienta de mapa: pendiente.

**Processing, Percent** (Caja de herramientas > Parcel-o-rama > Percent): piezas por porcentajes escritos como `43,2;20,5;2,3` (también vale el punto); lo que falta hasta 100 es una pieza más; si suman más de 100 el algoritmo no se ejecuta.

**Processing, Strip**: franja de ancho fijo (unidades del SRC) a lo largo del lado elegido.

**Processing, Perpendicular**: una pieza con un área dada, con corte perpendicular al lado elegido; la pieza queda a la izquierda o a la derecha (de pie en el lado, mirando hacia dentro).

**Processing, Pivot**: una pieza con un área dada, con un corte recto que sale de un punto fijo del borde (número de esquina o punto marcado en el mapa) y gira.

**Processing, Boundary**: dos parcelas vecinas; su lindero común se mueve paralelo a sí mismo hasta que una de ellas tiene el área pedida. El contorno de las dos juntas no cambia.

## License / Licencia

GPL v2 or later / GPL v2 o posterior (LICENSE).

## Author / Autoría

Daniel Ibarra Marinas. Facultad de Ingeniería y Ciencias, Universidad Autónoma de Tamaulipas.

[daniel.ibarra@uat.edu.mx](mailto:daniel.ibarra@uat.edu.mx) · [Google Scholar](https://scholar.google.com/citations?user=5JgVP2MAAAAJ&hl=en) · [ResearchGate](https://www.researchgate.net/profile/Daniel-Ibarra-Marinas) · [ORCID](https://orcid.org/0000-0003-3683-4456)
