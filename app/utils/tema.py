"""Tema de colores e ícono de la aplicación, personalizables por restaurante (se guardan en la base de datos).

El tema se define con dos colores: PRINCIPAL (rojo Italos #a20f22 por defecto) y ACENTO (dorado #db9930). De ellos se
derivan los tonos que usa la interfaz (hover, presionado, fondos suaves, bordes).

Los colores de marca están escritos en muchas hojas de estilo de la app. En lugar de cambiarlas una por una, un filtro
de eventos TRADUCE los colores heredados (LEGADO) a los del tema activo en cada hoja de estilo que se aplica, incluso
las que se aplican después (p. ej. al colapsar el menú). Con el tema por defecto la traducción es la identidad: la app
se ve exactamente como siempre.

Los documentos exportados (Excel/PDF) conservan los colores de marca de Italos.
"""
from __future__ import annotations

import re

# Colores de marca escritos en la app (no cambiar: son la clave de la traducción)
LEGADO = {
    "primario": "#a20f22", "primario_hover": "#7d0b1a", "primario_presionado": "#5e0814",
    "acento": "#db9930", "acento_hover": "#b8801f",
    "suave": "#fff0f1", "suave_2": "#ffe8ea", "suave_3": "#ffdde0",
    "borde_suave": "#f0e0e2", "borde_suave_2": "#f0d0d4", "borde_medio": "#e0c0c3", "atenuado": "#e3a5ad",
    "fila_alterna": "#fdf5f5",
}
PRINCIPAL_DEFECTO, ACENTO_DEFECTO = LEGADO["primario"], LEGADO["acento"]

TEMAS = {
    "Italos (rojo)": (PRINCIPAL_DEFECTO, ACENTO_DEFECTO),
    "Vino": ("#6d1b3b", "#c9a227"),
    "Azul marino": ("#1f4e79", "#e0a526"),
    "Verde": ("#2e7d32", "#f9a825"),
    "Gris carbón": ("#37474f", "#ff8f00"),
    "Naranja": ("#c2410c", "#334155"),
}

_HEX = re.compile(r"#[0-9a-fA-F]{6}\b")
_actual = dict(LEGADO)            # paleta activa
_traduccion = {}                  # hex legado (minúsculas) -> hex del tema
_version = 0                      # cambia con cada tema aplicado


def _rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _hex(rgb):
    return "#{:02x}{:02x}{:02x}".format(*(max(0, min(255, round(c))) for c in rgb))


def mezclar(color, otro, t):
    """Mezcla `color` con `otro` (t = 0 → color, 1 → otro)."""
    a, b = _rgb(color), _rgb(otro)
    return _hex(tuple(x + (y - x) * t for x, y in zip(a, b)))


def es_color(texto):
    return bool(texto) and bool(re.fullmatch(r"#[0-9a-fA-F]{6}", str(texto).strip()))


def paleta(principal=None, acento=None):
    """Tonos derivados de los dos colores. Con los colores por defecto devuelve exactamente LEGADO."""
    principal = (principal if es_color(principal) else PRINCIPAL_DEFECTO).lower()
    acento = (acento if es_color(acento) else ACENTO_DEFECTO).lower()
    if principal == PRINCIPAL_DEFECTO and acento == ACENTO_DEFECTO:
        return dict(LEGADO)
    negro, blanco = "#000000", "#ffffff"
    return {
        "primario": principal, "primario_hover": mezclar(principal, negro, 0.23),
        "primario_presionado": mezclar(principal, negro, 0.42),
        "acento": acento, "acento_hover": mezclar(acento, negro, 0.16),
        "suave": mezclar(principal, blanco, 0.94), "suave_2": mezclar(principal, blanco, 0.91),
        "suave_3": mezclar(principal, blanco, 0.86), "borde_suave": mezclar(principal, blanco, 0.88),
        "borde_suave_2": mezclar(principal, blanco, 0.80), "borde_medio": mezclar(principal, blanco, 0.72),
        "atenuado": mezclar(principal, blanco, 0.62),
        "fila_alterna": mezclar(principal, blanco, 0.965),
    }


def color(clave):
    """Color activo del tema (p. ej. color('primario'))."""
    return _actual[clave]


def es_defecto():
    return _actual == LEGADO


def traducir(qss):
    """Reemplaza en una hoja de estilos los colores de marca heredados por los del tema activo."""
    if not qss or not _traduccion:
        return qss
    return _HEX.sub(lambda m: _traduccion.get(m.group(0).lower(), m.group(0)), qss)


def establecer(principal=None, acento=None):
    """Fija el tema activo (sin tocar widgets). Devuelve la paleta."""
    global _actual, _traduccion, _version
    _actual = paleta(principal, acento)
    _traduccion = {LEGADO[k]: v for k, v in _actual.items() if v != LEGADO[k]}
    _version += 1
    return _actual


# ----------------------------------------------------------------------------- Qt
_PROP_ORIGINAL, _PROP_TRADUCIDA = "tema_qss_original", "tema_qss_traducida"


def _retraducir(w):
    """Aplica el tema a la hoja de estilos de un widget, recordando la original para poder cambiar de tema."""
    actual = w.styleSheet()
    if not actual or w.property("tema_excluir"):
        return  # sin hoja de estilos, o colores elegidos a propósito (muestras de color)
    if w.property(_PROP_ORIGINAL) is not None and w.property(_PROP_TRADUCIDA) == actual:
        original = w.property(_PROP_ORIGINAL)   # la hoja es nuestra traducción: se retraduce desde la original
    else:
        original = actual                        # el código puso una hoja nueva (con los colores heredados)
    nueva = traducir(original)
    w.setProperty(_PROP_ORIGINAL, original)
    w.setProperty(_PROP_TRADUCIDA, nueva)
    if nueva != actual:
        w.setStyleSheet(nueva)


class FiltroTema:
    """Filtro de eventos de la QApplication: traduce cada hoja de estilos que se aplica a un widget."""

    _instancia = None

    @classmethod
    def instalar(cls, app):
        from PyQt5.QtCore import QEvent, QObject

        if cls._instancia is not None:
            return cls._instancia

        class _Filtro(QObject):
            def eventFilter(self, obj, event):
                if _traduccion and event.type() in (QEvent.Polish, QEvent.StyleChange):
                    try:
                        if hasattr(obj, "styleSheet") and obj.styleSheet():
                            _retraducir(obj)
                    except RuntimeError:
                        pass  # widget en destrucción
                return False

        cls._instancia = _Filtro(app)
        app.installEventFilter(cls._instancia)
        return cls._instancia


_PROP_SVG = "tema_icono_svg"


def icono_svg(ruta, lado=48):
    """QIcon de un SVG con los colores de marca traducidos al tema activo (los íconos del menú traen el rojo)."""
    from PyQt5.QtCore import QByteArray, Qt
    from PyQt5.QtGui import QIcon, QPainter, QPixmap
    from PyQt5.QtSvg import QSvgRenderer

    try:
        with open(ruta, encoding="utf-8") as f:
            svg = traducir(f.read())
    except OSError:
        return QIcon(ruta)
    rend = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    px = QPixmap(lado, lado)
    px.fill(Qt.transparent)
    p = QPainter(px)
    rend.render(p)
    p.end()
    return QIcon(px)


def poner_icono_svg(widget, ruta):
    """Pone el ícono SVG y recuerda la ruta para volver a colorearlo si cambia el tema."""
    widget.setProperty(_PROP_SVG, ruta)
    widget.setIcon(icono_svg(ruta))


def aplicar(app, principal=None, acento=None):
    """Aplica el tema a toda la aplicación (hoja global + widgets existentes) y deja el filtro instalado."""
    from app.styles import GLOBAL_STYLES

    establecer(principal, acento)
    FiltroTema.instalar(app)
    app.setStyleSheet(traducir(GLOBAL_STYLES))
    for w in app.allWidgets():
        try:
            _retraducir(w)
            ruta_svg = w.property(_PROP_SVG)
            if ruta_svg:
                w.setIcon(icono_svg(ruta_svg))
        except RuntimeError:
            continue
    for w in app.topLevelWidgets():
        if w.isWindow() and w.isVisible():
            colorear_barra_titulo(w)
    return _actual


def colorear_barra_titulo(ventana):
    """Barra de título con el color principal del tema y texto blanco (Windows 11)."""
    from app.utils.plataforma import colorear_barra_titulo as _colorear

    _colorear(ventana, _actual["primario"])
