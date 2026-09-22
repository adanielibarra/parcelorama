# -*- coding: utf-8 -*-
"""
Parcel-o-rama: núcleo geométrico común.

Sin dependencias de interfaz: lo usan tanto el algoritmo de Processing
como la herramienta de mapa.

Idea general
------------
1. Se simplifica el anillo exterior en "lados": tramos consecutivos cuyos
   vértices intermedios no se separan de la cuerda más de una tolerancia
   (flecha). Así un lado recto partido en varios segmentos, o un arco
   muy troceado, cuentan como un solo lado.
2. Se elige un lado (por rango de longitud o por proximidad a un clic).
3. Se desplaza una paralela a la cuerda de ese lado una distancia d y se
   interseca la parcela con el semiplano correspondiente. De los trozos
   que salgan se toma el que toca el lado elegido.
4. El área de ese trozo crece con d, así que d se resuelve por bisección.
"""

import math

from qgis.core import (
    QgsDistanceArea,
    QgsGeometry,
    QgsPointXY,
    QgsUnitTypes,
    QgsWkbTypes,
)

KEEP_SIDE = 0       # el área pedida queda pegada al lado elegido
KEEP_OPPOSITE = 1   # el área pedida queda en el lado contrario

AREA_ELLIPSOIDAL = 0
AREA_PLANAR = 1


class ParcelError(Exception):
    """Error esperable (datos que no permiten el corte)."""


class Side:
    """Un lado fusionado del anillo exterior."""

    def __init__(self, points):
        self.points = points  # lista de QgsPointXY, en orden del anillo
        self.start = points[0]
        self.end = points[-1]
        self.length = sum(
            points[i].distance(points[i + 1]) for i in range(len(points) - 1)
        )
        self.chord = self.start.distance(self.end)
        self.rank = None  # 1 = el más largo

    def geometry(self):
        return QgsGeometry.fromPolylineXY(self.points)

    def __repr__(self):
        return "Side(rank=%s, len=%.2f, nverts=%d)" % (
            self.rank, self.length, len(self.points))


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------

def single_polygon(geom):
    """Devuelve el polígono (lista de anillos) de una geometría de una sola parte."""
    if geom is None or geom.isEmpty():
        raise ParcelError("Empty geometry / La geometría está vacía")
    if QgsWkbTypes.geometryType(geom.wkbType()) != QgsWkbTypes.PolygonGeometry:
        raise ParcelError("The geometry is not a polygon / La geometría no es un polígono")
    if geom.isMultipart():
        parts = geom.asMultiPolygon()
        if len(parts) != 1:
            raise ParcelError(
                "The parcel has %d parts; Parcel-o-rama only works with single-part "
                "parcels / La parcela tiene %d partes; Parcel-o-rama solo trabaja con "
                "parcelas de una parte" % (len(parts), len(parts)))
        return parts[0]
    return geom.asPolygon()


def _dist_point_to_line(p, a, b):
    """Distancia de p a la recta (infinita) que pasa por a y b."""
    dx, dy = b.x() - a.x(), b.y() - a.y()
    n = math.hypot(dx, dy)
    if n == 0:
        return p.distance(a)
    return abs(dx * (a.y() - p.y()) - dy * (a.x() - p.x())) / n


def _turn_angle(a, b, c):
    """Cambio de dirección en b (grados, 0 = recto)."""
    a1 = math.atan2(b.y() - a.y(), b.x() - a.x())
    a2 = math.atan2(c.y() - b.y(), c.x() - b.x())
    d = abs(math.degrees(a2 - a1)) % 360
    return min(d, 360 - d)


# ---------------------------------------------------------------------------
# 1. Lados fusionados
# ---------------------------------------------------------------------------

def merged_sides(geom, sagitta_tol=0.10):
    """
    Divide el anillo exterior en lados fusionados, ordenados de mayor a menor.

    sagitta_tol: separación máxima (unidades del SRC) de los vértices
    intermedios respecto a la cuerda del lado para seguir considerándolo
    un único lado.
    """
    ring = single_polygon(geom)[0]
    pts = [QgsPointXY(p) for p in ring[:-1]]  # sin el vértice de cierre
    # quitar vértices duplicados consecutivos
    clean = []
    for p in pts:
        if not clean or p.distance(clean[-1]) > 1e-9:
            clean.append(p)
    if len(clean) > 1 and clean[0].distance(clean[-1]) < 1e-9:
        clean.pop()
    pts = clean
    n = len(pts)
    if n < 3:
        raise ParcelError("The polygon has fewer than 3 vertices / El polígono tiene menos de 3 vértices")

    # Empezar en el vértice con el giro más fuerte, que seguro es una esquina
    turns = [_turn_angle(pts[i - 1], pts[i], pts[(i + 1) % n]) for i in range(n)]
    s = max(range(n), key=lambda i: turns[i])
    pts = pts[s:] + pts[:s]
    pts.append(pts[0])  # cerrar para recorrer

    sides = []
    i = 0
    while i < n:
        j = i + 1
        # extender mientras todos los intermedios queden cerca de la cuerda
        while j + 1 <= n:
            a, b = pts[i], pts[j + 1]
            if all(_dist_point_to_line(pts[k], a, b) <= sagitta_tol
                   and _projection_inside(pts[k], a, b)
                   for k in range(i + 1, j + 1)):
                j += 1
            else:
                break
        sides.append(Side(pts[i:j + 1]))
        i = j

    sides.sort(key=lambda sd: sd.length, reverse=True)
    for r, sd in enumerate(sides, start=1):
        sd.rank = r
    return sides


def _projection_inside(p, a, b):
    """True si la proyección de p cae dentro del segmento ab (evita 'ida y vuelta')."""
    dx, dy = b.x() - a.x(), b.y() - a.y()
    L2 = dx * dx + dy * dy
    if L2 == 0:
        return False
    t = ((p.x() - a.x()) * dx + (p.y() - a.y()) * dy) / L2
    return -1e-9 <= t <= 1 + 1e-9


def side_near_point(sides, point):
    """Lado más cercano a un punto (para elegir con un clic)."""
    pg = QgsGeometry.fromPointXY(point)
    return min(sides, key=lambda sd: sd.geometry().distance(pg))


# ---------------------------------------------------------------------------
# 2. Área
# ---------------------------------------------------------------------------

def _is_mercator(crs):
    """
    True para proyecciones Mercator sin latitud de escala verdadera propia
    (Web Mercator EPSG:3857, World Mercator EPSG:3395...). En ellas la escala
    crece con 1/cos(latitud): a 24° de latitud, un 9 % en distancias.
    """
    proj = crs.toProj().replace("  ", " ")
    if "+proj=merc" not in proj:
        return False
    for tok in proj.split():
        if tok.startswith("+lat_ts="):
            try:
                return abs(float(tok.split("=", 1)[1])) < 1e-9
            except ValueError:
                return True
    return True


class AreaCalculator:
    """Envuelve el cálculo de área elipsoidal o plana."""

    def __init__(self, mode, crs=None, transform_context=None, ellipsoid=None):
        self.mode = mode
        self.da = None
        # Lados, flecha, anchos, ajuste y ángulos van en unidades del SRC: en
        # grados no tienen sentido (0,10 de flecha son unos 11 km y una
        # perpendicular en grados no es perpendicular sobre el terreno).
        if crs is not None and crs.isValid() and _is_mercator(crs):
            raise ParcelError(
                "Parcel-o-rama does not work in Mercator (e.g. EPSG:3857, Web Mercator): "
                "its metres are not metres on the ground, they grow with latitude. "
                "Reproject the layer to UTM / Parcel-o-rama no trabaja en Mercator "
                "(p. ej. EPSG:3857, Web Mercator): sus metros no son metros sobre el "
                "terreno, crecen con la latitud. Reproyecta la capa a UTM")
        if crs is not None and crs.isValid() and (
                crs.isGeographic() or crs.mapUnits() != QgsUnitTypes.DistanceMeters):
            units = QgsUnitTypes.toString(crs.mapUnits())
            raise ParcelError(
                "Parcel-o-rama needs a projected CRS in metres (e.g. UTM); this layer is "
                "in %s. Reproject the layer / Parcel-o-rama necesita un SRC proyectado "
                "en metros (p. ej. UTM); esta capa está en %s. Reproyecta la capa"
                % (units, units))
        if mode == AREA_ELLIPSOIDAL:
            if crs is None or not crs.isValid():
                raise ParcelError("Ellipsoidal area needs a valid CRS / Para área elipsoidal hace falta un SRC válido")
            self.da = QgsDistanceArea()
            if transform_context is not None:
                self.da.setSourceCrs(crs, transform_context)
            else:
                from qgis.core import QgsProject
                self.da.setSourceCrs(crs, QgsProject.instance().transformContext())
            ell = ellipsoid or crs.ellipsoidAcronym() or "GRS80"
            if not self.da.setEllipsoid(ell):
                raise ParcelError("Unknown ellipsoid / Elipsoide desconocido: '%s'" % ell)

    def area(self, geom):
        if self.mode == AREA_ELLIPSOIDAL:
            a = self.da.measureArea(geom)
            return self.da.convertAreaMeasurement(a, QgsUnitTypes.AreaSquareMeters)
        return geom.area()


# ---------------------------------------------------------------------------
# 3. Corte
# ---------------------------------------------------------------------------

def _frame(side, geom):
    """Vector unitario u a lo largo de la cuerda y normal n hacia el interior."""
    a, b = side.start, side.end
    L = a.distance(b)
    if L == 0:
        raise ParcelError("The chosen side has a zero-length chord / El lado elegido tiene cuerda nula")
    u = ((b.x() - a.x()) / L, (b.y() - a.y()) / L)
    n = (-u[1], u[0])
    # probar hacia qué lado queda el interior
    mid = QgsPointXY((a.x() + b.x()) / 2, (a.y() + b.y()) / 2)
    eps = max(0.01, 1e-3 * L)
    for sign in (1, -1):
        test = QgsPointXY(mid.x() + sign * n[0] * eps, mid.y() + sign * n[1] * eps)
        if geom.contains(QgsGeometry.fromPointXY(test)):
            return u, (sign * n[0], sign * n[1])
    # lado muy curvo o cuerda por fuera: decidir por área
    big = _span(geom) * 4
    hp = _halfplane(a, u, n, 0, big, big)
    inter = geom.intersection(hp)  # parte de la parcela en el lado -n
    if inter.area() >= geom.area() / 2:
        return u, (-n[0], -n[1])
    return u, n


def _span(geom):
    bb = geom.boundingBox()
    return math.hypot(bb.width(), bb.height()) + 1.0


def _halfplane(a, u, n, d, along, depth):
    """
    Rectángulo que cubre desde 'depth' por detrás de la cuerda hasta la
    paralela desplazada d hacia el interior.
    """
    ox, oy = a.x() + n[0] * d, a.y() + n[1] * d
    p1 = QgsPointXY(ox - u[0] * along, oy - u[1] * along)
    p2 = QgsPointXY(ox + u[0] * along, oy + u[1] * along)
    p3 = QgsPointXY(p2.x() - n[0] * depth, p2.y() - n[1] * depth)
    p4 = QgsPointXY(p1.x() - n[0] * depth, p1.y() - n[1] * depth)
    return QgsGeometry.fromPolygonXY([[p1, p2, p3, p4, p1]])


def _slab(a, u, n, d1, d2, along):
    """Rectángulo entre las paralelas a distancia d1 y d2 (d1 < d2) de la cuerda."""
    pts = []
    for d, s in ((d1, -1), (d1, 1), (d2, 1), (d2, -1)):
        pts.append(QgsPointXY(a.x() + n[0] * d + s * u[0] * along,
                              a.y() + n[1] * d + s * u[1] * along))
    pts.append(pts[0])
    return QgsGeometry.fromPolygonXY([pts])


def _parts(geom):
    if geom is None or geom.isEmpty():
        return []
    if geom.isMultipart():
        return [QgsGeometry.fromPolygonXY(p) for p in geom.asMultiPolygon()]
    if QgsWkbTypes.geometryType(geom.wkbType()) == QgsWkbTypes.PolygonGeometry:
        return [geom]
    # colecciones con líneas/puntos degenerados: quedarse con los polígonos
    out = []
    for g in geom.asGeometryCollection():
        if QgsWkbTypes.geometryType(g.wkbType()) == QgsWkbTypes.PolygonGeometry:
            out.extend(_parts(g))
    return out


def _side_back(side, n):
    """
    Cuánto sobresale el propio lado por detrás de su cuerda (lados curvos).
    La pieza empieza ahí: lo que la parcela tenga más atrás de la recta del
    lado no forma parte de la franja.
    """
    a = side.start
    s = [(p.x() - a.x()) * n[0] + (p.y() - a.y()) * n[1] for p in side.points]
    return max(0.0, -min(s)) + 1e-6


def _piece_on_side(geom, side, u, n, d, span, back=None):
    """
    Trozo de la parcela que toca el lado, hasta la paralela a distancia d.

    back=None: la franja empieza en la recta del lado (Strip: lo que la parcela
    tenga por detrás de esa recta no entra). back=número: la franja empieza
    'back' unidades por detrás de la cuerda (Split: entra todo lo que la
    parcela tiene por detrás de la paralela).
    """
    depth = d + (_side_back(side, n) if back is None else back)
    hp = _halfplane(side.start, u, n, d, span, depth)
    inter = geom.intersection(hp)
    parts = [p for p in _parts(inter) if p.area() > 0]
    if not parts:
        return QgsGeometry(), 0
    sg = side.geometry()
    touch = sg.buffer(1e-6, 2)
    # el trozo que toca el lado (y, si ninguno lo toca, el mayor)
    best = max(parts, key=lambda p: (p.intersects(sg),
                                     p.intersection(touch).length(), p.area()))
    return best, len(parts)


def cut_by_area(geom, side, target_area, area_calc,
                keep=KEEP_SIDE, tolerance=0.001, max_iter=200):
    """
    Corta 'geom' con una paralela a 'side' para que una de las piezas
    tenga 'target_area' (m² si es elipsoidal; unidades² del SRC si es plana).

    Devuelve un dict con:
      target_geom   pieza con el área pedida
      rest_geom     resto de la parcela
      offset        distancia de la paralela a la cuerda del lado
      target_area_result, rest_area_result
      warnings      lista de avisos (texto)
    """
    single_polygon(geom)  # valida
    if not geom.isGeosValid():
        geom = geom.makeValid()
        single_polygon(geom)

    total = area_calc.area(geom)
    if target_area <= 0:
        raise ParcelError("The requested area must be greater than 0 / El área pedida tiene que ser mayor que 0")
    if target_area >= total:
        raise ParcelError(
            "The requested area (%.3f) is not smaller than the parcel (%.3f) / "
            "El área pedida (%.3f) no es menor que la de la parcela (%.3f)"
            % (target_area, total, target_area, total))

    # el área que tiene que quedar pegada al lado
    side_target = target_area if keep == KEEP_SIDE else total - target_area

    u, n = _frame(side, geom)
    span = _span(geom) * 4
    # distancias con signo de los vértices a la cuerda (positivo hacia dentro).
    # La pieza pegada al lado se queda con todo lo que hay por detrás de la
    # paralela, también lo que la parcela tenga por detrás de la recta del lado
    # (igual que Equal y Percent); así el resto no se queda con trozos sueltos.
    ring = single_polygon(geom)[0]
    a0 = side.start
    sd = [(p.x() - a0.x()) * n[0] + (p.y() - a0.y()) * n[1] for p in ring]
    dmin, dmax = min(sd) - 1.0, max(sd) + 1.0
    back = max(0.0, -dmin) + 1.0

    warnings = []
    piece_max, nparts = _piece_on_side(geom, side, u, n, dmax, span, back)
    amax = area_calc.area(piece_max) if not piece_max.isEmpty() else 0
    if amax < side_target - tolerance:
        raise ParcelError(
            "A parallel to this side can only reach %.3f next to the side (%.3f "
            "requested); try another side / Con una paralela a este lado solo se "
            "pueden conseguir %.3f pegados al lado (se piden %.3f); prueba con otro lado"
            % (amax, side_target, amax, side_target))

    lo, hi = dmin, dmax
    piece = None
    for _ in range(max_iter):
        mid = (lo + hi) / 2
        piece, nparts = _piece_on_side(geom, side, u, n, mid, span, back)
        a = area_calc.area(piece) if not piece.isEmpty() else 0
        if abs(a - side_target) <= tolerance:
            break
        if a < side_target:
            lo = mid
        else:
            hi = mid
    if abs(a - side_target) > tolerance:
        raise ParcelError(
            "No cut parallel to this side gives the requested area (best %.3f, "
            "requested %.3f) / Ninguna paralela a este lado da el área pedida "
            "(la mejor da %.3f, se piden %.3f)"
            % (a, side_target, a, side_target))

    if nparts > 1:
        warnings.append(
            "The parallel crosses the parcel %d times (concave parcel); the bit "
            "touching the side was kept, check the result / La paralela corta la "
            "parcela en %d trozos (parcela cóncava); se ha tomado el que toca el "
            "lado, revisa el resultado" % (nparts, nparts))

    rest = geom.difference(piece)
    if rest.isMultipart() and len(_parts(rest)) > 1:
        warnings.append("The remainder is in several bits / El resto ha quedado en varios trozos")

    if keep == KEEP_SIDE:
        tgt, rst = piece, rest
    else:
        tgt, rst = rest, piece

    return {
        "target_geom": tgt,
        "rest_geom": rst,
        "offset": mid,
        "target_area_result": area_calc.area(tgt),
        "rest_area_result": area_calc.area(rst),
        "total_area": total,
        "warnings": warnings,
    }


def cut_line(side, geom, offset):
    """Línea de corte (para la vista previa), recortada a la parcela."""
    u, n = _frame(side, geom)
    span = _span(geom) * 4
    a = side.start
    ox, oy = a.x() + n[0] * offset, a.y() + n[1] * offset
    line = QgsGeometry.fromPolylineXY([
        QgsPointXY(ox - u[0] * span, oy - u[1] * span),
        QgsPointXY(ox + u[0] * span, oy + u[1] * span),
    ])
    return line.intersection(geom)


# ---------------------------------------------------------------------------
# 4. Ajustar la geometría al tipo de la capa de destino
# ---------------------------------------------------------------------------

def match_wkb(geom, wkb_type):
    """Convierte a multi si hace falta y añade Z/M a 0 si la capa las tiene."""
    g = QgsGeometry(geom)
    if QgsWkbTypes.isMultiType(wkb_type):
        g.convertToMultiType()
    else:
        g.convertToSingleType()
    abs_geom = g.get()
    if QgsWkbTypes.hasZ(wkb_type) and not QgsWkbTypes.hasZ(g.wkbType()):
        abs_geom.addZValue(0)
    if QgsWkbTypes.hasM(wkb_type) and not QgsWkbTypes.hasM(g.wkbType()):
        abs_geom.addMValue(0)
    return g


# ---------------------------------------------------------------------------
# 5. División en N partes iguales
# ---------------------------------------------------------------------------

def divide_equal(geom, side, n_parts, area_calc, tolerance=0.001, max_iter=200):
    """N piezas de igual área con cortes paralelos a 'side' (ver divide_fractions)."""
    if n_parts < 2:
        raise ParcelError("The number of parts must be 2 or more / El número de partes tiene que ser 2 o más")
    return divide_fractions(geom, side, [1.0 / n_parts] * n_parts, area_calc,
                            tolerance, max_iter)


def divide_fractions(geom, side, fractions, area_calc, tolerance=0.001, max_iter=200):
    """
    Divide 'geom' en piezas cuyas áreas son las fracciones dadas del total
    (deben sumar 1), con cortes paralelos a la cuerda de 'side'. Todas las
    paralelas se calculan sobre la parcela original: la k-ésima deja a su
    espalda la suma de las k primeras fracciones.

    Devuelve un dict con:
      pieces    lista de geometrías, de la pegada al lado a la más lejana
      areas     lista de áreas
      offsets   distancia de cada paralela a la cuerda (len(fractions) - 1)
      total_area, warnings
    """
    single_polygon(geom)
    if not geom.isGeosValid():
        geom = geom.makeValid()
        single_polygon(geom)
    if len(fractions) < 2:
        raise ParcelError("At least two pieces are needed / Hacen falta al menos dos piezas")
    if any(f <= 0 for f in fractions) or abs(sum(fractions) - 1.0) > 1e-9:
        raise ParcelError("Fractions must be positive and add up to 1 / Las fracciones tienen que ser positivas y sumar 1")
    n_parts = len(fractions)

    total = area_calc.area(geom)
    u, n = _frame(side, geom)
    span = _span(geom) * 4
    a = side.start

    # distancias con signo de los vértices a la cuerda, en la dirección n
    ring = single_polygon(geom)[0]
    s = [(p.x() - a.x()) * n[0] + (p.y() - a.y()) * n[1] for p in ring]
    lo0, hi0 = min(s) - 1.0, max(s) + 1.0

    def behind(d):
        return geom.intersection(_halfplane(a, u, n, d, span, span + abs(lo0)))

    def area_behind(d):
        g = behind(d)
        return area_calc.area(g) if not g.isEmpty() else 0.0

    offsets = []
    lo = lo0
    cum = 0.0
    for k in range(1, n_parts):
        cum += fractions[k - 1]
        target = total * cum
        l, h = lo, hi0
        d = (l + h) / 2
        for _ in range(max_iter):
            d = (l + h) / 2
            ab = area_behind(d)
            if abs(ab - target) <= tolerance / 2:
                break
            if ab < target:
                l = d
            else:
                h = d
        offsets.append(d)
        lo = d

    # cada pieza = parcela ∩ franja entre dos paralelas (sin restas, que en
    # GEOS dejan espigas de área cero a lo largo de los bordes)
    warnings = []
    bounds = [lo0] + offsets + [hi0]
    pieces = [geom.intersection(_slab(a, u, n, bounds[i], bounds[i + 1], span))
              for i in range(n_parts)]

    clean = []
    piece_warnings = {}
    for i, pc in enumerate(pieces, start=1):
        parts = _parts(pc)
        g = QgsGeometry.collectGeometry(parts) if len(parts) > 1 else (parts[0] if parts else QgsGeometry())
        if len(parts) > 1:
            w = ("Piece %d is split into %d bits (concave parcel) / "
                 "La pieza %d ha quedado en %d trozos (parcela cóncava)"
                 % (i, len(parts), i, len(parts)))
            warnings.append(w)
            piece_warnings[i] = w
        clean.append(g)

    areas = [area_calc.area(g) if not g.isEmpty() else 0.0 for g in clean]
    for i, (ar, f) in enumerate(zip(areas, fractions), start=1):
        if abs(ar - total * f) > tolerance:
            raise ParcelError(
                "Piece %d has %.3f instead of %.3f / La pieza %d tiene %.3f en vez de %.3f"
                % (i, ar, total * f, i, ar, total * f))
    return {
        "pieces": clean,
        "areas": areas,
        "offsets": offsets,
        "total_area": total,
        "warnings": warnings,
        "piece_warnings": piece_warnings,
    }


# ---------------------------------------------------------------------------
# 6. Porcentajes escritos por el usuario
# ---------------------------------------------------------------------------

def parse_percentages(text):
    """
    Lee '43.2;20.5;2.3' (o con coma decimal: '43,2;20,5;2,3').

    Devuelve (valores, resto): resto es lo que falta hasta 100 (0 si suman
    100). Lanza ParcelError con un mensaje bilingüe si algo no cuadra.
    """
    if text is None or not str(text).strip():
        raise ParcelError("Write the percentages, e.g. 43.2;20.5 / "
                          "Escribe los porcentajes, p. ej. 43,2;20,5")
    values = []
    for tok in str(text).split(";"):
        tok = tok.strip()
        if not tok:
            continue
        try:
            v = float(tok.replace(",", "."))
        except ValueError:
            raise ParcelError("'%s' is not a number / '%s' no es un número" % (tok, tok))
        if v <= 0:
            raise ParcelError("Percentages must be greater than 0 / "
                              "Los porcentajes tienen que ser mayores que 0 (%s)" % tok)
        values.append(v)
    if not values:
        raise ParcelError("No percentages found / No hay porcentajes")
    total = sum(values)
    if total > 100 + 1e-9:
        over = total - 100
        raise ParcelError(
            "They add up to %.4g %%, %.4g over 100 / "
            "Suman %s %%, te pasas en %s"
            % (total, over, ("%.4g" % total).replace(".", ","),
               ("%.4g" % over).replace(".", ",")))
    rest = 100 - total
    if rest < 1e-6:
        rest = 0.0
    if len(values) == 1 and rest == 0:
        raise ParcelError("A single 100 % piece is not a split / "
                          "Una sola pieza del 100 % no es un corte")
    return values, rest


# ---------------------------------------------------------------------------
# 7. Strip: franja de ancho fijo pegada a un lado
# ---------------------------------------------------------------------------

def cut_strip(geom, side, width, area_calc):
    """
    Corta la franja de la parcela entre la cuerda de 'side' y su paralela a
    'width' unidades del SRC hacia el interior. Si la parcela es cóncava y la
    paralela la cruza varias veces, la franja es el trozo que toca el lado.
    """
    single_polygon(geom)
    if not geom.isGeosValid():
        geom = geom.makeValid()
        single_polygon(geom)
    if width <= 0:
        raise ParcelError("Width must be greater than 0 / El ancho tiene que ser mayor que 0")
    u, n = _frame(side, geom)
    span = _span(geom) * 4
    ring = single_polygon(geom)[0]
    dmax = max(_dist_point_to_line(QgsPointXY(p), side.start, side.end) for p in ring)
    if width >= dmax:
        raise ParcelError(
            "The strip (%.3f) covers the whole parcel (max depth %.3f) / "
            "La franja (%.3f) cubre toda la parcela (fondo máximo %.3f)"
            % (width, dmax, width, dmax))
    piece, nparts = _piece_on_side(geom, side, u, n, width, span)
    if piece.isEmpty():
        raise ParcelError("The strip is empty / La franja está vacía")
    rest = geom.difference(piece)
    warnings = []
    if nparts > 1:
        warnings.append("The parallel crosses the parcel %d times (concave parcel); the "
                        "bit touching the side was kept / La paralela corta la parcela "
                        "en %d trozos (parcela cóncava); se ha tomado el que toca el lado"
                        % (nparts, nparts))
    return {
        "strip_geom": piece,
        "rest_geom": rest,
        "strip_area": area_calc.area(piece),
        "rest_area": area_calc.area(rest),
        "total_area": area_calc.area(geom),
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# 8. Perpendicular: corte perpendicular a un lado
# ---------------------------------------------------------------------------

LEFT = 0
RIGHT = 1


def cut_perpendicular(geom, side, target_area, area_calc, where=LEFT,
                      tolerance=0.001, max_iter=200):
    """
    Corta la parcela con una línea perpendicular a la cuerda de 'side' para
    que la pieza de la izquierda (o de la derecha) tenga 'target_area'.
    Izquierda y derecha se entienden de pie sobre el lado, mirando hacia el
    interior de la parcela.
    """
    single_polygon(geom)
    if not geom.isGeosValid():
        geom = geom.makeValid()
        single_polygon(geom)
    total = area_calc.area(geom)
    if target_area <= 0:
        raise ParcelError("The requested area must be greater than 0 / "
                          "El área pedida tiene que ser mayor que 0")
    if target_area >= total:
        raise ParcelError(
            "The requested area (%.3f) is not smaller than the parcel (%.3f) / "
            "El área pedida (%.3f) no es menor que la de la parcela (%.3f)"
            % (target_area, total, target_area, total))

    u, n = _frame(side, geom)          # n apunta al interior
    left = (-n[1], n[0])               # izquierda mirando en la dirección n
    # m: dirección de barrido; la pieza pedida es la que queda "detrás"
    m = (-left[0], -left[1]) if where == LEFT else left
    along = (-m[1], m[0])
    o = side.start
    span = _span(geom) * 4
    ring = single_polygon(geom)[0]
    s = [(p.x() - o.x()) * m[0] + (p.y() - o.y()) * m[1] for p in ring]
    lo, hi = min(s) - 1.0, max(s) + 1.0
    depth = span + (hi - lo)

    def behind(c):
        return geom.intersection(_halfplane(o, along, m, c, span, depth))

    c = (lo + hi) / 2
    piece = None
    for _ in range(max_iter):
        c = (lo + hi) / 2
        piece = behind(c)
        a = area_calc.area(piece) if not piece.isEmpty() else 0.0
        if abs(a - target_area) <= tolerance:
            break
        if a < target_area:
            lo = c
        else:
            hi = c
    if abs(a - target_area) > tolerance:
        raise ParcelError(
            "No perpendicular cut gives the requested area (best %.3f, requested %.3f) / "
            "Ningún corte perpendicular da el área pedida (el mejor da %.3f, se piden %.3f)"
            % (a, target_area, a, target_area))

    parts = _parts(piece)
    warnings = []
    if len(parts) > 1:
        warnings.append("The requested piece is split into %d bits (concave parcel) / "
                        "La pieza pedida ha quedado en %d trozos (parcela cóncava)"
                        % (len(parts), len(parts)))
    rest = geom.intersection(_halfplane(o, along, (-m[0], -m[1]), -c, span, depth))
    if len(_parts(rest)) > 1:
        warnings.append("The remainder is split into several bits / "
                        "El resto ha quedado en varios trozos")
    return {
        "target_geom": piece,
        "rest_geom": rest,
        "target_area_result": area_calc.area(piece),
        "rest_area_result": area_calc.area(rest),
        "total_area": total,
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# 9. Pivot: corte que sale de un punto fijo del borde y gira
# ---------------------------------------------------------------------------

CLOCKWISE = 0
COUNTERCLOCKWISE = 1


def _ring_clockwise(pts):
    """True si el anillo (cerrado) va en sentido horario."""
    s = 0.0
    for i in range(len(pts) - 1):
        s += (pts[i + 1].x() - pts[i].x()) * (pts[i + 1].y() + pts[i].y())
    return s > 0


def corners(geom, sagitta_tol=0.10):
    """
    Esquinas de la parcela (inicios de los lados fusionados), numeradas en
    sentido horario empezando por la más al norte (y, si empatan, la más al
    oeste). Devuelve lista de QgsPointXY; corners[0] es la esquina 1.
    """
    sides = merged_sides(geom, sagitta_tol)
    ring = [QgsPointXY(p) for p in single_polygon(geom)[0]]
    cw = _ring_clockwise(ring)
    starts = {(round(s.start.x(), 6), round(s.start.y(), 6)): s.start for s in sides}
    # recorrer el anillo en sentido horario y quedarse con las esquinas en ese orden
    seq = ring[:-1] if cw else list(reversed(ring[:-1]))
    ordered = []
    for p in seq:
        k = (round(p.x(), 6), round(p.y(), 6))
        if k in starts and k not in [(round(q.x(), 6), round(q.y(), 6)) for q in ordered]:
            ordered.append(starts[k])
    first = max(range(len(ordered)), key=lambda i: (ordered[i].y(), -ordered[i].x()))
    return ordered[first:] + ordered[:first]


def _cw_ring_with_point(geom, P, snap):
    """
    Anillo exterior en sentido horario (sin cerrar) con el punto P insertado
    sobre el borde. Devuelve (puntos, índice de P). Error si P está lejos.
    """
    ring = [QgsPointXY(p) for p in single_polygon(geom)[0]]
    if not _ring_clockwise(ring):
        ring = list(reversed(ring))
    pts = ring[:-1]
    best = None
    for i in range(len(pts)):
        a, b = pts[i], pts[(i + 1) % len(pts)]
        dx, dy = b.x() - a.x(), b.y() - a.y()
        L2 = dx * dx + dy * dy
        t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((P.x() - a.x()) * dx + (P.y() - a.y()) * dy) / L2))
        q = QgsPointXY(a.x() + t * dx, a.y() + t * dy)
        d = q.distance(P)
        if best is None or d < best[0]:
            best = (d, i, t, q)
    d, i, t, q = best
    if d > snap:
        raise ParcelError("The pivot point is %.3f from the parcel boundary (max %.3f) / "
                          "El punto de giro está a %.3f del borde de la parcela (máx. %.3f)"
                          % (d, snap, d, snap))
    n = len(pts)
    if t < 1e-9:
        return pts, i
    if t > 1 - 1e-9:
        return pts, (i + 1) % n
    return pts[:i + 1] + [q] + pts[i + 1:], i + 1


def _ray_exit(pts, k, theta):
    """Primer corte del rayo desde pts[k] con ángulo theta contra el anillo."""
    P = pts[k]
    dx, dy = math.cos(theta), math.sin(theta)
    n = len(pts)
    best = None
    for i in range(n):
        if i == k or (i + 1) % n == k:
            continue  # lados que salen del propio punto
        a, b = pts[i], pts[(i + 1) % n]
        ex, ey = b.x() - a.x(), b.y() - a.y()
        den = dx * ey - dy * ex
        if abs(den) < 1e-15:
            continue
        wx, wy = a.x() - P.x(), a.y() - P.y()
        s = (wx * ey - wy * ex) / den        # distancia a lo largo del rayo
        t = (wx * dy - wy * dx) / den        # posición en el lado
        if s > 1e-9 and -1e-12 <= t <= 1 + 1e-12:
            if best is None or s < best[0]:
                best = (s, i, min(max(t, 0.0), 1.0))
    return best


def _pivot_pieces(pts, k, theta):
    """Piezas a cada lado de la cuerda desde pts[k]; A = la que sigue el sentido horario."""
    hit = _ray_exit(pts, k, theta)
    if hit is None:
        return None, None
    s, i, t = hit
    a, b = pts[i], pts[(i + 1) % len(pts)]
    Q = QgsPointXY(a.x() + t * (b.x() - a.x()), a.y() + t * (b.y() - a.y()))
    n = len(pts)
    A = [pts[k]]
    j = (k + 1) % n
    while True:
        A.append(pts[j])
        if j == i:
            break
        j = (j + 1) % n
    A.append(Q)
    B = [Q]
    j = (i + 1) % n
    while True:
        B.append(pts[j])
        if j == k:
            break
        j = (j + 1) % n

    def poly(lst):
        out = []
        for p in lst:
            if not out or p.distance(out[-1]) > 1e-9:
                out.append(p)
        if len(out) < 3:
            return QgsGeometry()
        return QgsGeometry.fromPolygonXY([out + [out[0]]])
    return poly(A), poly(B)


def cut_pivot(geom, pivot, target_area, area_calc, direction=CLOCKWISE,
              snap=1.0, tolerance=0.001, max_iter=200):
    """
    Corta la parcela con un segmento que sale de 'pivot' (sobre el borde) y
    gira hasta que la pieza pedida tiene 'target_area'. La pieza pedida es la
    que arranca en el punto de giro y sigue el borde en sentido horario (o
    antihorario).
    """
    single_polygon(geom)
    if not geom.isGeosValid():
        geom = geom.makeValid()
        single_polygon(geom)
    total = area_calc.area(geom)
    if target_area <= 0:
        raise ParcelError("The requested area must be greater than 0 / "
                          "El área pedida tiene que ser mayor que 0")
    if target_area >= total:
        raise ParcelError(
            "The requested area (%.3f) is not smaller than the parcel (%.3f) / "
            "El área pedida (%.3f) no es menor que la de la parcela (%.3f)"
            % (target_area, total, target_area, total))

    pts, k = _cw_ring_with_point(geom, pivot, snap)
    n = len(pts)
    P = pts[k]
    nxt, prv = pts[(k + 1) % n], pts[(k - 1) % n]
    a_next = math.atan2(nxt.y() - P.y(), nxt.x() - P.x())
    a_prev = math.atan2(prv.y() - P.y(), prv.x() - P.x())
    # anillo horario: el interior queda a la derecha al avanzar, así que desde
    # la dirección del lado siguiente se gira en sentido horario (ángulo que
    # baja) hasta la del lado anterior
    span = (a_next - a_prev) % (2 * math.pi)
    if span < 1e-9:
        span = 2 * math.pi

    holes = single_polygon(geom)[1:]
    holes_g = [QgsGeometry.fromPolygonXY([h]) for h in holes]

    def pieces(frac):
        theta = a_next - frac * span
        A, B = _pivot_pieces(pts, k, theta)
        if A is None:
            return None, None
        for h in holes_g:
            A = A.difference(h)
            B = B.difference(h)
        return A, B

    want_A = direction == CLOCKWISE
    goal = target_area if want_A else total - target_area
    lo, hi = 1e-9, 1 - 1e-9
    A = B = None
    for _ in range(max_iter):
        mid = (lo + hi) / 2
        A, B = pieces(mid)
        if A is None:
            lo = mid
            continue
        a = area_calc.area(A)
        if abs(a - goal) <= tolerance:
            break
        if a < goal:
            lo = mid
        else:
            hi = mid
    if A is None:
        raise ParcelError("No valid cut from this point / No hay corte válido desde este punto")
    a = area_calc.area(A)
    warnings = []
    if abs(a - goal) > tolerance:
        raise ParcelError(
            "From this point a single straight cut can reach %.3f, not %.3f (concave parcel) / "
            "Desde este punto un corte recto llega a %.3f, no a %.3f (parcela cóncava)"
            % (a if want_A else total - a, target_area, a if want_A else total - a, target_area))
    tgt, rst = (A, B) if want_A else (B, A)
    return {
        "target_geom": tgt,
        "rest_geom": rst,
        "target_area_result": area_calc.area(tgt),
        "rest_area_result": area_calc.area(rst),
        "total_area": total,
        "pivot": P,
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# 10. Boundary: mover el lindero común de dos parcelas
# ---------------------------------------------------------------------------

def _poly_parts_2d(geom):
    return [QgsGeometry.fromPolygonXY(p) for p in
            (geom.asMultiPolygon() if geom.isMultipart() else [geom.asPolygon()])]


def shared_segment(geom_a, geom_b, sagitta_tol=0.10, snap=0.01):
    """
    Tramo recto más largo del lindero común de A y B (tras fusionar segmentos
    casi alineados). Devuelve un Side cuyos puntos están sobre el borde de A.
    """
    ra = single_polygon(geom_a)[0]
    bb = QgsGeometry.fromPolylineXY([QgsPointXY(p) for p in single_polygon(geom_b)[0]])
    buf = bb.buffer(snap, 4)
    # vértices de A que están sobre el borde de B, en orden del anillo
    pts = [QgsPointXY(p) for p in ra[:-1]]
    on = [buf.contains(QgsGeometry.fromPointXY(p)) for p in pts]
    n = len(pts)
    if sum(on) < 2:
        raise ParcelError("The two parcels do not share a boundary / "
                          "Las dos parcelas no comparten lindero")
    # empezar en un vértice que no esté en el lindero común para no partir tramos
    start = next((i for i in range(n) if not on[i]), 0)
    runs, cur = [], []
    for kk in range(n + 1):
        i = (start + kk) % n
        seg_ok = False
        if cur:
            a, b = cur[-1], pts[i]
            mid = QgsPointXY((a.x() + b.x()) / 2, (a.y() + b.y()) / 2)
            seg_ok = on[i] and buf.contains(QgsGeometry.fromPointXY(mid))
        if on[i] and (not cur or seg_ok):
            cur.append(pts[i])
        else:
            if len(cur) >= 2:
                runs.append(cur)
            cur = [pts[i]] if on[i] else []
    if len(cur) >= 2:
        runs.append(cur)
    if not runs:
        raise ParcelError("The two parcels only touch at a point / "
                          "Las dos parcelas solo se tocan en un punto")
    # fusionar cada tramo en rectas con la misma regla que los lados
    best = None
    for run in runs:
        i = 0
        while i < len(run) - 1:
            j = i + 1
            while j + 1 < len(run) and all(
                    _dist_point_to_line(run[kk], run[i], run[j + 1]) <= sagitta_tol
                    and _projection_inside(run[kk], run[i], run[j + 1])
                    for kk in range(i + 1, j + 1)):
                j += 1
            sd = Side(run[i:j + 1])
            if best is None or sd.chord > best.chord:
                best = sd
            i = j
    return best


def move_boundary(geom_a, geom_b, target_a, area_calc, sagitta_tol=0.10,
                  tolerance=0.001, max_iter=200):
    """
    Desplaza en paralelo el tramo recto más largo del lindero común de A y B
    hasta que A tenga 'target_a'. B se queda con el resto. La unión A ∪ B no
    cambia, así que las parcelas vecinas no se tocan.
    """
    for g in (geom_a, geom_b):
        single_polygon(g)
    A = geom_a if geom_a.isGeosValid() else geom_a.makeValid()
    B = geom_b if geom_b.isGeosValid() else geom_b.makeValid()
    if A.intersection(B).area() > 1e-3:
        raise ParcelError("The two parcels overlap / Las dos parcelas se solapan")
    area_a, area_b = area_calc.area(A), area_calc.area(B)
    total = area_a + area_b
    if not (0 < target_a < total):
        raise ParcelError(
            "The requested area must be between 0 and %.3f (both parcels together) / "
            "El área pedida tiene que estar entre 0 y %.3f (las dos parcelas juntas)"
            % (total, total))
    seg = shared_segment(A, B, sagitta_tol)
    delta = target_a - area_a
    if abs(delta) <= tolerance:
        return {"geom_a": A, "geom_b": B, "area_a": area_a, "area_b": area_b,
                "shift": 0.0, "segment_len": seg.chord, "warnings": []}

    grow, shrink = (A, B) if delta > 0 else (B, A)
    goal_shrink = area_calc.area(shrink) - abs(delta)
    a, b = seg.start, seg.end
    L = a.distance(b)
    u = ((b.x() - a.x()) / L, (b.y() - a.y()) / L)
    n = (-u[1], u[0])
    mid = QgsPointXY((a.x() + b.x()) / 2, (a.y() + b.y()) / 2)
    eps = max(0.01, 1e-3 * L)
    if not shrink.contains(QgsGeometry.fromPointXY(
            QgsPointXY(mid.x() + n[0] * eps, mid.y() + n[1] * eps))):
        n = (-n[0], -n[1])
    span = _span(shrink.combine(grow)) * 4
    ring = single_polygon(shrink)[0]
    dmax = max(_dist_point_to_line(QgsPointXY(p), a, b) for p in ring) + 1.0
    segg = QgsGeometry.fromPolylineXY([a, b])

    def strip(d):
        band = shrink.intersection(_halfplane(a, u, n, d, span, d + 1e-6))
        parts = [p for p in _parts(band) if p.area() > 0]
        if not parts:
            return QgsGeometry()
        return max(parts, key=lambda p: p.intersection(segg.buffer(1e-4, 2)).length()
                   + (1e9 if p.intersects(segg) else 0))

    lo, hi = 0.0, dmax
    new_shrink = shrink
    d = 0.0
    for _ in range(max_iter):
        d = (lo + hi) / 2
        st = strip(d)
        new_shrink = shrink.difference(st) if not st.isEmpty() else shrink
        a_s = area_calc.area(new_shrink)
        if abs(a_s - goal_shrink) <= tolerance:
            break
        if a_s > goal_shrink:
            lo = d
        else:
            hi = d
    else:
        raise ParcelError("Could not reach the requested area by moving the common "
                          "boundary / No se llega al área pedida moviendo el lindero común")
    union = A.combine(B)
    new_grow = union.difference(new_shrink)
    warnings = []
    for g, name in ((new_shrink, "shrinking"), (new_grow, "growing")):
        if len(_parts(g)) > 1:
            warnings.append("The %s parcel is now in several bits / Una parcela ha "
                            "quedado en varios trozos" % name)
    na, nb = (new_grow, new_shrink) if delta > 0 else (new_shrink, new_grow)
    return {
        "geom_a": na, "geom_b": nb,
        "area_a": area_calc.area(na), "area_b": area_calc.area(nb),
        "shift": d if delta > 0 else -d,
        "segment_len": seg.chord,
        "warnings": warnings,
    }
