"""Apariencia del restaurante abierto: tema de colores e ícono de la aplicación (ventanas, barra de tareas, Alt+Tab).

Se guarda en la base de datos (Datos del restaurante) y se aplica al abrir el inicio de sesión, al cambiar de
restaurante y al guardar los datos. El ícono del ejecutable, del instalador y de los accesos directos es el de Italos
(se fija al compilar); en Windows, `accesos_directos.aplicar_icono` puede hacer que los accesos directos usen el
ícono del restaurante.
"""
from app.utils import tema
from app.utils.plataforma import ruta_recurso

ICONO_DEFECTO = "assets/icons/app.ico"
LADO_ICONO = 256


def icono_app(datos=None):
    """QIcon con el ícono propio (bytes PNG) o el de Italos."""
    from PyQt5.QtGui import QIcon, QPixmap

    if datos:
        px = QPixmap()
        if px.loadFromData(datos):
            return QIcon(px)
    return QIcon(ruta_recurso(ICONO_DEFECTO))


def preparar_icono(ruta):
    """Lee una imagen, la centra en un cuadrado transparente de 256 px y la devuelve como bytes PNG."""
    from PyQt5.QtCore import QBuffer, QByteArray, QIODevice, Qt
    from PyQt5.QtGui import QImage, QPainter

    img = QImage(ruta)
    if img.isNull():
        raise ValueError("No se pudo leer la imagen. Use un archivo PNG, JPG, BMP o ICO.")
    img = img.scaled(LADO_ICONO, LADO_ICONO, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    lienzo = QImage(LADO_ICONO, LADO_ICONO, QImage.Format_ARGB32)
    lienzo.fill(Qt.transparent)
    p = QPainter(lienzo)
    p.drawImage((LADO_ICONO - img.width()) // 2, (LADO_ICONO - img.height()) // 2, img)
    p.end()
    datos = QByteArray()
    buf = QBuffer(datos)
    buf.open(QIODevice.WriteOnly)
    lienzo.save(buf, "PNG")
    buf.close()
    return bytes(datos)


def aplicar_desde_bd(db, app=None):
    """Aplica el tema y el ícono del restaurante de `db` a toda la aplicación. Devuelve la identidad."""
    from PyQt5.QtWidgets import QApplication

    from app.controllers.restaurante_controller import RestauranteController

    app = app or QApplication.instance()
    ident = RestauranteController(db).identidad()
    if app is None:
        return ident
    tema.aplicar(app, ident.get("color_primario"), ident.get("color_acento"))
    icono = icono_app(ident.get("icono"))
    app.setWindowIcon(icono)
    for w in app.topLevelWidgets():
        if w.isWindow():
            w.setWindowIcon(icono)
    return ident
