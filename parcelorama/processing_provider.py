# -*- coding: utf-8 -*-
"""Proveedor y algoritmo de Processing de Parcel-o-rama."""

import os

from qgis.PyQt.QtCore import QCoreApplication, QUrl, QVariant
from qgis.PyQt.QtGui import QIcon
from qgis.core import (
    QgsPointXY,
    QgsFeature,
    QgsFeatureSink,
    QgsField,
    QgsFields,
    QgsProcessing,
    QgsProcessingAlgorithm,
    QgsProcessingException,
    QgsProcessingParameterDefinition,
    QgsProcessingParameterEnum,
    QgsProcessingParameterFeatureSink,
    QgsProcessingParameterFeatureSource,
    QgsProcessingParameterField,
    QgsProcessingParameterNumber,
    QgsProcessingParameterPoint,
    QgsProcessingParameterString,
    QgsProcessingProvider,
    QgsWkbTypes,
)

from . import core

ICON = os.path.join(os.path.dirname(__file__), "icon.png")


def tr(text):
    return QCoreApplication.translate("ParcelORama", text)


HERE = os.path.dirname(__file__)
AUTHOR = "Daniel Ibarra Marinas"
EMAIL = "daniel.ibarra@uat.edu.mx"
LINKS = (
    ("Google Scholar", "https://scholar.google.com/citations?user=5JgVP2MAAAAJ&amp;hl=en"),
    ("ResearchGate", "https://www.researchgate.net/profile/Daniel-Ibarra-Marinas"),
    ("ORCID", "https://orcid.org/0000-0003-3683-4456"),
)


def _img(filename, height):
    """Etiqueta <img> para un logo de la carpeta del plugin ('' si no existe)."""
    path = os.path.join(HERE, filename)
    if not os.path.exists(path):
        return ""
    return '<img src="%s" height="%d">' % (QUrl.fromLocalFile(path).toString(), height)


def _logo_strip():
    """Franja clara con los logos: UAT, FIC y Parcel-o-rama, en ese orden."""
    imgs = " &nbsp; ".join(x for x in (
        _img("logo_uat.png", 62), _img("logo_fic.png", 62), _img("logo.png", 66)) if x)
    return ('<table cellspacing="0" cellpadding="6" bgcolor="#ffffff" '
            'style="background-color:#ffffff;"><tr><td>%s</td></tr></table>' % imgs)


def _lang(title):
    """Título de idioma grande pero sin negrita."""
    return ('<p style="margin-top:12px;"><span style="font-size:x-large; '
            'font-weight:normal;">%s</span></p>' % title)


MANUAL = os.path.join(HERE, "Parcel-o-rama_manual.pdf")


MANUAL_WEB = ("https://github.com/adanielibarra/parcelorama/blob/main/docs/"
              "Parcel-o-rama_manual.pdf")


def _manual_url():
    """Manual en PDF: copia local si viene en la carpeta del plugin; si no, la web."""
    if os.path.exists(MANUAL):
        return QUrl.fromLocalFile(MANUAL).toString()
    return MANUAL_WEB


def _manual_link(text):
    url = _manual_url()
    return '<p><a href="%s">%s</a></p>' % (url, text) if url else ""


def _page(en, es):
    return _one_line(_logo_strip()
                     + _lang("English") + _manual_link("User manual (PDF)")
                     + en + _credits()
                     + '<hr>' + _lang("Español") + _manual_link("Manual de usuario (PDF)")
                     + es + _credits())


HELP_EN = """
<h3>Parcel-o-rama: split parcels by area</h3>
<p><i>Plugin created by Daniel Ibarra Marinas of the Universidad Autónoma de Tamaulipas (Facultad de Ingeniería y Ciencias).</i></p>
<p>Parcel-o-rama splits each polygon (parcel) into two pieces with a straight
line <b>parallel to one of its sides</b>, placed exactly where one of the two
pieces reaches the <b>area you ask for</b>. It is meant for everyday cadastral
and planning work: segregations, subdivisions, adjusting plots to the areas of a
reparcelling or compensation project, or any case where the area is fixed and
the geometry has to follow it.</p>

<h4>How to use it</h4>
<ol>
<li>Choose the polygon layer. If there is a selection, you can run the tool on
the selected features only.</li>
<li>Choose the <b>side</b> the cut line must be parallel to, by its length rank
(1 = longest side).</li>
<li>Give the <b>requested area</b>: a single value for every parcel, or a numeric
field with a different area for each parcel.</li>
<li>Choose on which side the requested area must stay and which kind of area to
use (ellipsoidal or planar).</li>
<li>Run it and check the <i>po_status</i> field of the output.</li>
</ol>
<p>The plugin also installs a <b>map tool</b> (toolbar button and Vector menu)
for working parcel by parcel: click inside a parcel to pick it, click near its
boundary to pick the side, preview the result (requested piece in green, cut line
in red) and apply it to the layer.</p>

<h4>Parameters</h4>
<ul>
<li><b>Parcel layer</b>: polygon layer. Only single-part
parcels are split; multi-part parcels are copied to the output with
<i>po_part = 0</i> and the reason.</li>
<li><b>Side</b>: rank of the side by length after merging segments. 1 is
the longest, 2 the second longest, and so on. If a parcel has fewer sides than
the rank asked for, it is not split and the reason is reported.</li>
<li><b>Requested area</b>: in m² for ellipsoidal area, in squared
CRS units for planar area. It must be greater than zero and smaller than the
parcel area.</li>
<li><b>Requested area field</b> (optional): numeric field with
the requested area of each parcel. If given, it overrides the fixed value.</li>
<li><b>Requested area goes</b>: <i>next to the
chosen side</i> (the requested piece is the strip between the side and the cut
line) or <i>on the opposite side</i> (the requested piece is the rest of the
parcel).</li>
<li><b>Area type</b>: ellipsoidal or planar (see below).</li>
<li><b>Maximum sagitta</b> (advanced): tolerance used to merge
segments into sides. Default 0.10 CRS units.</li>
<li><b>Area tolerance</b> (advanced): maximum difference
allowed between the requested area and the result. Default 0.001 m².</li>
</ul>

<h4>How sides are found</h4>
<p>Real parcels are rarely clean polygons: a straight boundary may be stored as
several segments, and curved boundaries (roundabouts, street corners) are stored
as many short segments. Ranking raw segments by length would give meaningless
results. Parcel-o-rama first walks the outer ring and <b>merges consecutive
segments into one side</b> while every inner vertex stays within the maximum
sagitta of the chord joining the first and last vertex. With the default 0.10,
a straight side split in two segments counts as one side, and a curve is
broken into a few chords. Increase the sagitta if you want a curve to count
as a single side; the ends of the curve may then be absorbed by the straight sides
next to it.</p>
<p>The cut line is parallel to the <b>chord</b> of the chosen side (first to last
vertex), which for a straight side is the side itself.</p>

<h4>How the cut is computed</h4>
<p>The parcel is intersected with the half-plane that lies behind a parallel
line at distance <i>d</i> from the chosen side, so the piece also takes whatever
the parcel has behind the line of the side (as Equal and Percent do). The area of that piece grows with
<i>d</i>, so <i>d</i> is found by <b>bisection</b> until the area is within the
tolerance. This usually takes a few dozen iterations; the error is always
below the area tolerance (0.001 m², that is 10 cm², by default). The rest of the parcel is the geometric difference,
so both pieces always add up exactly to the original parcel: no gaps and no
overlaps between them.</p>
<p>In concave parcels the parallel line may cross the parcel more than once. In
that case the piece touching the chosen side is kept, the other bits stay in the
remainder, and a warning is written to <i>po_status</i>. If the requested area
cannot be reached with a parallel to that side, the parcel is not split and the
maximum reachable area is reported: try another side.</p>

<h4>Ellipsoidal or planar area</h4>
<p>Projected coordinate systems distort distances and areas. In UTM, for
example, the planar area of the same parcel differs from the ellipsoidal area by
anything from almost nothing to about two tenths of a percent, depending on how
far the parcel is from the central meridian. On large parcels that is several square metres.
<b>Ellipsoidal</b> area is the same value QGIS shows with <i>$area</i> and uses
the project ellipsoid (or the layer CRS ellipsoid if the project has none).
<b>Planar</b> area is the plain area in CRS units, which some reference
tables use. Check which one your reference table uses before running the tool.
All Parcel-o-rama tools need a projected CRS in metres (e.g. UTM); layers in degrees, in feet or in Mercator (such as EPSG:3857, Web Mercator) are refused.</p>

<h4>Output</h4>
<p>A new layer with all the original fields plus:</p>
<table border="1" cellspacing="0" cellpadding="3">
<tr><td><b>po_part</b></td><td>1 = piece with the requested area, 2 = remainder,
0 = parcel not split</td></tr>
<tr><td><b>po_area</b></td><td>area of the piece (with the chosen area type)</td></tr>
<tr><td><b>po_side_len</b></td><td>length of the side used</td></tr>
<tr><td><b>po_offset</b></td><td>distance from the side chord to the cut line</td></tr>
<tr><td><b>po_status</b></td><td>"ok", warnings, or the reason why the parcel was
not split</td></tr>
</table>
<p>The input layer is never modified by the Processing algorithm. The map tool
does edit the layer (the original feature keeps one piece and a new feature is
created for the other) but it does not save: you decide when to commit.</p>

<h4>Tips</h4>
<ul>
<li>Use the map tool first on one parcel to see which side has which rank.</li>
<li>If the side you want does not appear as expected, change the sagitta.</li>
<li>Filter the output by <i>po_part = 0</i> to find the parcels that need
attention.</li>
</ul>

<h4>Limitations of this version</h4>
<p>Single-part parcels only. Only cuts parallel to a side (for cuts perpendicular to a side, use
<i>Perpendicular</i>; for a strip of fixed width, <i>Strip</i>). For a cut from a fixed
point, <i>Pivot</i>; to move the common boundary of two parcels, <i>Boundary</i>. To divide a
parcel into N parts of equal area, use <i>Equal</i>; by percentages, use <i>Percent</i>.</p>
"""

HELP_ES = """
<h3>Parcel-o-rama: división de parcelas por área</h3>
<p><i>Plugin creado por Daniel Ibarra Marinas de la Universidad Autónoma de
Tamaulipas (Facultad de Ingeniería y Ciencias).</i></p>
<p>Parcel-o-rama corta cada polígono (parcela) en dos piezas con una línea recta
<b>paralela a uno de sus lados</b>, colocada justo donde una de las dos piezas
alcanza el <b>área que le pides</b>. Está pensado para el trabajo diario de
catastro y urbanismo: segregaciones, divisiones, ajuste de parcelas a las
superficies de un proyecto de reparcelación o de compensación, o cualquier caso
en el que el área está fijada y la geometría tiene que adaptarse a ella.</p>

<h4>Cómo se usa</h4>
<ol>
<li>Elige la capa de polígonos. Si hay selección, puedes trabajar solo con las
entidades seleccionadas.</li>
<li>Elige el <b>lado</b> al que será paralela la línea de corte, por su orden de
longitud (1 = el lado más largo).</li>
<li>Indica el <b>área pedida</b>: un valor para todas las parcelas o un campo
numérico con un área distinta para cada una.</li>
<li>Elige en qué lado queda el área pedida y qué tipo de área usar (elipsoidal o
plana).</li>
<li>Ejecuta y revisa el campo <i>po_status</i> de la salida.</li>
</ol>
<p>El plugin instala también una <b>herramienta de mapa</b> (botón en la barra y
menú Vectorial) para trabajar parcela a parcela: clic dentro de una parcela para
elegirla, clic cerca de su borde para elegir el lado, vista previa (pieza pedida
en verde, línea de corte en rojo) y aplicar a la capa.</p>

<h4>Parámetros</h4>
<ul>
<li><b>Capa de parcelas</b>: capa de polígonos. Solo se cortan parcelas de una
parte; las multiparte pasan a la salida con <i>po_part = 0</i> y el motivo.</li>
<li><b>Lado</b>: orden del lado por longitud, después de fusionar segmentos. 1 es
el más largo, 2 el segundo, etc. Si una parcela tiene menos lados que el número
pedido, no se corta y se indica el motivo.</li>
<li><b>Área pedida</b>: en m² si el área es elipsoidal, en unidades del SRC al
cuadrado si es plana. Tiene que ser mayor que cero y menor que el área de la
parcela.</li>
<li><b>Campo con el área pedida</b> (opcional): campo numérico con el área pedida
de cada parcela. Si se indica, manda sobre el valor fijo.</li>
<li><b>El área pedida queda</b>: <i>pegada al lado elegido</i> (la pieza pedida es
la franja entre el lado y la línea de corte) o <i>en el lado contrario</i> (la
pieza pedida es el resto de la parcela).</li>
<li><b>Tipo de área</b>: elipsoidal o plana (ver más abajo).</li>
<li><b>Flecha máxima</b> (avanzado): tolerancia para fusionar segmentos en lados.
Por defecto 0,10 unidades del SRC.</li>
<li><b>Tolerancia de área</b> (avanzado): diferencia máxima admitida entre el área
pedida y la obtenida. Por defecto 0,001 m².</li>
</ul>

<h4>Cómo se identifican los lados</h4>
<p>Las parcelas reales casi nunca son polígonos limpios: un lindero recto puede
estar guardado en varios segmentos, y los linderos curvos (rotondas, esquinas de
calle) en muchos segmentos cortos. Ordenar los segmentos tal cual daría
resultados sin sentido. Parcel-o-rama recorre primero el anillo exterior y
<b>fusiona segmentos consecutivos en un solo lado</b> mientras todos los
vértices intermedios queden a menos de la flecha máxima de la cuerda que une el
primer y el último vértice. Con el valor por defecto (0,10), un lado recto
partido en dos cuenta como uno, y una curva queda dividida en unas pocas
cuerdas. Sube la flecha si quieres que una curva cuente como un solo lado;
sus extremos pueden quedar entonces dentro de los lados rectos vecinos.</p>
<p>La línea de corte es paralela a la <b>cuerda</b> del lado elegido (del primer al
último vértice), que en un lado recto coincide con el propio lado.</p>

<h4>Cómo se calcula el corte</h4>
<p>La parcela se interseca con el semiplano que queda por detrás de una
paralela a distancia <i>d</i> del lado elegido, así que la pieza se queda también
con lo que la parcela tenga por detrás de la recta del lado (igual que Equal y
Percent). El área de esa pieza crece con <i>d</i>, así
que <i>d</i> se busca por <b>bisección</b> hasta que el área cae dentro de la
tolerancia. Suele bastar con unas decenas de iteraciones; el error queda
siempre por debajo de la tolerancia de área (0,001 m², es decir 10 cm², por
defecto). El resto de la parcela es la diferencia
geométrica, de modo que las dos piezas suman siempre exactamente la parcela
original: sin huecos ni solapes entre ellas.</p>
<p>En parcelas cóncavas la paralela puede cruzar la parcela más de una vez. En ese
caso se toma la pieza que toca el lado elegido, el resto de trozos queda en el
remanente y se deja un aviso en <i>po_status</i>. Si con una paralela a ese lado
no se puede llegar al área pedida, la parcela no se corta y se indica el área
máxima alcanzable: prueba con otro lado.</p>

<h4>Área elipsoidal o plana</h4>
<p>Los sistemas proyectados deforman distancias y áreas. En UTM, por ejemplo, el
área plana de una misma parcela difiere de la elipsoidal desde casi nada hasta
unas dos décimas por ciento, según lo lejos que esté la parcela del meridiano
central. En parcelas grandes eso son varios metros cuadrados. El área
<b>elipsoidal</b> es el mismo valor que da QGIS con <i>$area</i> y usa el
elipsoide del proyecto (o el del SRC de la capa si el proyecto no tiene). El área
<b>plana</b> es el área tal cual en unidades del SRC, que es la que usan algunas
tablas de referencia. Comprueba cuál usa tu tabla de referencia antes de cortar. Todas
las herramientas de Parcel-o-rama necesitan un SRC proyectado en metros (p. ej. UTM); las capas en grados, en pies o en Mercator (como EPSG:3857, Web Mercator) se rechazan.</p>

<h4>Salida</h4>
<p>Una capa nueva con todos los campos originales más:</p>
<table border="1" cellspacing="0" cellpadding="3">
<tr><td><b>po_part</b></td><td>1 = pieza con el área pedida, 2 = resto,
0 = parcela sin cortar</td></tr>
<tr><td><b>po_area</b></td><td>área de la pieza (con el tipo de área elegido)</td></tr>
<tr><td><b>po_side_len</b></td><td>longitud del lado usado</td></tr>
<tr><td><b>po_offset</b></td><td>distancia de la cuerda del lado a la línea de corte</td></tr>
<tr><td><b>po_status</b></td><td>"ok", avisos o el motivo por el que no se cortó</td></tr>
</table>
<p>El algoritmo de Processing nunca modifica la capa de entrada. La herramienta de
mapa sí edita la capa (la entidad original se queda con una pieza y se crea una
nueva con la otra), pero no guarda: tú decides cuándo confirmar los cambios.</p>

<h4>Consejos</h4>
<ul>
<li>Prueba primero con la herramienta de mapa en una parcela para ver qué lado
tiene cada número.</li>
<li>Si el lado que buscas no sale como esperas, cambia la flecha.</li>
<li>Filtra la salida por <i>po_part = 0</i> para localizar las parcelas que
necesitan atención.</li>
</ul>

<h4>Limitaciones de esta versión</h4>
<p>Solo parcelas de una parte. Solo cortes paralelos a un lado (para cortes perpendiculares, usa
<i>Perpendicular</i>; para una franja de ancho fijo, <i>Strip</i>). Para un corte desde un
punto fijo, <i>Pivot</i>; para mover el lindero común de dos parcelas, <i>Boundary</i>. Para dividir una
parcela en N partes de igual área, usa <i>Equal</i>; por porcentajes, <i>Percent</i>.</p>
"""


def _credits():
    links = " · ".join('<a href="%s">%s</a>' % (url, name) for name, url in LINKS)
    return (
        '<p><b>Parcel-o-rama</b><br>%s<br>'
        'Facultad de Ingeniería y Ciencias<br>'
        'Universidad Autónoma de Tamaulipas<br>'
        '<a href="mailto:%s">%s</a><br>%s</p>'
    ) % (AUTHOR, EMAIL, EMAIL, links)


def _one_line(html):
    """QGIS pinta cada salto de línea como salto visible: se aplana el HTML."""
    return " ".join(html.split())


def help_html():
    return _page(HELP_EN, HELP_ES)


HELP_EQ_EN = """
<h3>Parcel-o-rama: split parcels into equal parts</h3>
<p><i>Plugin created by Daniel Ibarra Marinas of the Universidad Autónoma de
Tamaulipas (Facultad de Ingeniería y Ciencias).</i></p>
<p><b>Equal</b> divides each parcel into <b>N pieces of exactly the same area</b>
with straight cut lines that are all <b>parallel to the side you choose</b>. It is
the tool for subdividing a plot into equal lots, sharing a parcel among several
owners in equal shares, or laying out strips of equal area along a road or a
boundary.</p>
<h4>How to use it</h4>
<ol>
<li>Choose the polygon layer (or tick <i>Selected features only</i>).</li>
<li>Choose the <b>side</b> the cuts must be parallel to, by its length rank
(1 = longest side).</li>
<li>Choose the <b>number of parts</b> (2 to 20).</li>
<li>Choose the area type (ellipsoidal or planar) and run.</li>
</ol>
<h4>Parameters</h4>
<ul>
<li><b>Parcel layer</b>: polygon layer. Only single-part parcels are divided;
multi-part parcels are copied to the output with <i>po_part = 0</i>.</li>
<li><b>Side</b>: rank of the side by length after merging segments (see the
help of <i>Split</i> for how sides are found).</li>
<li><b>Number of parts</b>: how many pieces of equal area you want.</li>
<li><b>Area type</b>: ellipsoidal (same value as <i>$area</i>) or planar (CRS
units). Equal means equal for the chosen area type.</li>
<li><b>Maximum sagitta</b> (advanced): tolerance used to merge segments into
sides. Default 0.10 CRS units.</li>
<li><b>Area tolerance</b> (advanced): maximum error allowed for each piece.
Default 0.001 m².</li>
</ul>
<h4>How it works</h4>
<p>All the cut lines are computed on the <b>original parcel</b>, not one after
the other on the remainder. This matters: after a first cut the remainder has
different sides, and cutting it again by "side 1" would give lines that are no
longer parallel. Here the k-th line is placed, by bisection, where the part of
the parcel behind it reaches exactly k/N of the total area. Each piece is then
the part of the parcel between two consecutive lines, so the pieces never
overlap, leave no gaps and add up exactly to the original parcel.</p>
<p>In concave parcels a line may cross the parcel more than once, and a piece
can end up in two or more separate bits. The piece is kept as a multi-part
feature (so all areas stay equal and nothing is lost) and a warning is written
in <i>po_status</i>. If you need every piece in one bit, try another side.</p>
<h4>Output</h4>
<p>A new layer with N features per parcel, all the original fields, plus:</p>
<table border="1" cellspacing="0" cellpadding="3">
<tr><td><b>po_part</b></td><td>1 = piece next to the chosen side, 2 = the next
one, ... N = the farthest; 0 = parcel not divided</td></tr>
<tr><td><b>po_parts</b></td><td>number of parts (N)</td></tr>
<tr><td><b>po_area</b></td><td>area of the piece</td></tr>
<tr><td><b>po_side_len</b></td><td>length of the side used</td></tr>
<tr><td><b>po_offset</b></td><td>distance from the side chord to the far cut
line of the piece (empty for the last piece)</td></tr>
<tr><td><b>po_status</b></td><td>"ok", warnings, or the reason why the parcel was
not divided</td></tr>
</table>
<p>The input layer is never modified.</p>
"""

HELP_EQ_ES = """
<h3>Parcel-o-rama: división de parcelas en partes iguales</h3>
<p><i>Plugin creado por Daniel Ibarra Marinas de la Universidad Autónoma de
Tamaulipas (Facultad de Ingeniería y Ciencias).</i></p>
<p><b>Equal</b> divide cada parcela en <b>N piezas exactamente de la misma área</b>
con líneas de corte rectas, todas <b>paralelas al lado que elijas</b>. Sirve para
dividir un solar en lotes iguales, repartir una parcela entre varios
propietarios a partes iguales o trazar franjas de igual superficie a lo largo de
un vial o de un lindero.</p>
<h4>Cómo se usa</h4>
<ol>
<li>Elige la capa de polígonos (o marca <i>Solo entidades seleccionadas</i>).</li>
<li>Elige el <b>lado</b> al que serán paralelos los cortes, por su orden de
longitud (1 = el lado más largo).</li>
<li>Elige el <b>número de partes</b> (de 2 a 20).</li>
<li>Elige el tipo de área (elipsoidal o plana) y ejecuta.</li>
</ol>
<h4>Parámetros</h4>
<ul>
<li><b>Capa de parcelas</b>: capa de polígonos. Solo se dividen parcelas de una
parte; las multiparte pasan a la salida con <i>po_part = 0</i>.</li>
<li><b>Lado</b>: orden del lado por longitud después de fusionar segmentos (en la
ayuda de <i>Split</i> se explica cómo se identifican los lados).</li>
<li><b>Número de partes</b>: cuántas piezas de igual área quieres.</li>
<li><b>Tipo de área</b>: elipsoidal (el mismo valor que <i>$area</i>) o plana
(unidades del SRC). Iguales quiere decir iguales con el tipo de área elegido.</li>
<li><b>Flecha máxima</b> (avanzado): tolerancia para fusionar segmentos en lados.
Por defecto 0,10 unidades del SRC.</li>
<li><b>Tolerancia de área</b> (avanzado): error máximo admitido en cada pieza. Por
defecto 0,001 m².</li>
</ul>
<h4>Cómo funciona</h4>
<p>Todas las líneas de corte se calculan sobre la <b>parcela original</b>, no una
detrás de otra sobre el resto. Esto importa: después de un primer corte el resto
tiene otros lados, y volver a cortarlo por "lado 1" daría líneas que ya no son
paralelas. Aquí la línea k se coloca, por bisección, donde la parte de la parcela
que queda detrás llega exactamente a k/N del área total. Cada pieza es la parte de
la parcela entre dos líneas consecutivas, así que las piezas nunca se solapan, no
dejan huecos y suman exactamente la parcela original.</p>
<p>En parcelas cóncavas una línea puede cruzar la parcela más de una vez y una
pieza puede quedar en dos o más trozos separados. La pieza se guarda como
entidad multiparte (así todas las áreas siguen iguales y no se pierde nada) y se
deja un aviso en <i>po_status</i>. Si necesitas cada pieza de una sola parte,
prueba con otro lado.</p>
<h4>Salida</h4>
<p>Una capa nueva con N entidades por parcela, todos los campos originales y
además:</p>
<table border="1" cellspacing="0" cellpadding="3">
<tr><td><b>po_part</b></td><td>1 = pieza pegada al lado elegido, 2 = la
siguiente, ... N = la más lejana; 0 = parcela sin dividir</td></tr>
<tr><td><b>po_parts</b></td><td>número de partes (N)</td></tr>
<tr><td><b>po_area</b></td><td>área de la pieza</td></tr>
<tr><td><b>po_side_len</b></td><td>longitud del lado usado</td></tr>
<tr><td><b>po_offset</b></td><td>distancia de la cuerda del lado a la línea de
corte más lejana de la pieza (vacío en la última)</td></tr>
<tr><td><b>po_status</b></td><td>"ok", avisos o el motivo por el que no se
dividió</td></tr>
</table>
<p>La capa de entrada nunca se modifica.</p>
"""


def help_equal_html():
    return _page(HELP_EQ_EN, HELP_EQ_ES)


HELP_PC_EN = """
<h3>Parcel-o-rama: split parcels by percentages</h3>
<p><i>Plugin created by Daniel Ibarra Marinas of the Universidad Autónoma de
Tamaulipas (Facultad de Ingeniería y Ciencias).</i></p>
<p><b>Percent</b> divides each parcel into pieces whose areas are the
<b>percentages you write</b>, with straight cut lines that are all <b>parallel
to the side you choose</b>. It is the tool for sharing a parcel among owners
with different shares, or for laying out lots whose areas are fixed as a
proportion of the whole.</p>
<h4>How to use it</h4>
<ol>
<li>Choose the polygon layer (or tick <i>Selected features only</i>).</li>
<li>Choose the <b>side</b> the cuts must be parallel to, by its length rank
(1 = longest side).</li>
<li>Write the <b>percentages</b> separated by semicolons, for example
<code>43.2;20.5;2.3</code>. A decimal comma also works:
<code>43,2;20,5;2,3</code>.</li>
<li>Choose the area type (ellipsoidal or planar) and run.</li>
</ol>
<h4>The percentages</h4>
<ul>
<li>Pieces are laid out in the order you write them, from the chosen side
outwards: the first percentage is the piece next to the side.</li>
<li>If they add up to less than 100, the rest becomes one more piece at the
far end. In the example, 43.2 + 20.5 + 2.3 = 66, so a fourth piece of 34 % is
added.</li>
<li>If they add up to exactly 100, there is no extra piece.</li>
<li>If they add up to more than 100, the algorithm <b>does not run</b> and tells
you by how much you are over.</li>
<li>Zero, negative or non-numeric values are rejected.</li>
<li>The same percentages are applied to every parcel in the layer.</li>
</ul>
<h4>How it works</h4>
<p>As in <i>Equal</i>, all the cut lines are computed on the <b>original
parcel</b>: the k-th line is placed, by bisection, where the part of the parcel
behind it reaches the sum of the first k percentages. Each piece is the part of
the parcel between two consecutive lines, so the pieces never overlap, leave no
gaps and add up exactly to the original parcel. In concave parcels a piece may
end up in several bits; it is kept as a multi-part feature and a warning is
written in <i>po_status</i>.</p>
<h4>Output</h4>
<p>A new layer with one feature per piece, all the original fields, plus:</p>
<table border="1" cellspacing="0" cellpadding="3">
<tr><td><b>po_part</b></td><td>1 = piece next to the chosen side, 2 = the next
one, and so on; 0 = parcel not divided</td></tr>
<tr><td><b>po_pct</b></td><td>percentage of the piece (the remainder piece gets
what was left up to 100)</td></tr>
<tr><td><b>po_area</b></td><td>area of the piece</td></tr>
<tr><td><b>po_side_len</b></td><td>length of the side used</td></tr>
<tr><td><b>po_offset</b></td><td>distance from the side chord to the far cut
line of the piece (empty for the last piece)</td></tr>
<tr><td><b>po_status</b></td><td>"ok", "remainder", warnings, or the reason why
the parcel was not divided</td></tr>
</table>
<p>The input layer is never modified.</p>
"""

HELP_PC_ES = """
<h3>Parcel-o-rama: división de parcelas por porcentajes</h3>
<p><i>Plugin creado por Daniel Ibarra Marinas de la Universidad Autónoma de
Tamaulipas (Facultad de Ingeniería y Ciencias).</i></p>
<p><b>Percent</b> divide cada parcela en piezas cuyas áreas son los
<b>porcentajes que escribas</b>, con líneas de corte rectas, todas
<b>paralelas al lado que elijas</b>. Sirve para repartir una parcela entre
propietarios con cuotas distintas, o para trazar lotes cuya superficie está
fijada como proporción del total.</p>
<h4>Cómo se usa</h4>
<ol>
<li>Elige la capa de polígonos (o marca <i>Solo entidades seleccionadas</i>).</li>
<li>Elige el <b>lado</b> al que serán paralelos los cortes, por su orden de
longitud (1 = el lado más largo).</li>
<li>Escribe los <b>porcentajes</b> separados por punto y coma, por ejemplo
<code>43,2;20,5;2,3</code>. También vale el punto decimal:
<code>43.2;20.5;2.3</code>.</li>
<li>Elige el tipo de área (elipsoidal o plana) y ejecuta.</li>
</ol>
<h4>Los porcentajes</h4>
<ul>
<li>Las piezas salen en el orden en que las escribes, desde el lado elegido
hacia fuera: el primer porcentaje es la pieza pegada al lado.</li>
<li>Si suman menos de 100, el resto es una pieza más al final. En el ejemplo,
43,2 + 20,5 + 2,3 = 66, así que se añade una cuarta pieza del 34 %.</li>
<li>Si suman exactamente 100, no hay pieza extra.</li>
<li>Si suman más de 100, el algoritmo <b>no se ejecuta</b> y te dice cuánto te
pasas.</li>
<li>Se rechazan los valores cero, negativos o que no sean números.</li>
<li>Los mismos porcentajes se aplican a todas las parcelas de la capa.</li>
</ul>
<h4>Cómo funciona</h4>
<p>Igual que en <i>Equal</i>, todas las líneas de corte se calculan sobre la
<b>parcela original</b>: la línea k se coloca, por bisección, donde la parte de la
parcela que queda detrás llega a la suma de los k primeros porcentajes. Cada
pieza es la parte de la parcela entre dos líneas consecutivas, así que las
piezas nunca se solapan, no dejan huecos y suman exactamente la parcela
original. En parcelas cóncavas una pieza puede quedar en varios trozos; se
guarda como entidad multiparte y se deja un aviso en <i>po_status</i>.</p>
<h4>Salida</h4>
<p>Una capa nueva con una entidad por pieza, todos los campos originales y
además:</p>
<table border="1" cellspacing="0" cellpadding="3">
<tr><td><b>po_part</b></td><td>1 = pieza pegada al lado elegido, 2 = la
siguiente, etc.; 0 = parcela sin dividir</td></tr>
<tr><td><b>po_pct</b></td><td>porcentaje de la pieza (la pieza de resto lleva lo
que faltaba hasta 100)</td></tr>
<tr><td><b>po_area</b></td><td>área de la pieza</td></tr>
<tr><td><b>po_side_len</b></td><td>longitud del lado usado</td></tr>
<tr><td><b>po_offset</b></td><td>distancia de la cuerda del lado a la línea de
corte más lejana de la pieza (vacío en la última)</td></tr>
<tr><td><b>po_status</b></td><td>"ok", "resto / remainder", avisos o el motivo por
el que no se dividió</td></tr>
</table>
<p>La capa de entrada nunca se modifica.</p>
"""


def help_percent_html():
    return _page(HELP_PC_EN, HELP_PC_ES)


HELP_ST_EN = """
<h3>Parcel-o-rama: cut a strip of fixed width</h3>
<p><i>Plugin created by Daniel Ibarra Marinas of the Universidad Autónoma de
Tamaulipas (Facultad de Ingeniería y Ciencias).</i></p>
<p><b>Strip</b> cuts from each parcel a <b>strip of fixed width</b> along the
side you choose, with a cut line parallel to that side. There is no target area:
the width decides. It is the tool for road widening and land given over to the
street, setbacks, easements or protection bands along a boundary.</p>
<h4>How to use it</h4>
<ol>
<li>Choose the polygon layer (or tick <i>Selected features only</i>).</li>
<li>Choose the <b>side</b> by its length rank (1 = longest side).</li>
<li>Give the <b>width</b> in CRS units (metres in UTM), or a numeric field with a
width for each parcel. If a field is given, the field wins.</li>
<li>Choose the area type used to report the areas, and run.</li>
</ol>
<h4>How it works</h4>
<p>The width is measured perpendicular to the <b>chord</b> of the side (first to
last vertex). The strip is the part of the parcel between that chord and the
parallel line at the given width; anything the parcel may have behind the line
of the side is not part of the strip. In concave parcels the parallel may cross
the parcel more than once: the bit touching the side is the strip and a warning
is written in <i>po_status</i>. If the width is equal to or larger than the depth
of the parcel from that side, the parcel is not cut. Widths need a projected CRS
(not degrees).</p>
<h4>Output</h4>
<table border="1" cellspacing="0" cellpadding="3">
<tr><td><b>po_part</b></td><td>1 = strip, 2 = remainder, 0 = parcel not cut</td></tr>
<tr><td><b>po_width</b></td><td>width used</td></tr>
<tr><td><b>po_area</b></td><td>area of the piece</td></tr>
<tr><td><b>po_side_len</b></td><td>length of the side used</td></tr>
<tr><td><b>po_status</b></td><td>"ok", warnings, or the reason why the parcel was
not cut</td></tr>
</table>
<p>The input layer is never modified.</p>
"""

HELP_ST_ES = """
<h3>Parcel-o-rama: corte de una franja de ancho fijo</h3>
<p><i>Plugin creado por Daniel Ibarra Marinas de la Universidad Autónoma de
Tamaulipas (Facultad de Ingeniería y Ciencias).</i></p>
<p><b>Strip</b> corta de cada parcela una <b>franja de ancho fijo</b> a lo largo
del lado que elijas, con una línea de corte paralela a ese lado. No hay área
objetivo: manda el ancho. Sirve para ensanches y cesiones de viario, retranqueos,
servidumbres o bandas de protección junto a un lindero.</p>
<h4>Cómo se usa</h4>
<ol>
<li>Elige la capa de polígonos (o marca <i>Solo entidades seleccionadas</i>).</li>
<li>Elige el <b>lado</b> por su orden de longitud (1 = el lado más largo).</li>
<li>Indica el <b>ancho</b> en unidades del SRC (metros en UTM), o un campo
numérico con el ancho de cada parcela. Si se indica campo, manda el campo.</li>
<li>Elige el tipo de área con el que se informan las áreas y ejecuta.</li>
</ol>
<h4>Cómo funciona</h4>
<p>El ancho se mide en perpendicular a la <b>cuerda</b> del lado (del primer al
último vértice). La franja es la parte de la parcela entre esa cuerda y la
paralela al ancho indicado; lo que la parcela pueda tener por detrás de la recta
del lado no entra en la franja. En parcelas cóncavas la paralela puede cruzar la
parcela más de una vez: la franja es el trozo que toca el lado y se deja un aviso
en <i>po_status</i>. Si el ancho es igual o mayor que el fondo de la parcela
desde ese lado, la parcela no se corta. Los anchos necesitan un SRC proyectado (no
en grados).</p>
<h4>Salida</h4>
<table border="1" cellspacing="0" cellpadding="3">
<tr><td><b>po_part</b></td><td>1 = franja, 2 = resto, 0 = parcela sin cortar</td></tr>
<tr><td><b>po_width</b></td><td>ancho usado</td></tr>
<tr><td><b>po_area</b></td><td>área de la pieza</td></tr>
<tr><td><b>po_side_len</b></td><td>longitud del lado usado</td></tr>
<tr><td><b>po_status</b></td><td>"ok", avisos o el motivo por el que no se
cortó</td></tr>
</table>
<p>La capa de entrada nunca se modifica.</p>
"""

HELP_PP_EN = """
<h3>Parcel-o-rama: cut perpendicular to a side</h3>
<p><i>Plugin created by Daniel Ibarra Marinas of the Universidad Autónoma de
Tamaulipas (Facultad de Ingeniería y Ciencias).</i></p>
<p><b>Perpendicular</b> splits each parcel with a straight line <b>perpendicular
to the side you choose</b>, placed where one of the two pieces reaches the
<b>area you ask for</b>. It is the tool for dividing a plot along its frontage:
each piece keeps part of the street front.</p>
<h4>How to use it</h4>
<ol>
<li>Choose the polygon layer (or tick <i>Selected features only</i>).</li>
<li>Choose the <b>side</b> by its length rank (1 = longest side). Usually the
street front.</li>
<li>Give the <b>requested area</b>, or a numeric field with the area for each
parcel. If a field is given, the field wins.</li>
<li>Choose whether the requested area goes to the <b>left</b> or to the
<b>right</b>: imagine you are standing on the chosen side, looking into the
parcel.</li>
<li>Choose the area type and run.</li>
</ol>
<h4>How it works</h4>
<p>The cut line is perpendicular to the <b>chord</b> of the side (first to last
vertex). It is moved across the whole parcel and placed by bisection where the
piece on the chosen hand reaches the requested area. Both pieces are cut from
the original parcel with the same line, so they never overlap and leave no gaps.
In concave parcels a piece may end up in several bits; it is kept as a
multi-part feature and a warning is written in <i>po_status</i>.</p>
<h4>Output</h4>
<table border="1" cellspacing="0" cellpadding="3">
<tr><td><b>po_part</b></td><td>1 = piece with the requested area, 2 = remainder,
0 = parcel not cut</td></tr>
<tr><td><b>po_area</b></td><td>area of the piece</td></tr>
<tr><td><b>po_side_len</b></td><td>length of the side used</td></tr>
<tr><td><b>po_status</b></td><td>"ok", warnings, or the reason why the parcel was
not cut</td></tr>
</table>
<p>The input layer is never modified.</p>
"""

HELP_PP_ES = """
<h3>Parcel-o-rama: corte perpendicular a un lado</h3>
<p><i>Plugin creado por Daniel Ibarra Marinas de la Universidad Autónoma de
Tamaulipas (Facultad de Ingeniería y Ciencias).</i></p>
<p><b>Perpendicular</b> corta cada parcela con una línea recta <b>perpendicular
al lado que elijas</b>, colocada donde una de las dos piezas alcanza el <b>área
que le pides</b>. Sirve para dividir un solar a lo largo de su fachada: cada pieza
se queda con parte del frente a la calle.</p>
<h4>Cómo se usa</h4>
<ol>
<li>Elige la capa de polígonos (o marca <i>Solo entidades seleccionadas</i>).</li>
<li>Elige el <b>lado</b> por su orden de longitud (1 = el lado más largo).
Normalmente, el frente a la calle.</li>
<li>Indica el <b>área pedida</b>, o un campo numérico con el área de cada parcela.
Si se indica campo, manda el campo.</li>
<li>Elige si el área pedida queda a la <b>izquierda</b> o a la <b>derecha</b>:
imagina que estás de pie sobre el lado elegido, mirando hacia el interior de la
parcela.</li>
<li>Elige el tipo de área y ejecuta.</li>
</ol>
<h4>Cómo funciona</h4>
<p>La línea de corte es perpendicular a la <b>cuerda</b> del lado (del primer al
último vértice). Se desplaza a lo ancho de toda la parcela y se coloca por
bisección donde la pieza del lado elegido alcanza el área pedida. Las dos piezas
se cortan de la parcela original con la misma línea, así que nunca se solapan ni
dejan huecos. En parcelas cóncavas una pieza puede quedar en varios trozos; se
guarda como entidad multiparte y se deja un aviso en <i>po_status</i>.</p>
<h4>Salida</h4>
<table border="1" cellspacing="0" cellpadding="3">
<tr><td><b>po_part</b></td><td>1 = pieza con el área pedida, 2 = resto,
0 = parcela sin cortar</td></tr>
<tr><td><b>po_area</b></td><td>área de la pieza</td></tr>
<tr><td><b>po_side_len</b></td><td>longitud del lado usado</td></tr>
<tr><td><b>po_status</b></td><td>"ok", avisos o el motivo por el que no se
cortó</td></tr>
</table>
<p>La capa de entrada nunca se modifica.</p>
"""


def help_strip_html():
    return _page(HELP_ST_EN, HELP_ST_ES)


def help_perp_html():
    return _page(HELP_PP_EN, HELP_PP_ES)


HELP_PV_EN = """
<h3>Parcel-o-rama: cut from a fixed point</h3>
<p><i>Plugin created by Daniel Ibarra Marinas of the Universidad Autónoma de
Tamaulipas (Facultad de Ingeniería y Ciencias).</i></p>
<p><b>Pivot</b> splits each parcel with a straight cut that <b>starts at a fixed
point of the boundary</b> (a corner, a boundary mark, a point on a side) and
rotates until the piece reaches the <b>area you ask for</b>. It is the tool for
real segregations where the new boundary must start at a given landmark.</p>
<h4>How to use it</h4>
<ol>
<li>Choose the polygon layer (or tick <i>Selected features only</i>).</li>
<li>Give the <b>pivot</b> in one of two ways:
<ul>
<li><b>Corner number</b>: corners are numbered clockwise starting from the
northernmost corner (1). Corners are the ends of the merged sides, so a curve
may count as several corners.</li>
<li><b>Pivot point</b> (optional): click on the map with the button next to the
parameter. It is snapped to the nearest point of the parcel boundary, and it
overrides the corner number. Parcels whose boundary is farther than the snapping
distance are not cut.</li>
</ul></li>
<li>Give the <b>requested area</b>, or a numeric field with the area for each
parcel. If a field is given, the field wins.</li>
<li>Choose the <b>direction</b>: the requested piece starts at the pivot and runs
along the boundary <b>clockwise</b> or <b>counterclockwise</b>.</li>
<li>Choose the area type and run.</li>
</ol>
<h4>How it works</h4>
<p>From the pivot, a ray is rotated through the inside of the parcel, from one
side of the corner to the other. For each angle the cut runs from the pivot to
the first point where the ray leaves the parcel, which splits the parcel into two
pieces. The angle is found by bisection until the requested piece is within the
tolerance. Both pieces are built from the same cut, so they never overlap and
leave no gaps.</p>
<p>In concave parcels the first exit point can jump from one part of the boundary
to another while the ray rotates, and some areas cannot be reached with a single
straight cut from that point. In that case the parcel is not cut and the area
that can be reached is reported: try another point or the other direction.</p>
<h4>Output</h4>
<table border="1" cellspacing="0" cellpadding="3">
<tr><td><b>po_part</b></td><td>1 = piece with the requested area, 2 = remainder,
0 = parcel not cut</td></tr>
<tr><td><b>po_area</b></td><td>area of the piece</td></tr>
<tr><td><b>po_pivot_x, po_pivot_y</b></td><td>coordinates of the pivot actually
used (after snapping)</td></tr>
<tr><td><b>po_status</b></td><td>"ok", warnings, or the reason why the parcel was
not cut</td></tr>
</table>
<p>The input layer is never modified.</p>
"""

HELP_PV_ES = """
<h3>Parcel-o-rama: corte desde un punto fijo</h3>
<p><i>Plugin creado por Daniel Ibarra Marinas de la Universidad Autónoma de
Tamaulipas (Facultad de Ingeniería y Ciencias).</i></p>
<p><b>Pivot</b> corta cada parcela con un corte recto que <b>sale de un punto fijo
del borde</b> (una esquina, un mojón, un punto de un lado) y gira hasta que la
pieza alcanza el <b>área que le pides</b>. Sirve para segregaciones reales en las
que el lindero nuevo tiene que arrancar de una referencia concreta.</p>
<h4>Cómo se usa</h4>
<ol>
<li>Elige la capa de polígonos (o marca <i>Solo entidades seleccionadas</i>).</li>
<li>Indica el <b>punto de giro</b> de una de estas dos formas:
<ul>
<li><b>Número de esquina</b>: las esquinas se numeran en sentido horario
empezando por la más al norte (1). Las esquinas son los extremos de los lados
fusionados, así que una curva puede contar como varias esquinas.</li>
<li><b>Punto de giro</b> (opcional): haz clic en el mapa con el botón que hay junto
al parámetro. Se ajusta al punto más cercano del borde de la parcela y manda
sobre el número de esquina. Las parcelas cuyo borde quede más lejos que la
distancia de ajuste no se cortan.</li>
</ul></li>
<li>Indica el <b>área pedida</b>, o un campo numérico con el área de cada parcela.
Si se indica campo, manda el campo.</li>
<li>Elige el <b>sentido</b>: la pieza pedida arranca en el punto de giro y sigue el
borde en sentido <b>horario</b> o <b>antihorario</b>.</li>
<li>Elige el tipo de área y ejecuta.</li>
</ol>
<h4>Cómo funciona</h4>
<p>Desde el punto de giro se hace girar un rayo por el interior de la parcela, de
un lado de la esquina al otro. Para cada ángulo, el corte va del punto de giro al
primer punto por donde el rayo sale de la parcela, y eso la divide en dos piezas.
El ángulo se busca por bisección hasta que la pieza pedida cae dentro de la
tolerancia. Las dos piezas salen del mismo corte, así que nunca se solapan ni
dejan huecos.</p>
<p>En parcelas cóncavas el primer punto de salida puede saltar de una parte del
borde a otra mientras el rayo gira, y hay áreas a las que no se llega con un solo
corte recto desde ese punto. En ese caso la parcela no se corta y se indica el
área a la que sí se llega: prueba con otro punto o con el otro sentido.</p>
<h4>Salida</h4>
<table border="1" cellspacing="0" cellpadding="3">
<tr><td><b>po_part</b></td><td>1 = pieza con el área pedida, 2 = resto,
0 = parcela sin cortar</td></tr>
<tr><td><b>po_area</b></td><td>área de la pieza</td></tr>
<tr><td><b>po_pivot_x, po_pivot_y</b></td><td>coordenadas del punto de giro usado
(después del ajuste)</td></tr>
<tr><td><b>po_status</b></td><td>"ok", avisos o el motivo por el que no se
cortó</td></tr>
</table>
<p>La capa de entrada nunca se modifica.</p>
"""

HELP_BD_EN = """
<h3>Parcel-o-rama: move the common boundary of two parcels</h3>
<p><i>Plugin created by Daniel Ibarra Marinas of the Universidad Autónoma de
Tamaulipas (Facultad de Ingeniería y Ciencias).</i></p>
<p><b>Boundary</b> takes <b>two neighbouring parcels</b> and moves their common
boundary, parallel to itself, until one of them has the <b>area you ask for</b>.
The other one keeps the rest. The outer outline of the two parcels together does
not change, so roads and other neighbours are never touched. It is the tool for
fitting parcels to the areas of a reference table.</p>
<h4>How to use it</h4>
<ol>
<li>Select <b>exactly two</b> neighbouring parcels in the layer and tick
<i>Selected features only</i>.</li>
<li>Say which one gets the requested area: choose an <b>identifier field</b> and
write its <b>value</b> for that parcel (for example field <i>code</i>, value
<i>AE 1.2.1</i>).</li>
<li>Give the <b>requested area</b> for that parcel.</li>
<li>Choose the area type and run.</li>
</ol>
<h4>How it works</h4>
<p>The common boundary is found and its segments are merged into straight
stretches with the same rule used for sides (maximum sagitta). Only the
<b>longest straight stretch</b> is moved. The parcel that has to shrink loses a
strip along that stretch, and the other parcel gains it. The width of the strip
is found by bisection. The ends of the moved stretch slide along the boundary
they touch (the outer outline or another stretch of the common boundary), so the
outline of the two parcels together stays exactly the same.</p>
<p>The requested area must be between 0 and the area of the two parcels together.
If the two parcels do not share a boundary, overlap, or only touch at a point,
nothing is done and the reason is reported.</p>
<h4>Output</h4>
<p>A new layer with the two parcels, all their fields, plus:</p>
<table border="1" cellspacing="0" cellpadding="3">
<tr><td><b>po_area</b></td><td>new area of the parcel</td></tr>
<tr><td><b>po_shift</b></td><td>distance the stretch was moved (positive: towards
the other parcel)</td></tr>
<tr><td><b>po_seg_len</b></td><td>length of the stretch that was moved</td></tr>
<tr><td><b>po_status</b></td><td>"ok" or warnings</td></tr>
</table>
<p>The input layer is never modified.</p>
"""

HELP_BD_ES = """
<h3>Parcel-o-rama: mover el lindero común de dos parcelas</h3>
<p><i>Plugin creado por Daniel Ibarra Marinas de la Universidad Autónoma de
Tamaulipas (Facultad de Ingeniería y Ciencias).</i></p>
<p><b>Boundary</b> toma <b>dos parcelas vecinas</b> y mueve su lindero común,
paralelo a sí mismo, hasta que una de ellas tiene el <b>área que le pides</b>. La
otra se queda con el resto. El contorno exterior de las dos parcelas juntas no
cambia, así que viales y demás vecinas nunca se tocan. Sirve para ajustar
parcelas a las superficies de una tabla de referencia.</p>
<h4>Cómo se usa</h4>
<ol>
<li>Selecciona <b>exactamente dos</b> parcelas vecinas en la capa y marca <i>Solo
entidades seleccionadas</i>.</li>
<li>Indica cuál recibe el área pedida: elige un <b>campo identificador</b> y
escribe su <b>valor</b> en esa parcela (por ejemplo campo <i>code</i>, valor
<i>AE 1.2.1</i>).</li>
<li>Indica el <b>área pedida</b> para esa parcela.</li>
<li>Elige el tipo de área y ejecuta.</li>
</ol>
<h4>Cómo funciona</h4>
<p>Se localiza el lindero común y sus segmentos se fusionan en tramos rectos con
la misma regla que los lados (flecha máxima). Solo se mueve el <b>tramo recto más
largo</b>. La parcela que tiene que encoger pierde una franja a lo largo de ese
tramo y la otra la gana. El ancho de la franja se busca por bisección. Los
extremos del tramo movido se deslizan por el borde que tocan (el contorno
exterior u otro tramo del lindero común), así que el contorno de las dos parcelas
juntas queda exactamente igual.</p>
<p>El área pedida tiene que estar entre 0 y el área de las dos parcelas juntas. Si
las parcelas no comparten lindero, se solapan o solo se tocan en un punto, no se
hace nada y se indica el motivo.</p>
<h4>Salida</h4>
<p>Una capa nueva con las dos parcelas, todos sus campos y además:</p>
<table border="1" cellspacing="0" cellpadding="3">
<tr><td><b>po_area</b></td><td>área nueva de la parcela</td></tr>
<tr><td><b>po_shift</b></td><td>distancia que se ha movido el tramo (positiva:
hacia la otra parcela)</td></tr>
<tr><td><b>po_seg_len</b></td><td>longitud del tramo movido</td></tr>
<tr><td><b>po_status</b></td><td>"ok" o avisos</td></tr>
</table>
<p>La capa de entrada nunca se modifica.</p>
"""


def help_pivot_html():
    return _page(HELP_PV_EN, HELP_PV_ES)


def help_boundary_html():
    return _page(HELP_BD_EN, HELP_BD_ES)


class ParcelORamaProvider(QgsProcessingProvider):

    def loadAlgorithms(self):
        self.addAlgorithm(CutByAreaAlgorithm())
        self.addAlgorithm(EqualPartsAlgorithm())
        self.addAlgorithm(PercentAlgorithm())
        self.addAlgorithm(StripAlgorithm())
        self.addAlgorithm(PerpendicularAlgorithm())
        self.addAlgorithm(PivotAlgorithm())
        self.addAlgorithm(BoundaryAlgorithm())

    def id(self):
        return "parcelorama"

    def name(self):
        return "Parcel-o-rama"

    def icon(self):
        return QIcon(ICON)

    def longName(self):
        return "Parcel-o-rama"


class CutByAreaAlgorithm(QgsProcessingAlgorithm):

    INPUT = "INPUT"
    SIDE_RANK = "SIDE_RANK"
    AREA = "AREA"
    AREA_FIELD = "AREA_FIELD"
    KEEP = "KEEP"
    AREA_MODE = "AREA_MODE"
    SAGITTA = "SAGITTA"
    TOLERANCE = "TOLERANCE"
    OUTPUT = "OUTPUT"

    def createInstance(self):
        return CutByAreaAlgorithm()

    def name(self):
        return "cutbyarea"

    def displayName(self):
        return "Split"

    def group(self):
        return ""

    def groupId(self):
        return ""

    def icon(self):
        return QIcon(ICON)

    def shortHelpString(self):
        return help_html()

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterFeatureSource(
            self.INPUT, tr("Parcel layer / Capa de parcelas"),
            [QgsProcessing.TypeVectorPolygon]))
        self.addParameter(QgsProcessingParameterNumber(
            self.SIDE_RANK, tr("Side (1 = longest) / Lado (1 = el más largo)"),
            QgsProcessingParameterNumber.Integer, 1, minValue=1))
        self.addParameter(QgsProcessingParameterNumber(
            self.AREA, tr("Requested area (m²) / Área pedida (m²)"),
            QgsProcessingParameterNumber.Double, 0.0, optional=True,
            minValue=0.0))
        self.addParameter(QgsProcessingParameterField(
            self.AREA_FIELD, tr("Requested area field / Campo con el área pedida"),
            parentLayerParameterName=self.INPUT,
            type=QgsProcessingParameterField.Numeric, optional=True))
        self.addParameter(QgsProcessingParameterEnum(
            self.KEEP, tr("Requested area goes / El área pedida queda"),
            [tr("Next to the chosen side / Pegada al lado elegido"),
             tr("On the opposite side / En el lado contrario")],
            defaultValue=0))
        self.addParameter(QgsProcessingParameterEnum(
            self.AREA_MODE, tr("Area type / Tipo de área"),
            [tr("Ellipsoidal / Elipsoidal"),
             tr("Planar, CRS units / Plana, unidades del SRC")],
            defaultValue=0))

        p = QgsProcessingParameterNumber(
            self.SAGITTA, tr("Maximum sagitta to merge segments into a side / "
               "Flecha máxima para fusionar segmentos en un lado"),
            QgsProcessingParameterNumber.Double, 0.10, minValue=0.0)
        p.setFlags(p.flags() | QgsProcessingParameterDefinition.FlagAdvanced)
        self.addParameter(p)
        p = QgsProcessingParameterNumber(
            self.TOLERANCE, tr("Area tolerance (m²) / Tolerancia de área (m²)"),
            QgsProcessingParameterNumber.Double, 0.001, minValue=1e-9)
        p.setFlags(p.flags() | QgsProcessingParameterDefinition.FlagAdvanced)
        self.addParameter(p)

        self.addParameter(QgsProcessingParameterFeatureSink(
            self.OUTPUT, tr("Split parcels / Parcelas cortadas"), QgsProcessing.TypeVectorPolygon))

    def processAlgorithm(self, parameters, context, feedback):
        source = self.parameterAsSource(parameters, self.INPUT, context)
        if source is None:
            raise QgsProcessingException(self.invalidSourceError(parameters, self.INPUT))

        rank = self.parameterAsInt(parameters, self.SIDE_RANK, context)
        fixed_area = self.parameterAsDouble(parameters, self.AREA, context)
        area_field = self.parameterAsString(parameters, self.AREA_FIELD, context)
        keep = self.parameterAsEnum(parameters, self.KEEP, context)
        mode = self.parameterAsEnum(parameters, self.AREA_MODE, context)
        sagitta = self.parameterAsDouble(parameters, self.SAGITTA, context)
        tol = self.parameterAsDouble(parameters, self.TOLERANCE, context)

        if not area_field and fixed_area <= 0:
            raise QgsProcessingException(tr("Give an area greater than 0 or an area field / Indica un área mayor que 0 o un campo de área"))

        ellipsoid = context.ellipsoid()
        if not ellipsoid or ellipsoid.upper() == "NONE":
            ellipsoid = None
        try:
            calc = core.AreaCalculator(mode, source.sourceCrs(),
                                       context.transformContext(), ellipsoid)
        except core.ParcelError as e:
            raise QgsProcessingException(str(e))

        fields = QgsFields(source.fields())
        for name, typ in (("po_part", QVariant.Int), ("po_area", QVariant.Double),
                          ("po_side_len", QVariant.Double),
                          ("po_offset", QVariant.Double),
                          ("po_status", QVariant.String)):
            if fields.indexFromName(name) >= 0:
                raise QgsProcessingException(
                    tr("The layer already has a field called %s / La capa ya tiene un campo llamado %s") % (name, name))
            fields.append(QgsField(name, typ))

        wkb = QgsWkbTypes.multiType(source.wkbType())
        sink, dest_id = self.parameterAsSink(parameters, self.OUTPUT, context,
                                             fields, wkb, source.sourceCrs())
        if sink is None:
            raise QgsProcessingException(self.invalidSinkError(parameters, self.OUTPUT))

        total = source.featureCount() or 1
        n_ok = n_fail = 0
        for i, feat in enumerate(source.getFeatures()):
            if feedback.isCanceled():
                break
            attrs = feat.attributes()
            geom = feat.geometry()
            target = fixed_area
            if area_field:
                val = feat[area_field]
                target = float(val) if val not in (None, "") else 0.0
            try:
                if target <= 0:
                    raise core.ParcelError(tr("No requested area for this parcel / Sin área pedida para esta parcela"))
                sides = core.merged_sides(geom, sagitta)
                if rank > len(sides):
                    raise core.ParcelError(
                        tr("The parcel has only %d sides / La parcela solo tiene %d lados") % (len(sides), len(sides)))
                side = sides[rank - 1]
                res = core.cut_by_area(geom, side, target, calc, keep, tol)
            except core.ParcelError as e:
                n_fail += 1
                feedback.reportError(tr("Feature / Entidad %s: %s") % (feat.id(), e))
                out = QgsFeature(fields)
                out.setGeometry(core.match_wkb(geom, wkb))
                out.setAttributes(attrs + [0, calc.area(geom) if not geom.isEmpty() else None,
                                           None, None, str(e)])
                sink.addFeature(out, QgsFeatureSink.FastInsert)
                continue

            status = "; ".join(res["warnings"]) or "ok"
            for w in res["warnings"]:
                feedback.pushWarning(tr("Feature / Entidad %s: %s") % (feat.id(), w))
            for part, g, a in ((1, res["target_geom"], res["target_area_result"]),
                               (2, res["rest_geom"], res["rest_area_result"])):
                out = QgsFeature(fields)
                out.setGeometry(core.match_wkb(g, wkb))
                out.setAttributes(attrs + [part, a, side.length, res["offset"], status])
                sink.addFeature(out, QgsFeatureSink.FastInsert)
            n_ok += 1
            feedback.setProgress(100.0 * (i + 1) / total)

        feedback.pushInfo(tr("Cut / Cortadas: %d. Not cut / Sin cortar: %d.") % (n_ok, n_fail))
        return {self.OUTPUT: dest_id}


class EqualPartsAlgorithm(QgsProcessingAlgorithm):

    INPUT = "INPUT"
    SIDE_RANK = "SIDE_RANK"
    PARTS = "PARTS"
    AREA_MODE = "AREA_MODE"
    SAGITTA = "SAGITTA"
    TOLERANCE = "TOLERANCE"
    OUTPUT = "OUTPUT"

    def createInstance(self):
        return EqualPartsAlgorithm()

    def name(self):
        return "equal"

    def displayName(self):
        return "Equal"

    def group(self):
        return ""

    def groupId(self):
        return ""

    def icon(self):
        return QIcon(ICON)

    def shortHelpString(self):
        return help_equal_html()

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterFeatureSource(
            self.INPUT, tr("Parcel layer / Capa de parcelas"),
            [QgsProcessing.TypeVectorPolygon]))
        self.addParameter(QgsProcessingParameterNumber(
            self.SIDE_RANK, tr("Side (1 = longest) / Lado (1 = el más largo)"),
            QgsProcessingParameterNumber.Integer, 1, minValue=1))
        self.addParameter(QgsProcessingParameterNumber(
            self.PARTS, tr("Number of parts (2 to 20) / Número de partes (de 2 a 20)"),
            QgsProcessingParameterNumber.Integer, 2, minValue=2, maxValue=20))
        self.addParameter(QgsProcessingParameterEnum(
            self.AREA_MODE, tr("Area type / Tipo de área"),
            [tr("Ellipsoidal / Elipsoidal"),
             tr("Planar, CRS units / Plana, unidades del SRC")],
            defaultValue=0))
        p = QgsProcessingParameterNumber(
            self.SAGITTA, tr("Maximum sagitta to merge segments into a side / "
                             "Flecha máxima para fusionar segmentos en un lado"),
            QgsProcessingParameterNumber.Double, 0.10, minValue=0.0)
        p.setFlags(p.flags() | QgsProcessingParameterDefinition.FlagAdvanced)
        self.addParameter(p)
        p = QgsProcessingParameterNumber(
            self.TOLERANCE, tr("Area tolerance (m²) / Tolerancia de área (m²)"),
            QgsProcessingParameterNumber.Double, 0.001, minValue=1e-9)
        p.setFlags(p.flags() | QgsProcessingParameterDefinition.FlagAdvanced)
        self.addParameter(p)
        self.addParameter(QgsProcessingParameterFeatureSink(
            self.OUTPUT, tr("Equal parts / Partes iguales"),
            QgsProcessing.TypeVectorPolygon))

    def processAlgorithm(self, parameters, context, feedback):
        source = self.parameterAsSource(parameters, self.INPUT, context)
        if source is None:
            raise QgsProcessingException(self.invalidSourceError(parameters, self.INPUT))
        rank = self.parameterAsInt(parameters, self.SIDE_RANK, context)
        n_parts = self.parameterAsInt(parameters, self.PARTS, context)
        mode = self.parameterAsEnum(parameters, self.AREA_MODE, context)
        sagitta = self.parameterAsDouble(parameters, self.SAGITTA, context)
        tol = self.parameterAsDouble(parameters, self.TOLERANCE, context)

        ellipsoid = context.ellipsoid()
        if not ellipsoid or ellipsoid.upper() == "NONE":
            ellipsoid = None
        try:
            calc = core.AreaCalculator(mode, source.sourceCrs(),
                                       context.transformContext(), ellipsoid)
        except core.ParcelError as e:
            raise QgsProcessingException(str(e))

        fields = QgsFields(source.fields())
        for name, typ in (("po_part", QVariant.Int), ("po_parts", QVariant.Int),
                          ("po_area", QVariant.Double),
                          ("po_side_len", QVariant.Double),
                          ("po_offset", QVariant.Double),
                          ("po_status", QVariant.String)):
            if fields.indexFromName(name) >= 0:
                raise QgsProcessingException(
                    tr("The layer already has a field called %s / La capa ya tiene un campo llamado %s") % (name, name))
            fields.append(QgsField(name, typ))

        wkb = QgsWkbTypes.multiType(source.wkbType())
        sink, dest_id = self.parameterAsSink(parameters, self.OUTPUT, context,
                                             fields, wkb, source.sourceCrs())
        if sink is None:
            raise QgsProcessingException(self.invalidSinkError(parameters, self.OUTPUT))

        total = source.featureCount() or 1
        n_ok = n_fail = 0
        for i, feat in enumerate(source.getFeatures()):
            if feedback.isCanceled():
                break
            attrs = feat.attributes()
            geom = feat.geometry()
            try:
                sides = core.merged_sides(geom, sagitta)
                if rank > len(sides):
                    raise core.ParcelError(
                        tr("The parcel has only %d sides / La parcela solo tiene %d lados") % (len(sides), len(sides)))
                side = sides[rank - 1]
                res = core.divide_equal(geom, side, n_parts, calc, tol)
            except core.ParcelError as e:
                n_fail += 1
                feedback.reportError(tr("Feature / Entidad %s: %s") % (feat.id(), e))
                out = QgsFeature(fields)
                out.setGeometry(core.match_wkb(geom, wkb))
                out.setAttributes(attrs + [0, n_parts,
                                           calc.area(geom) if not geom.isEmpty() else None,
                                           None, None, str(e)])
                sink.addFeature(out, QgsFeatureSink.FastInsert)
                continue

            for w in res["warnings"]:
                feedback.pushWarning(tr("Feature / Entidad %s: %s") % (feat.id(), w))
            for k, (g, a) in enumerate(zip(res["pieces"], res["areas"]), start=1):
                off = res["offsets"][k - 1] if k <= len(res["offsets"]) else None
                status = res["piece_warnings"].get(k, "ok")
                out = QgsFeature(fields)
                out.setGeometry(core.match_wkb(g, wkb))
                out.setAttributes(attrs + [k, n_parts, a, side.length, off, status])
                sink.addFeature(out, QgsFeatureSink.FastInsert)
            n_ok += 1
            feedback.setProgress(100.0 * (i + 1) / total)

        feedback.pushInfo(tr("Divided / Divididas: %d. Not divided / Sin dividir: %d.") % (n_ok, n_fail))
        return {self.OUTPUT: dest_id}


class PercentAlgorithm(QgsProcessingAlgorithm):

    INPUT = "INPUT"
    SIDE_RANK = "SIDE_RANK"
    PERCENTAGES = "PERCENTAGES"
    AREA_MODE = "AREA_MODE"
    SAGITTA = "SAGITTA"
    TOLERANCE = "TOLERANCE"
    OUTPUT = "OUTPUT"

    def createInstance(self):
        return PercentAlgorithm()

    def name(self):
        return "percent"

    def displayName(self):
        return "Percent"

    def group(self):
        return ""

    def groupId(self):
        return ""

    def icon(self):
        return QIcon(ICON)

    def shortHelpString(self):
        return help_percent_html()

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterFeatureSource(
            self.INPUT, tr("Parcel layer / Capa de parcelas"),
            [QgsProcessing.TypeVectorPolygon]))
        self.addParameter(QgsProcessingParameterNumber(
            self.SIDE_RANK, tr("Side (1 = longest) / Lado (1 = el más largo)"),
            QgsProcessingParameterNumber.Integer, 1, minValue=1))
        self.addParameter(QgsProcessingParameterString(
            self.PERCENTAGES,
            tr("Percentages, e.g. 43.2;20.5;2.3 (rest by default) / "
               "Porcentajes, p. ej. 43,2;20,5;2,3 (el resto por defecto)"),
            defaultValue="50;25"))
        self.addParameter(QgsProcessingParameterEnum(
            self.AREA_MODE, tr("Area type / Tipo de área"),
            [tr("Ellipsoidal / Elipsoidal"),
             tr("Planar, CRS units / Plana, unidades del SRC")],
            defaultValue=0))
        p = QgsProcessingParameterNumber(
            self.SAGITTA, tr("Maximum sagitta to merge segments into a side / "
                             "Flecha máxima para fusionar segmentos en un lado"),
            QgsProcessingParameterNumber.Double, 0.10, minValue=0.0)
        p.setFlags(p.flags() | QgsProcessingParameterDefinition.FlagAdvanced)
        self.addParameter(p)
        p = QgsProcessingParameterNumber(
            self.TOLERANCE, tr("Area tolerance (m²) / Tolerancia de área (m²)"),
            QgsProcessingParameterNumber.Double, 0.001, minValue=1e-9)
        p.setFlags(p.flags() | QgsProcessingParameterDefinition.FlagAdvanced)
        self.addParameter(p)
        self.addParameter(QgsProcessingParameterFeatureSink(
            self.OUTPUT, tr("Parts by percentage / Partes por porcentaje"),
            QgsProcessing.TypeVectorPolygon))

    def processAlgorithm(self, parameters, context, feedback):
        source = self.parameterAsSource(parameters, self.INPUT, context)
        if source is None:
            raise QgsProcessingException(self.invalidSourceError(parameters, self.INPUT))
        rank = self.parameterAsInt(parameters, self.SIDE_RANK, context)
        text = self.parameterAsString(parameters, self.PERCENTAGES, context)
        mode = self.parameterAsEnum(parameters, self.AREA_MODE, context)
        sagitta = self.parameterAsDouble(parameters, self.SAGITTA, context)
        tol = self.parameterAsDouble(parameters, self.TOLERANCE, context)

        try:
            values, rest = core.parse_percentages(text)
        except core.ParcelError as e:
            raise QgsProcessingException(str(e))
        pcts = values + ([rest] if rest > 0 else [])
        fractions = [v / 100.0 for v in pcts]
        # la suma exacta a 1 la garantiza el resto; si no hay resto, normalizar
        s = sum(fractions)
        fractions = [f / s for f in fractions]
        if rest > 0:
            feedback.pushInfo(tr("Remainder piece / Pieza de resto: %.4g %%") % rest)

        ellipsoid = context.ellipsoid()
        if not ellipsoid or ellipsoid.upper() == "NONE":
            ellipsoid = None
        try:
            calc = core.AreaCalculator(mode, source.sourceCrs(),
                                       context.transformContext(), ellipsoid)
        except core.ParcelError as e:
            raise QgsProcessingException(str(e))

        fields = QgsFields(source.fields())
        for name, typ in (("po_part", QVariant.Int), ("po_pct", QVariant.Double),
                          ("po_area", QVariant.Double),
                          ("po_side_len", QVariant.Double),
                          ("po_offset", QVariant.Double),
                          ("po_status", QVariant.String)):
            if fields.indexFromName(name) >= 0:
                raise QgsProcessingException(
                    tr("The layer already has a field called %s / La capa ya tiene un campo llamado %s") % (name, name))
            fields.append(QgsField(name, typ))

        wkb = QgsWkbTypes.multiType(source.wkbType())
        sink, dest_id = self.parameterAsSink(parameters, self.OUTPUT, context,
                                             fields, wkb, source.sourceCrs())
        if sink is None:
            raise QgsProcessingException(self.invalidSinkError(parameters, self.OUTPUT))

        total = source.featureCount() or 1
        n_ok = n_fail = 0
        for i, feat in enumerate(source.getFeatures()):
            if feedback.isCanceled():
                break
            attrs = feat.attributes()
            geom = feat.geometry()
            try:
                sides = core.merged_sides(geom, sagitta)
                if rank > len(sides):
                    raise core.ParcelError(
                        tr("The parcel has only %d sides / La parcela solo tiene %d lados") % (len(sides), len(sides)))
                side = sides[rank - 1]
                res = core.divide_fractions(geom, side, fractions, calc, tol)
            except core.ParcelError as e:
                n_fail += 1
                feedback.reportError(tr("Feature / Entidad %s: %s") % (feat.id(), e))
                out = QgsFeature(fields)
                out.setGeometry(core.match_wkb(geom, wkb))
                out.setAttributes(attrs + [0, None,
                                           calc.area(geom) if not geom.isEmpty() else None,
                                           None, None, str(e)])
                sink.addFeature(out, QgsFeatureSink.FastInsert)
                continue

            for w in res["warnings"]:
                feedback.pushWarning(tr("Feature / Entidad %s: %s") % (feat.id(), w))
            n_pieces = len(res["pieces"])
            for k, (g, a) in enumerate(zip(res["pieces"], res["areas"]), start=1):
                off = res["offsets"][k - 1] if k <= len(res["offsets"]) else None
                is_rest = rest > 0 and k == n_pieces
                pw = res["piece_warnings"].get(k)
                if is_rest:
                    status = "resto / remainder" + ("; " + pw if pw else "")
                else:
                    status = pw or "ok"
                out = QgsFeature(fields)
                out.setGeometry(core.match_wkb(g, wkb))
                out.setAttributes(attrs + [k, pcts[k - 1], a, side.length, off, status])
                sink.addFeature(out, QgsFeatureSink.FastInsert)
            n_ok += 1
            feedback.setProgress(100.0 * (i + 1) / total)

        feedback.pushInfo(tr("Divided / Divididas: %d. Not divided / Sin dividir: %d.") % (n_ok, n_fail))
        return {self.OUTPUT: dest_id}


def _common_params(alg):
    """Capa y lado, iguales en todas las herramientas."""
    alg.addParameter(QgsProcessingParameterFeatureSource(
        "INPUT", tr("Parcel layer / Capa de parcelas"),
        [QgsProcessing.TypeVectorPolygon]))
    alg.addParameter(QgsProcessingParameterNumber(
        "SIDE_RANK", tr("Side (1 = longest) / Lado (1 = el más largo)"),
        QgsProcessingParameterNumber.Integer, 1, minValue=1))


def _area_param(alg):
    alg.addParameter(QgsProcessingParameterEnum(
        "AREA_MODE", tr("Area type / Tipo de área"),
        [tr("Ellipsoidal / Elipsoidal"),
         tr("Planar, CRS units / Plana, unidades del SRC")],
        defaultValue=0))


def _advanced_params(alg, tolerance=True):
    p = QgsProcessingParameterNumber(
        "SAGITTA", tr("Maximum sagitta to merge segments into a side / "
                      "Flecha máxima para fusionar segmentos en un lado"),
        QgsProcessingParameterNumber.Double, 0.10, minValue=0.0)
    p.setFlags(p.flags() | QgsProcessingParameterDefinition.FlagAdvanced)
    alg.addParameter(p)
    if tolerance:
        p = QgsProcessingParameterNumber(
            "TOLERANCE", tr("Area tolerance (m²) / Tolerancia de área (m²)"),
            QgsProcessingParameterNumber.Double, 0.001, minValue=1e-9)
        p.setFlags(p.flags() | QgsProcessingParameterDefinition.FlagAdvanced)
        alg.addParameter(p)


def _calculator(alg, parameters, context, source):
    mode = alg.parameterAsEnum(parameters, "AREA_MODE", context)
    ellipsoid = context.ellipsoid()
    if not ellipsoid or ellipsoid.upper() == "NONE":
        ellipsoid = None
    try:
        return core.AreaCalculator(mode, source.sourceCrs(),
                                   context.transformContext(), ellipsoid)
    except core.ParcelError as e:
        raise QgsProcessingException(str(e))


def _out_fields(source, extra):
    fields = QgsFields(source.fields())
    for name, typ in extra:
        if fields.indexFromName(name) >= 0:
            raise QgsProcessingException(tr("The layer already has a field called %s / La capa ya tiene un campo llamado %s") % (name, name))
        fields.append(QgsField(name, typ))
    return fields


def _pick_side(geom, sagitta, rank):
    sides = core.merged_sides(geom, sagitta)
    if rank > len(sides):
        raise core.ParcelError("The parcel has only %d sides / La parcela solo tiene %d lados"
                               % (len(sides), len(sides)))
    return sides[rank - 1]


class StripAlgorithm(QgsProcessingAlgorithm):

    def createInstance(self):
        return StripAlgorithm()

    def name(self):
        return "strip"

    def displayName(self):
        return "Strip"

    def group(self):
        return ""

    def groupId(self):
        return ""

    def icon(self):
        return QIcon(ICON)

    def shortHelpString(self):
        return help_strip_html()

    def initAlgorithm(self, config=None):
        _common_params(self)
        self.addParameter(QgsProcessingParameterNumber(
            "WIDTH", tr("Width (CRS units) / Ancho (unidades del SRC)"),
            QgsProcessingParameterNumber.Double, 5.0, optional=True, minValue=0.0))
        self.addParameter(QgsProcessingParameterField(
            "WIDTH_FIELD", tr("Width field / Campo con el ancho"),
            parentLayerParameterName="INPUT",
            type=QgsProcessingParameterField.Numeric, optional=True))
        _area_param(self)
        _advanced_params(self, tolerance=False)
        self.addParameter(QgsProcessingParameterFeatureSink(
            "OUTPUT", tr("Strips / Franjas"), QgsProcessing.TypeVectorPolygon))

    def processAlgorithm(self, parameters, context, feedback):
        source = self.parameterAsSource(parameters, "INPUT", context)
        if source is None:
            raise QgsProcessingException(self.invalidSourceError(parameters, "INPUT"))
        if source.sourceCrs().isGeographic():
            raise QgsProcessingException(
                "Widths need a projected CRS, not degrees / "
                "Los anchos necesitan un SRC proyectado, no en grados")
        rank = self.parameterAsInt(parameters, "SIDE_RANK", context)
        fixed = self.parameterAsDouble(parameters, "WIDTH", context)
        wfield = self.parameterAsString(parameters, "WIDTH_FIELD", context)
        sagitta = self.parameterAsDouble(parameters, "SAGITTA", context)
        if not wfield and fixed <= 0:
            raise QgsProcessingException("Give a width greater than 0 or a width field / "
                                         "Indica un ancho mayor que 0 o un campo de ancho")
        calc = _calculator(self, parameters, context, source)
        fields = _out_fields(source, (("po_part", QVariant.Int), ("po_width", QVariant.Double),
                                      ("po_area", QVariant.Double),
                                      ("po_side_len", QVariant.Double),
                                      ("po_status", QVariant.String)))
        wkb = QgsWkbTypes.multiType(source.wkbType())
        sink, dest_id = self.parameterAsSink(parameters, "OUTPUT", context,
                                             fields, wkb, source.sourceCrs())
        if sink is None:
            raise QgsProcessingException(self.invalidSinkError(parameters, "OUTPUT"))

        total = source.featureCount() or 1
        n_ok = n_fail = 0
        for i, feat in enumerate(source.getFeatures()):
            if feedback.isCanceled():
                break
            attrs = feat.attributes()
            geom = feat.geometry()
            width = fixed
            if wfield:
                val = feat[wfield]
                width = float(val) if val not in (None, "") else 0.0
            try:
                side = _pick_side(geom, sagitta, rank)
                res = core.cut_strip(geom, side, width, calc)
            except core.ParcelError as e:
                n_fail += 1
                feedback.reportError(tr("Feature / Entidad %s: %s") % (feat.id(), e))
                out = QgsFeature(fields)
                out.setGeometry(core.match_wkb(geom, wkb))
                out.setAttributes(attrs + [0, width, calc.area(geom) if not geom.isEmpty()
                                           else None, None, str(e)])
                sink.addFeature(out, QgsFeatureSink.FastInsert)
                continue
            status = "; ".join(res["warnings"]) or "ok"
            for w in res["warnings"]:
                feedback.pushWarning(tr("Feature / Entidad %s: %s") % (feat.id(), w))
            for part, g, a in ((1, res["strip_geom"], res["strip_area"]),
                               (2, res["rest_geom"], res["rest_area"])):
                out = QgsFeature(fields)
                out.setGeometry(core.match_wkb(g, wkb))
                out.setAttributes(attrs + [part, width, a, side.length, status])
                sink.addFeature(out, QgsFeatureSink.FastInsert)
            n_ok += 1
            feedback.setProgress(100.0 * (i + 1) / total)
        feedback.pushInfo(tr("Cut / Cortadas: %d. Not cut / Sin cortar: %d.") % (n_ok, n_fail))
        return {"OUTPUT": dest_id}


class PerpendicularAlgorithm(QgsProcessingAlgorithm):

    def createInstance(self):
        return PerpendicularAlgorithm()

    def name(self):
        return "perpendicular"

    def displayName(self):
        return "Perpendicular"

    def group(self):
        return ""

    def groupId(self):
        return ""

    def icon(self):
        return QIcon(ICON)

    def shortHelpString(self):
        return help_perp_html()

    def initAlgorithm(self, config=None):
        _common_params(self)
        self.addParameter(QgsProcessingParameterNumber(
            "AREA", tr("Requested area (m²) / Área pedida (m²)"),
            QgsProcessingParameterNumber.Double, 0.0, optional=True, minValue=0.0))
        self.addParameter(QgsProcessingParameterField(
            "AREA_FIELD", tr("Requested area field / Campo con el área pedida"),
            parentLayerParameterName="INPUT",
            type=QgsProcessingParameterField.Numeric, optional=True))
        self.addParameter(QgsProcessingParameterEnum(
            "WHERE", tr("Requested area goes (standing on the side, looking in) / "
                        "El área pedida queda (de pie en el lado, mirando hacia dentro)"),
            [tr("Left / Izquierda"), tr("Right / Derecha")], defaultValue=0))
        _area_param(self)
        _advanced_params(self)
        self.addParameter(QgsProcessingParameterFeatureSink(
            "OUTPUT", tr("Perpendicular cut / Corte perpendicular"),
            QgsProcessing.TypeVectorPolygon))

    def processAlgorithm(self, parameters, context, feedback):
        source = self.parameterAsSource(parameters, "INPUT", context)
        if source is None:
            raise QgsProcessingException(self.invalidSourceError(parameters, "INPUT"))
        rank = self.parameterAsInt(parameters, "SIDE_RANK", context)
        fixed = self.parameterAsDouble(parameters, "AREA", context)
        afield = self.parameterAsString(parameters, "AREA_FIELD", context)
        where = self.parameterAsEnum(parameters, "WHERE", context)
        sagitta = self.parameterAsDouble(parameters, "SAGITTA", context)
        tol = self.parameterAsDouble(parameters, "TOLERANCE", context)
        if not afield and fixed <= 0:
            raise QgsProcessingException("Give an area greater than 0 or an area field / "
                                         "Indica un área mayor que 0 o un campo de área")
        calc = _calculator(self, parameters, context, source)
        fields = _out_fields(source, (("po_part", QVariant.Int), ("po_area", QVariant.Double),
                                      ("po_side_len", QVariant.Double),
                                      ("po_status", QVariant.String)))
        wkb = QgsWkbTypes.multiType(source.wkbType())
        sink, dest_id = self.parameterAsSink(parameters, "OUTPUT", context,
                                             fields, wkb, source.sourceCrs())
        if sink is None:
            raise QgsProcessingException(self.invalidSinkError(parameters, "OUTPUT"))

        total = source.featureCount() or 1
        n_ok = n_fail = 0
        for i, feat in enumerate(source.getFeatures()):
            if feedback.isCanceled():
                break
            attrs = feat.attributes()
            geom = feat.geometry()
            target = fixed
            if afield:
                val = feat[afield]
                target = float(val) if val not in (None, "") else 0.0
            try:
                side = _pick_side(geom, sagitta, rank)
                res = core.cut_perpendicular(geom, side, target, calc, where, tol)
            except core.ParcelError as e:
                n_fail += 1
                feedback.reportError(tr("Feature / Entidad %s: %s") % (feat.id(), e))
                out = QgsFeature(fields)
                out.setGeometry(core.match_wkb(geom, wkb))
                out.setAttributes(attrs + [0, calc.area(geom) if not geom.isEmpty() else None,
                                           None, str(e)])
                sink.addFeature(out, QgsFeatureSink.FastInsert)
                continue
            status = "; ".join(res["warnings"]) or "ok"
            for w in res["warnings"]:
                feedback.pushWarning(tr("Feature / Entidad %s: %s") % (feat.id(), w))
            for part, g, a in ((1, res["target_geom"], res["target_area_result"]),
                               (2, res["rest_geom"], res["rest_area_result"])):
                out = QgsFeature(fields)
                out.setGeometry(core.match_wkb(g, wkb))
                out.setAttributes(attrs + [part, a, side.length, status])
                sink.addFeature(out, QgsFeatureSink.FastInsert)
            n_ok += 1
            feedback.setProgress(100.0 * (i + 1) / total)
        feedback.pushInfo(tr("Cut / Cortadas: %d. Not cut / Sin cortar: %d.") % (n_ok, n_fail))
        return {"OUTPUT": dest_id}


class PivotAlgorithm(QgsProcessingAlgorithm):

    def createInstance(self):
        return PivotAlgorithm()

    def name(self):
        return "pivot"

    def displayName(self):
        return "Pivot"

    def group(self):
        return ""

    def groupId(self):
        return ""

    def icon(self):
        return QIcon(ICON)

    def shortHelpString(self):
        return help_pivot_html()

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterFeatureSource(
            "INPUT", tr("Parcel layer / Capa de parcelas"),
            [QgsProcessing.TypeVectorPolygon]))
        self.addParameter(QgsProcessingParameterNumber(
            "CORNER", tr("Corner (1 = northernmost, then clockwise) / "
                         "Esquina (1 = la más al norte, luego en sentido horario)"),
            QgsProcessingParameterNumber.Integer, 1, minValue=1))
        self.addParameter(QgsProcessingParameterPoint(
            "PIVOT_POINT", tr("Pivot point (optional, overrides the corner) / "
                              "Punto de giro (opcional, manda sobre la esquina)"),
            optional=True))
        self.addParameter(QgsProcessingParameterNumber(
            "AREA", tr("Requested area (m²) / Área pedida (m²)"),
            QgsProcessingParameterNumber.Double, 0.0, optional=True, minValue=0.0))
        self.addParameter(QgsProcessingParameterField(
            "AREA_FIELD", tr("Requested area field / Campo con el área pedida"),
            parentLayerParameterName="INPUT",
            type=QgsProcessingParameterField.Numeric, optional=True))
        self.addParameter(QgsProcessingParameterEnum(
            "DIRECTION", tr("Requested piece runs from the pivot / "
                            "La pieza pedida sigue desde el punto de giro"),
            [tr("Clockwise / Sentido horario"),
             tr("Counterclockwise / Sentido antihorario")], defaultValue=0))
        _area_param(self)
        p = QgsProcessingParameterNumber(
            "SNAP", tr("Snapping distance for the pivot point (CRS units) / "
                       "Distancia de ajuste del punto de giro (unidades del SRC)"),
            QgsProcessingParameterNumber.Double, 1.0, minValue=0.0)
        p.setFlags(p.flags() | QgsProcessingParameterDefinition.FlagAdvanced)
        self.addParameter(p)
        _advanced_params(self)
        self.addParameter(QgsProcessingParameterFeatureSink(
            "OUTPUT", tr("Pivot cut / Corte desde un punto"),
            QgsProcessing.TypeVectorPolygon))

    def processAlgorithm(self, parameters, context, feedback):
        source = self.parameterAsSource(parameters, "INPUT", context)
        if source is None:
            raise QgsProcessingException(self.invalidSourceError(parameters, "INPUT"))
        corner = self.parameterAsInt(parameters, "CORNER", context)
        use_point = parameters.get("PIVOT_POINT") not in (None, "")
        point = (self.parameterAsPoint(parameters, "PIVOT_POINT", context, source.sourceCrs())
                 if use_point else None)
        fixed = self.parameterAsDouble(parameters, "AREA", context)
        afield = self.parameterAsString(parameters, "AREA_FIELD", context)
        direction = self.parameterAsEnum(parameters, "DIRECTION", context)
        snap = self.parameterAsDouble(parameters, "SNAP", context)
        sagitta = self.parameterAsDouble(parameters, "SAGITTA", context)
        tol = self.parameterAsDouble(parameters, "TOLERANCE", context)
        if not afield and fixed <= 0:
            raise QgsProcessingException("Give an area greater than 0 or an area field / "
                                         "Indica un área mayor que 0 o un campo de área")
        calc = _calculator(self, parameters, context, source)
        fields = _out_fields(source, (("po_part", QVariant.Int), ("po_area", QVariant.Double),
                                      ("po_pivot_x", QVariant.Double),
                                      ("po_pivot_y", QVariant.Double),
                                      ("po_status", QVariant.String)))
        wkb = QgsWkbTypes.multiType(source.wkbType())
        sink, dest_id = self.parameterAsSink(parameters, "OUTPUT", context,
                                             fields, wkb, source.sourceCrs())
        if sink is None:
            raise QgsProcessingException(self.invalidSinkError(parameters, "OUTPUT"))

        total = source.featureCount() or 1
        n_ok = n_fail = 0
        for i, feat in enumerate(source.getFeatures()):
            if feedback.isCanceled():
                break
            attrs = feat.attributes()
            geom = feat.geometry()
            target = fixed
            if afield:
                val = feat[afield]
                target = float(val) if val not in (None, "") else 0.0
            try:
                if use_point:
                    pv = QgsPointXY(point)
                    s = snap
                else:
                    cs = core.corners(geom, sagitta)
                    if corner > len(cs):
                        raise core.ParcelError(
                            "The parcel has only %d corners / La parcela solo tiene %d esquinas"
                            % (len(cs), len(cs)))
                    pv = cs[corner - 1]
                    s = 1e-6
                res = core.cut_pivot(geom, pv, target, calc, direction, s, tol)
            except core.ParcelError as e:
                n_fail += 1
                feedback.reportError(tr("Feature / Entidad %s: %s") % (feat.id(), e))
                out = QgsFeature(fields)
                out.setGeometry(core.match_wkb(geom, wkb))
                out.setAttributes(attrs + [0, calc.area(geom) if not geom.isEmpty() else None,
                                           None, None, str(e)])
                sink.addFeature(out, QgsFeatureSink.FastInsert)
                continue
            status = "; ".join(res["warnings"]) or "ok"
            P = res["pivot"]
            for part, g, a in ((1, res["target_geom"], res["target_area_result"]),
                               (2, res["rest_geom"], res["rest_area_result"])):
                out = QgsFeature(fields)
                out.setGeometry(core.match_wkb(g, wkb))
                out.setAttributes(attrs + [part, a, P.x(), P.y(), status])
                sink.addFeature(out, QgsFeatureSink.FastInsert)
            n_ok += 1
            feedback.setProgress(100.0 * (i + 1) / total)
        feedback.pushInfo(tr("Cut / Cortadas: %d. Not cut / Sin cortar: %d.") % (n_ok, n_fail))
        return {"OUTPUT": dest_id}


class BoundaryAlgorithm(QgsProcessingAlgorithm):

    def createInstance(self):
        return BoundaryAlgorithm()

    def name(self):
        return "boundary"

    def displayName(self):
        return "Boundary"

    def group(self):
        return ""

    def groupId(self):
        return ""

    def icon(self):
        return QIcon(ICON)

    def shortHelpString(self):
        return help_boundary_html()

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterFeatureSource(
            "INPUT", tr("Two neighbouring parcels (select them) / "
                        "Dos parcelas vecinas (selecciónalas)"),
            [QgsProcessing.TypeVectorPolygon]))
        self.addParameter(QgsProcessingParameterField(
            "ID_FIELD", tr("Identifier field / Campo identificador"),
            parentLayerParameterName="INPUT"))
        self.addParameter(QgsProcessingParameterString(
            "ID_VALUE", tr("Value of the parcel that gets the requested area / "
                           "Valor de la parcela que recibe el área pedida")))
        self.addParameter(QgsProcessingParameterNumber(
            "AREA", tr("Requested area (m²) / Área pedida (m²)"),
            QgsProcessingParameterNumber.Double, 0.0, minValue=0.0))
        _area_param(self)
        _advanced_params(self)
        self.addParameter(QgsProcessingParameterFeatureSink(
            "OUTPUT", tr("Adjusted parcels / Parcelas ajustadas"),
            QgsProcessing.TypeVectorPolygon))

    def processAlgorithm(self, parameters, context, feedback):
        source = self.parameterAsSource(parameters, "INPUT", context)
        if source is None:
            raise QgsProcessingException(self.invalidSourceError(parameters, "INPUT"))
        id_field = self.parameterAsString(parameters, "ID_FIELD", context)
        id_value = self.parameterAsString(parameters, "ID_VALUE", context).strip()
        target = self.parameterAsDouble(parameters, "AREA", context)
        sagitta = self.parameterAsDouble(parameters, "SAGITTA", context)
        tol = self.parameterAsDouble(parameters, "TOLERANCE", context)
        feats = list(source.getFeatures())
        if len(feats) != 2:
            raise QgsProcessingException(
                "Boundary needs exactly 2 parcels and got %d: select two and tick "
                "'Selected features only' / Boundary necesita exactamente 2 parcelas y "
                "tiene %d: selecciona dos y marca 'Solo entidades seleccionadas'"
                % (len(feats), len(feats)))
        match = [f for f in feats if str(f[id_field]).strip() == id_value]
        if len(match) != 1:
            raise QgsProcessingException(
                "Exactly one of the two parcels must have %s = '%s' (found %d) / "
                "Exactamente una de las dos parcelas debe tener %s = '%s' (hay %d)"
                % (id_field, id_value, len(match), id_field, id_value, len(match)))
        fa = match[0]
        fb = feats[0] if feats[1] is fa else feats[1]
        calc = _calculator(self, parameters, context, source)
        try:
            res = core.move_boundary(fa.geometry(), fb.geometry(), target, calc, sagitta, tol)
        except core.ParcelError as e:
            raise QgsProcessingException(str(e))
        fields = _out_fields(source, (("po_area", QVariant.Double),
                                      ("po_shift", QVariant.Double),
                                      ("po_seg_len", QVariant.Double),
                                      ("po_status", QVariant.String)))
        wkb = QgsWkbTypes.multiType(source.wkbType())
        sink, dest_id = self.parameterAsSink(parameters, "OUTPUT", context,
                                             fields, wkb, source.sourceCrs())
        if sink is None:
            raise QgsProcessingException(self.invalidSinkError(parameters, "OUTPUT"))
        status = "; ".join(res["warnings"]) or "ok"
        for w in res["warnings"]:
            feedback.pushWarning(w)
        for f, g, a, sh in ((fa, res["geom_a"], res["area_a"], res["shift"]),
                            (fb, res["geom_b"], res["area_b"], -res["shift"])):
            out = QgsFeature(fields)
            out.setGeometry(core.match_wkb(g, wkb))
            out.setAttributes(f.attributes() + [a, sh, res["segment_len"], status])
            sink.addFeature(out, QgsFeatureSink.FastInsert)
        feedback.pushInfo("Moved / Movido: %.3f (stretch / tramo %.2f)"
                          % (res["shift"], res["segment_len"]))
        return {"OUTPUT": dest_id}


# Botón "Ayuda" de cada herramienta: abre el manual en PDF.
for _cls in (CutByAreaAlgorithm, EqualPartsAlgorithm, PercentAlgorithm, StripAlgorithm,
             PerpendicularAlgorithm, PivotAlgorithm, BoundaryAlgorithm):
    _cls.helpUrl = lambda self: _manual_url()
