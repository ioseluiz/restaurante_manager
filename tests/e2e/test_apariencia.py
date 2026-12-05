"""Apariencia por restaurante: tema de colores, ícono de la app y accesos directos de Windows."""
import os
import sys

import pytest

from app.utils import tema


def test_tema_por_defecto_es_el_de_siempre():
    assert tema.paleta() == tema.LEGADO
    assert tema.paleta("#A20F22", "#DB9930") == tema.LEGADO
    tema.establecer()
    assert tema.traducir("background:#a20f22") == "background:#a20f22"


def test_paleta_derivada_y_traduccion():
    p = tema.paleta("#1f4e79", "#e0a526")
    assert p["primario"] == "#1f4e79" and p["acento"] == "#e0a526"
    assert p["primario_hover"] == tema.mezclar("#1f4e79", "#000000", 0.23)
    assert p["suave"] == tema.mezclar("#1f4e79", "#ffffff", 0.94)
    tema.establecer("#1f4e79", "#e0a526")
    qss = "QPushButton { background:#A20F22; border:1px solid #f0e0e2; color:#2c3e50 } QFrame { color:#db9930 }"
    assert tema.traducir(qss) == (f"QPushButton {{ background:#1f4e79; border:1px solid {p['borde_suave']}; "
                                  f"color:#2c3e50 }} QFrame {{ color:#e0a526 }}")


def test_aplicar_tema_a_widgets_existentes_nuevos_y_volver(qapp):
    from PyQt5.QtWidgets import QPushButton

    viejo = QPushButton("antes")
    viejo.setStyleSheet("QPushButton { background: #a20f22; }")
    tema.aplicar(qapp, "#2e7d32", "#f9a825")
    assert "#2e7d32" in viejo.styleSheet() and "#a20f22" not in viejo.styleSheet()
    assert "#2e7d32" in qapp.styleSheet()
    nuevo = QPushButton("después")                       # hoja puesta después (p. ej. al colapsar el menú)
    nuevo.setStyleSheet("QPushButton { color: #a20f22; }")
    qapp.processEvents()
    assert "#2e7d32" in nuevo.styleSheet()
    excluido = QPushButton("muestra")
    excluido.setProperty("tema_excluir", True)
    excluido.setStyleSheet("background: #a20f22")
    qapp.processEvents()
    assert excluido.styleSheet() == "background: #a20f22"
    tema.aplicar(qapp)                                   # vuelve al tema de Italos: hojas originales
    assert viejo.styleSheet() == "QPushButton { background: #a20f22; }"
    assert nuevo.styleSheet() == "QPushButton { color: #a20f22; }"


def test_apariencia_se_guarda_por_restaurante(db, qapp):
    from app.controllers.restaurante_controller import RestauranteController
    from app.utils.apariencia import aplicar_desde_bd, icono_app, preparar_icono

    ctrl = RestauranteController(db)
    ident = ctrl.identidad()
    assert ident["color_primario"] == "" and ident["icono"] is None
    with pytest.raises(ValueError):
        ctrl.guardar_apariencia("rojo", "", None)
    raiz = os.path.join(os.path.dirname(__file__), "..", "..")
    icono = preparar_icono(os.path.join(raiz, "assets", "imgs", "restaurant.png"))
    ctrl.guardar_apariencia("#1F4E79", "#e0a526", icono)
    ident = ctrl.identidad()
    assert (ident["color_primario"], ident["color_acento"]) == ("#1f4e79", "#e0a526")
    from PyQt5.QtGui import QImage
    img = QImage.fromData(ident["icono"])
    assert (img.width(), img.height()) == (256, 256)
    aplicar_desde_bd(db, qapp)
    assert tema.color("primario") == "#1f4e79"
    assert not qapp.windowIcon().isNull() and not icono_app(None).isNull()
    ctrl.guardar_apariencia("", "", None)                 # volver a Italos
    aplicar_desde_bd(db, qapp)
    assert tema.es_defecto()


def test_login_y_ventana_usan_el_tema_del_restaurante(db, esc, sin_dialogos, tmp_path):
    from app.controllers.auth_controller import AuthController
    from app.controllers.restaurante_controller import RestauranteController
    from app.database import config
    from app.database.connection import DatabaseManager
    from app.views.login_window import LoginWindow
    from app.views.main_window import MainWindow

    otra = str(tmp_path / "otra.db")                    # otro restaurante, sin personalizar
    DatabaseManager(otra).conn.close()
    config.agregar_reciente(otra, "Otro")
    RestauranteController(db).guardar_apariencia("#2e7d32", "#f9a825", None)
    login = LoginWindow(AuthController(db))
    assert tema.color("primario") == "#2e7d32" and login.img_label._border_color.name() == "#2e7d32"
    auth = AuthController(db)
    assert auth.login("admin", "admin123")
    win = MainWindow(db, auth)
    try:
        assert "#2e7d32" in win.btn_toggle_sidebar.styleSheet()
    finally:
        win.close()
    # Al elegir en el login el otro restaurante (sin personalizar) vuelve el rojo Italos
    login._elegir_restaurante(login.cmb_restaurante.findText("Otro"))
    assert tema.es_defecto()


def test_iconos_de_italos_generados():
    raiz = os.path.join(os.path.dirname(__file__), "..", "..")
    from PIL import Image

    ico = Image.open(os.path.join(raiz, "assets", "icons", "app.ico"))
    assert (256, 256) in ico.info["sizes"] and (16, 16) in ico.info["sizes"]
    assert os.path.exists(os.path.join(raiz, "assets", "icons", "app.icns"))


def test_accesos_directos(tmp_path, qapp):
    from app.utils import accesos_directos as ad
    from app.utils.apariencia import preparar_icono

    escritorio = tmp_path / "Desktop"
    inicio = tmp_path / "Start" / "Restaurante Manager Italos"
    for carpeta in (escritorio, inicio):
        carpeta.mkdir(parents=True)
    for ruta in (escritorio / "Restaurante Manager Italos.lnk", inicio / "Restaurante Manager Italos.lnk",
                 inicio / "Desinstalar Restaurante Manager Italos.lnk", escritorio / "Otro programa.lnk"):
        ruta.write_bytes(b"")
    encontrados = ad.buscar_accesos([str(escritorio), str(tmp_path / "Start")])
    assert sorted(os.path.basename(p) for p in encontrados) == ["Restaurante Manager Italos.lnk"] * 2

    raiz = os.path.join(os.path.dirname(__file__), "..", "..")
    ico = ad.guardar_ico(preparar_icono(os.path.join(raiz, "assets", "imgs", "restaurant.png")), str(tmp_path))
    from PIL import Image
    assert (256, 256) in Image.open(ico).info["sizes"]

    llamadas = []

    class _R:
        returncode, stderr = 0, ""

    def falso(cmd, **_k):
        llamadas.append(cmd)
        return _R()

    hechos, errores = ad.aplicar_icono(ico, encontrados, ejecutar=falso)
    if sys.platform == "win32":
        assert len(hechos) == 2 and not errores
        script = llamadas[0][-1]
        assert "CreateShortcut" in script and "icono_restaurante.ico,0" in script
        hechos, _ = ad.aplicar_icono(None, encontrados[:1], ejecutar=falso)   # volver al ícono de Italos
        assert "$s.TargetPath + ',0'" in llamadas[-2][-1] or "$s.TargetPath + ',0'" in llamadas[-1][-1]
    else:
        assert hechos == [] and errores
