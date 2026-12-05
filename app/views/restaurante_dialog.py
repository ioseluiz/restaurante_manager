"""Datos del restaurante (nombre, sucursal de esta instalación, logo, RUC...) y asistente de primer arranque."""

from PyQt5.QtCore import QBuffer, QByteArray, QIODevice, Qt
from PyQt5.QtGui import QImage, QPixmap
from PyQt5.QtWidgets import (
    QColorDialog, QComboBox, QDialog, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
    QMessageBox, QPushButton, QVBoxLayout,
)

from app.utils import tema
from app.utils.plataforma import ES_WINDOWS

from app.controllers.restaurante_controller import RestauranteController
from app.utils.button_icons import ruta_recurso

LOGO_POR_DEFECTO = "assets/imgs/italos_horizontal_transparente.png"
LOGO_MAX_W, LOGO_MAX_H = 336, 92  # el doble del tamaño en el menú lateral (168×46), para pantallas HiDPI


def preparar_logo(ruta):
    """Lee una imagen, la reduce a LOGO_MAX_W×LOGO_MAX_H como máximo y la devuelve como bytes PNG."""
    img = QImage(ruta)
    if img.isNull():
        raise ValueError("No se pudo leer la imagen. Use un archivo PNG, JPG o BMP.")
    if img.width() > LOGO_MAX_W or img.height() > LOGO_MAX_H:
        img = img.scaled(LOGO_MAX_W, LOGO_MAX_H, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    datos = QByteArray()
    buf = QBuffer(datos)
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "PNG")
    buf.close()
    return bytes(datos)


def pixmap_logo(datos, ancho, alto):
    """Pixmap del logo propio (bytes) o, si no hay, el de Italos, escalado a ancho×alto."""
    px = QPixmap()
    if not (datos and px.loadFromData(datos)):
        px = QPixmap(ruta_recurso(LOGO_POR_DEFECTO))
    if not px.isNull():
        px = px.scaled(ancho, alto, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    return px


class RestauranteDialog(QDialog):
    """Edita la identidad del restaurante. En el primer arranque se presenta como asistente («Más tarde»)."""

    def __init__(self, db, parent=None, primer_arranque=False):
        super().__init__(parent)
        self.db = db
        self.ctrl = RestauranteController(db)
        self._logo = None
        self.setWindowTitle("Configurar este restaurante" if primer_arranque else "Datos del restaurante")
        self.setMinimumWidth(460)
        self._build(primer_arranque)
        self._cargar()

    def _build(self, primer_arranque):
        lay = QVBoxLayout(self)
        if primer_arranque:
            intro = QLabel(
                "<b>Bienvenido.</b> Indique qué restaurante y qué sucursal usa esta instalación. El nombre se "
                "muestra en la ventana, el inicio de sesión y los reportes, para saber siempre qué restaurante "
                "está viendo. Puede cambiarlo después en <i>Sucursales → Datos del restaurante</i>.")
            intro.setWordWrap(True)
            lay.addWidget(intro)

        form = QFormLayout()
        self.txt_nombre = QLineEdit()
        self.txt_nombre.setPlaceholderText("Ej.: Italos, Pizzería Roma…")
        self.cmb_sucursal = QComboBox()
        self.cmb_sucursal.setEditable(True)
        self.cmb_sucursal.setToolTip("Elija una sucursal registrada o escriba una nueva. Queda marcada como la "
                                     "sucursal de ESTA instalación.")
        self.txt_ruc = QLineEdit()
        self.txt_direccion = QLineEdit()
        self.txt_telefono = QLineEdit()
        form.addRow("Nombre del restaurante:", self.txt_nombre)
        form.addRow("Sucursal de esta instalación:", self.cmb_sucursal)
        form.addRow("RUC (opcional):", self.txt_ruc)
        form.addRow("Dirección (opcional):", self.txt_direccion)
        form.addRow("Teléfono (opcional):", self.txt_telefono)

        self.lbl_logo = QLabel()
        self.lbl_logo.setFixedSize(176, 54)
        self.lbl_logo.setAlignment(Qt.AlignCenter)
        self.lbl_logo.setStyleSheet("border: 1px dashed #ccc; background: white;")
        btn_cargar = QPushButton("Cargar logo…")
        btn_cargar.clicked.connect(self._elegir_logo)
        self.btn_quitar = QPushButton("Usar el de Italos")
        self.btn_quitar.setToolTip("Quita el logo propio y vuelve al logo de Italos")
        self.btn_quitar.clicked.connect(self._quitar_logo)
        fila_logo = QHBoxLayout()
        fila_logo.addWidget(self.lbl_logo)
        col = QVBoxLayout()
        col.addWidget(btn_cargar)
        col.addWidget(self.btn_quitar)
        fila_logo.addLayout(col)
        fila_logo.addStretch()
        form.addRow("Logo:", fila_logo)
        lay.addLayout(form)

        # --- Apariencia: tema de colores e ícono de la aplicación ---
        grupo = QGroupBox("Apariencia de la aplicación")
        fa = QFormLayout(grupo)
        self.cmb_tema = QComboBox()
        for nombre, (pri, acc) in tema.TEMAS.items():
            self.cmb_tema.addItem(nombre, (pri, acc))
        self.cmb_tema.addItem("Personalizado", None)
        self.cmb_tema.activated.connect(self._elegir_tema)
        fa.addRow("Tema:", self.cmb_tema)
        fila_colores = QHBoxLayout()
        self.btn_principal = QPushButton()
        self.btn_acento = QPushButton()
        for b, clave, texto in ((self.btn_principal, "principal", "Color principal"),
                                (self.btn_acento, "acento", "Color de acento")):
            b.setProperty("skip-auto-icon", True)
            b.setProperty("tema_excluir", True)  # muestra el color tal cual, sin traducirlo al tema activo
            b.setToolTip(f"{texto}: clic para elegir")
            b.setFixedHeight(30)
            b.clicked.connect(lambda _=False, c=clave: self._elegir_color(c))
            fila_colores.addWidget(QLabel(texto + ":"))
            fila_colores.addWidget(b)
        fila_colores.addStretch()
        fa.addRow(fila_colores)
        self.lbl_muestra = QLabel()
        self.lbl_muestra.setFixedHeight(34)
        fa.addRow("Vista previa:", self.lbl_muestra)

        fila_icono = QHBoxLayout()
        self.lbl_icono = QLabel()
        self.lbl_icono.setFixedSize(56, 56)
        self.lbl_icono.setAlignment(Qt.AlignCenter)
        self.lbl_icono.setStyleSheet("border: 1px dashed #ccc; background: white;")
        fila_icono.addWidget(self.lbl_icono)
        col_i = QVBoxLayout()
        b_ic = QPushButton("Cargar ícono…")
        b_ic.setToolTip("Imagen cuadrada (PNG con fondo transparente, ICO o JPG). Se usa en la ventana, la barra de "
                        "tareas y el inicio de sesión de este restaurante.")
        b_ic.clicked.connect(self._elegir_icono)
        self.btn_icono_defecto = QPushButton("Usar el de Italos")
        self.btn_icono_defecto.clicked.connect(self._quitar_icono)
        col_i.addWidget(b_ic)
        col_i.addWidget(self.btn_icono_defecto)
        fila_icono.addLayout(col_i)
        self.btn_accesos = QPushButton("Aplicar a accesos directos…")
        self.btn_accesos.setToolTip("Windows: hace que los accesos directos del escritorio y del menú Inicio usen "
                                    "este ícono (o vuelvan al de Italos)")
        self.btn_accesos.setVisible(ES_WINDOWS)
        self.btn_accesos.clicked.connect(self._aplicar_accesos)
        fila_icono.addWidget(self.btn_accesos, 0, Qt.AlignBottom)
        fila_icono.addStretch()
        fa.addRow("Ícono:", fila_icono)
        lay.addWidget(grupo)

        botones = QHBoxLayout()
        botones.addStretch()
        btn_guardar = QPushButton("Guardar")
        btn_guardar.setProperty("class", "btn-success")
        btn_guardar.clicked.connect(self.guardar)
        btn_cancelar = QPushButton("Más tarde" if primer_arranque else "Cancelar")
        btn_cancelar.clicked.connect(self.reject)
        botones.addWidget(btn_guardar)
        botones.addWidget(btn_cancelar)
        lay.addLayout(botones)

    def _cargar(self):
        ident = self.ctrl.identidad()
        self.txt_nombre.setText(ident["nombre"] if ident["configurado"] else "")
        nombres = [r[0] for r in self.db.fetch_all("SELECT nombre FROM sucursales ORDER BY nombre")]
        self.cmb_sucursal.addItems(nombres)
        self.cmb_sucursal.setCurrentText(ident["sucursal"])
        self.txt_ruc.setText(ident["ruc"])
        self.txt_direccion.setText(ident["direccion"])
        self.txt_telefono.setText(ident["telefono"])
        self._logo = ident["logo"]
        self._refrescar_logo()
        self._principal = ident.get("color_primario") or tema.PRINCIPAL_DEFECTO
        self._acento = ident.get("color_acento") or tema.ACENTO_DEFECTO
        self._icono = ident.get("icono")
        self._refrescar_apariencia()

    def _refrescar_logo(self):
        self.lbl_logo.setPixmap(pixmap_logo(self._logo, 168, 46))
        self.btn_quitar.setEnabled(self._logo is not None)

    # --- apariencia ---------------------------------------------------------
    def _refrescar_apariencia(self):
        pal = tema.paleta(self._principal, self._acento)
        for b, c in ((self.btn_principal, self._principal), (self.btn_acento, self._acento)):
            b.setText(c.upper())
            texto = "#ffffff" if sum(tema._rgb(c)) < 400 else "#2c3e50"
            # colores elegidos por el usuario: se marcan para que el tema activo no los traduzca
            b.setStyleSheet(f"QPushButton {{ background: {c}; color: {texto}; border: 1px solid #999; "
                            f"border-radius: 4px; padding: 2px 12px; }}")
        self.lbl_muestra.setText(
            f"<span style='background:{pal['primario']}; color:white; padding:4px 10px;'>&nbsp;Botón&nbsp;</span>"
            f"&nbsp;<span style='background:{pal['suave_2']}; color:{pal['primario']}; padding:4px 10px;'>"
            f"&nbsp;Menú seleccionado&nbsp;</span>&nbsp;"
            f"<span style='background:{pal['acento']}; color:white; padding:4px 10px;'>&nbsp;Acento&nbsp;</span>")
        idx = next((i for i in range(self.cmb_tema.count() - 1)
                    if self.cmb_tema.itemData(i) == (self._principal.lower(), self._acento.lower())),
                   self.cmb_tema.count() - 1)
        self.cmb_tema.setCurrentIndex(idx)
        from app.utils.apariencia import icono_app

        self.lbl_icono.setPixmap(icono_app(self._icono).pixmap(48, 48))
        self.btn_icono_defecto.setEnabled(self._icono is not None)

    def _elegir_tema(self, indice):
        datos = self.cmb_tema.itemData(indice)
        if datos:
            self._principal, self._acento = datos
        self._refrescar_apariencia()

    def _elegir_color(self, cual):
        from PyQt5.QtGui import QColor

        actual = self._principal if cual == "principal" else self._acento
        c = QColorDialog.getColor(QColor(actual), self, "Color principal" if cual == "principal" else "Color de acento")
        if not c.isValid():
            return
        if cual == "principal":
            self._principal = c.name()
        else:
            self._acento = c.name()
        self._refrescar_apariencia()

    def _elegir_icono(self):
        from app.utils.apariencia import preparar_icono

        ruta, _ = QFileDialog.getOpenFileName(self, "Elegir ícono", "", "Imágenes (*.png *.ico *.jpg *.jpeg *.bmp)")
        if not ruta:
            return
        try:
            self._icono = preparar_icono(ruta)
        except ValueError as e:
            QMessageBox.warning(self, "Ícono", str(e))
            return
        self._refrescar_apariencia()

    def _quitar_icono(self):
        self._icono = None
        self._refrescar_apariencia()

    def _aplicar_accesos(self):
        from app.utils import accesos_directos

        ruta = accesos_directos.guardar_ico(self._icono) if self._icono else None
        hechos, errores = accesos_directos.aplicar_icono(ruta)
        texto = (f"Accesos directos actualizados: {len(hechos)}" if hechos else "No se actualizó ningún acceso directo.")
        if errores:
            texto += "\n\n" + "\n".join(errores[:10])
        if hechos:
            texto += ("\n\nSi el escritorio no lo muestra de inmediato, puede tardar unos segundos. Los accesos de "
                      "«todos los usuarios» pueden necesitar abrir la app como administrador.")
        QMessageBox.information(self, "Accesos directos", texto)

    def _elegir_logo(self):
        ruta, _ = QFileDialog.getOpenFileName(self, "Elegir logo", "", "Imágenes (*.png *.jpg *.jpeg *.bmp)")
        if not ruta:
            return
        try:
            self._logo = preparar_logo(ruta)
        except ValueError as e:
            QMessageBox.warning(self, "Logo", str(e))
            return
        self._refrescar_logo()

    def _quitar_logo(self):
        self._logo = None
        self._refrescar_logo()

    def guardar(self):
        try:
            self.ctrl.guardar(self.txt_nombre.text(), self.txt_ruc.text(), self.txt_direccion.text(),
                              self.txt_telefono.text(), sucursal=self.cmb_sucursal.currentText())
        except ValueError as e:
            QMessageBox.warning(self, "Datos del restaurante", str(e))
            return
        self.ctrl.guardar_logo(self._logo)
        principal = "" if self._principal.lower() == tema.PRINCIPAL_DEFECTO else self._principal
        acento = "" if self._acento.lower() == tema.ACENTO_DEFECTO else self._acento
        self.ctrl.guardar_apariencia(principal, acento, self._icono)
        self.accept()


def asistente_si_falta(db, rol, parent=None):
    """Abre el asistente si esta base aún no tiene nombre de restaurante y quien entra es administrador.

    Devuelve True si se guardaron datos."""
    if rol != "admin" or RestauranteController(db).identidad()["configurado"]:
        return False
    return RestauranteDialog(db, parent, primer_arranque=True).exec_() == QDialog.Accepted
