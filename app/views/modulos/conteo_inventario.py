import contextlib
import os
import sys

from PyQt5.QtCore import Qt, QDate
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.controllers.codigos_controller import CodigosController
from app.reports.conteo_excel import generar_excel_conteo
from app.controllers.restaurante_controller import RestauranteController
from app.utils.plataforma import abrir_archivo


# ── helpers ───────────────────────────────────────────────────────────────────

def _badge(text, bg, fg="#ffffff"):
    lbl = QLabel(text)
    lbl.setAlignment(Qt.AlignCenter)
    lbl.setFixedWidth(90)
    lbl.setStyleSheet(
        f"background-color:{bg}; color:{fg}; border-radius:4px;"
        f"padding:2px 6px; font-size:11px; font-weight:bold;"
    )
    return lbl


_ESTADO_STYLE = {
    "BORRADOR":   ("#9e9e9e", "#ffffff"),
    "EN_PROCESO": ("#d0741d", "#ffffff"),
    "CERRADO":    ("#2e7d32", "#ffffff"),
}


@contextlib.contextmanager
def _cursor_espera():
    """Cursor de espera mientras se procesan muchas filas."""
    QApplication.setOverrideCursor(Qt.WaitCursor)
    try:
        yield
    finally:
        QApplication.restoreOverrideCursor()


def guardar_costo_conteo(db, conteo_id):
    """Guarda el costo de cada insumo al cerrar el conteo: el Cierre de mes valora el inventario con él."""
    db.execute_query(
        "UPDATE detalle_conteo_inventario SET costo_unitario = "
        "(SELECT costo_unitario FROM insumos i WHERE i.id = detalle_conteo_inventario.insumo_id) "
        "WHERE conteo_id = ?", (conteo_id,))


def _registrar_ajuste_kardex(db, insumo_id, diferencia, conteo_id, motivo):
    row = db.fetch_one("SELECT stock_actual FROM insumos WHERE id = ?", (insumo_id,))
    stock_anterior = row[0] if row and row[0] is not None else 0.0
    stock_nuevo = round(stock_anterior + diferencia, 4)
    db.execute_query("UPDATE insumos SET stock_actual = ? WHERE id = ?", (stock_nuevo, insumo_id))
    obs = f"Ajuste de inventario (Conteo #{conteo_id})"
    if motivo:
        obs += f" — {motivo}"
    db.execute_query(
        """INSERT INTO movimientos_inventario
           (insumo_id, tipo_movimiento, cantidad, stock_anterior, stock_nuevo, referencia_id, observacion)
           VALUES (?, 'AJUSTE_INVENTARIO', ?, ?, ?, ?, ?)""",
        (insumo_id, diferencia, stock_anterior, stock_nuevo, conteo_id, obs),
    )


def _open_file(path):
    try:
        abrir_archivo(path)
    except Exception:
        pass


def _resolver_cat_nombre(db, categoria_id, categorias_ids, max_names=3):
    """Return display string for category selection stored in a session."""
    if categorias_ids:
        ids = [int(x) for x in categorias_ids.split(",") if x.strip()]
        if ids:
            names = db.fetch_all(
                f"SELECT nombre FROM categorias_insumos WHERE id IN ({','.join('?' * len(ids))}) ORDER BY nombre",
                tuple(ids),
            )
            names_list = [n[0] for n in names]
            if len(names_list) <= max_names:
                return ", ".join(names_list)
            return f"{len(names_list)} categorías"
    if categoria_id:
        r = db.fetch_one("SELECT nombre FROM categorias_insumos WHERE id = ?", (categoria_id,))
        if r:
            return r[0]
    return "Todas las categorías"


# ── NuevoConteoDialog ─────────────────────────────────────────────────────────

class NuevoConteoDialog(QDialog):
    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        self.setWindowTitle("Nuevo Conteo de Inventario")
        self.setMinimumSize(460, 440)
        self._build_ui()
        self._load_categorias()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        title = QLabel("Crear Sesión de Conteo")
        title.setStyleSheet("font-size:15px; font-weight:bold; color:#a20f22;")
        layout.addWidget(title)

        form = QFormLayout()
        form.setSpacing(10)

        self.date_edit = QDateEdit(QDate.currentDate())
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat("dd/MM/yyyy")
        form.addRow("Fecha:", self.date_edit)

        self.txt_desc = QLineEdit()
        self.txt_desc.setPlaceholderText("Descripción opcional del conteo")
        form.addRow("Descripción:", self.txt_desc)

        layout.addLayout(form)

        lbl_cat = QLabel("Categorías a incluir:")
        lbl_cat.setStyleSheet("font-weight:bold; margin-top:4px;")
        layout.addWidget(lbl_cat)

        self.lst_categorias = QListWidget()
        self.lst_categorias.setMaximumHeight(190)
        self.lst_categorias.setSelectionMode(QListWidget.NoSelection)
        self.lst_categorias.itemChanged.connect(self._on_item_changed)
        layout.addWidget(self.lst_categorias)

        self.lbl_preview = QLabel("0 insumos incluidos")
        self.lbl_preview.setStyleSheet("color:#666666; font-size:11px;")
        layout.addWidget(self.lbl_preview)

        sep = QFrame()
        sep.setFrameShape(QFrame.HLine)
        sep.setStyleSheet("color:#dddddd;")
        layout.addWidget(sep)

        btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btns.button(QDialogButtonBox.Ok).setText("Crear y Generar Excel")
        btns.accepted.connect(self._crear)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)

    def _load_categorias(self):
        self.lst_categorias.blockSignals(True)
        self.lst_categorias.clear()

        item_todas = QListWidgetItem("Todas las categorías")
        item_todas.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
        item_todas.setCheckState(Qt.Checked)
        item_todas.setData(Qt.UserRole, None)
        f = item_todas.font()
        f.setBold(True)
        item_todas.setFont(f)
        self.lst_categorias.addItem(item_todas)

        rows = self.db.fetch_all("SELECT id, nombre FROM categorias_insumos ORDER BY nombre")
        for row in rows:
            item = QListWidgetItem(row[1])
            item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked)
            item.setData(Qt.UserRole, row[0])
            self.lst_categorias.addItem(item)

        self.lst_categorias.blockSignals(False)
        self._actualizar_preview()

    def _on_item_changed(self, item):
        self.lst_categorias.blockSignals(True)
        all_item = self.lst_categorias.item(0)
        if item is all_item:
            state = item.checkState()
            for i in range(1, self.lst_categorias.count()):
                self.lst_categorias.item(i).setCheckState(state)
        else:
            all_checked = all(
                self.lst_categorias.item(i).checkState() == Qt.Checked
                for i in range(1, self.lst_categorias.count())
            )
            all_item.setCheckState(Qt.Checked if all_checked else Qt.Unchecked)
        self.lst_categorias.blockSignals(False)
        self._actualizar_preview()

    def _get_selected_ids(self):
        return [
            self.lst_categorias.item(i).data(Qt.UserRole)
            for i in range(1, self.lst_categorias.count())
            if self.lst_categorias.item(i).checkState() == Qt.Checked
        ]

    def _actualizar_preview(self):
        all_item = self.lst_categorias.item(0)
        if not all_item:
            return
        if all_item.checkState() == Qt.Checked:
            count = self.db.fetch_one("SELECT COUNT(*) FROM insumos")
            n = count[0] if count else 0
            self.lbl_preview.setText(f"Todas las categorías · {n} insumos incluidos")
        else:
            ids = self._get_selected_ids()
            if not ids:
                self.lbl_preview.setText("Sin categorías seleccionadas")
                return
            placeholders = ",".join("?" * len(ids))
            count = self.db.fetch_one(
                f"SELECT COUNT(*) FROM insumos WHERE categoria_id IN ({placeholders})",
                tuple(ids),
            )
            n = count[0] if count else 0
            cat_label = "1 categoría" if len(ids) == 1 else f"{len(ids)} categorías"
            self.lbl_preview.setText(f"{cat_label} · {n} insumos incluidos")

    def _crear(self):
        all_item = self.lst_categorias.item(0)
        is_todas = all_item and all_item.checkState() == Qt.Checked

        fecha = self.date_edit.date().toString("yyyy-MM-dd")
        desc  = self.txt_desc.text().strip() or None

        if is_todas:
            categorias_ids_str = None
            cat_nombre = "Todas las categorías"
        else:
            cat_ids = self._get_selected_ids()
            if not cat_ids:
                QMessageBox.warning(self, "Aviso", "Seleccione al menos una categoría para el conteo.")
                return
            categorias_ids_str = ",".join(str(x) for x in cat_ids)
            names = [
                self.lst_categorias.item(i).text()
                for i in range(1, self.lst_categorias.count())
                if self.lst_categorias.item(i).checkState() == Qt.Checked
            ]
            cat_nombre = ", ".join(names) if len(names) <= 3 else f"{len(names)} categorías"

        with self.db.transaccion(), _cursor_espera():  # una sola confirmación (rápido en discos externos)
            self.db.execute_query(
                "INSERT INTO conteos_inventario (fecha, descripcion, categoria_id, categorias_ids, estado) VALUES (?,?,?,?,'EN_PROCESO')",
                (fecha, desc, None, categorias_ids_str),
            )
            conteo_id = self.db.fetch_one("SELECT last_insert_rowid()")[0]

            if is_todas:
                insumos = self.db.fetch_all(
                    """SELECT i.id, i.nombre, i.stock_actual, u.nombre, c.nombre
                       FROM insumos i
                       JOIN unidades_medida u ON u.id = i.unidad_base_id
                       LEFT JOIN categorias_insumos c ON c.id = i.categoria_id
                       ORDER BY c.nombre, i.nombre"""
                )
            else:
                placeholders = ",".join("?" * len(cat_ids))
                insumos = self.db.fetch_all(
                    f"""SELECT i.id, i.nombre, i.stock_actual, u.nombre, c.nombre
                       FROM insumos i
                       JOIN unidades_medida u ON u.id = i.unidad_base_id
                       LEFT JOIN categorias_insumos c ON c.id = i.categoria_id
                       WHERE i.categoria_id IN ({placeholders})
                       ORDER BY c.nombre, i.nombre""",
                    tuple(cat_ids),
                )

            filas_excel = []
            for idx, ins in enumerate(insumos, 1):
                insumo_id, nombre, stock, unidad, cat_n = ins
                self.db.execute_query(
                    """INSERT INTO detalle_conteo_inventario
                       (conteo_id, insumo_id, categoria_nombre, unidad_nombre, stock_teorico)
                       VALUES (?,?,?,?,?)""",
                    (conteo_id, insumo_id, cat_n or "", unidad or "", stock or 0.0),
                )
                presentaciones = self.db.fetch_all(
                    "SELECT nombre FROM presentaciones_compra WHERE insumo_id = ? ORDER BY nombre",
                    (insumo_id,),
                )
                filas_excel.append({
                    "numero": idx,
                    "nombre": nombre,
                    "unidad": unidad or "",
                    "presentaciones": [p[0] for p in presentaciones],
                    "insumo_id": insumo_id,
                })

        try:
            excel_path = generar_excel_conteo(conteo_id, fecha, desc, cat_nombre, filas_excel,
                                              restaurante=RestauranteController(self.db).encabezado_reporte())
            _open_file(excel_path)
            QMessageBox.information(
                self,
                "Excel Generado",
                f"El formato de conteo ha sido abierto.\n\nArchivo: {excel_path}\n\n"
                "Imprímalo o compártalo con el personal para realizar el conteo físico.\n"
                "Cuando tenga los resultados, abra la sesión para ingresar las cantidades.",
            )
        except Exception as e:
            QMessageBox.warning(self, "Error al generar Excel", f"No se pudo generar el archivo Excel:\n{e}")

        self.accept()


# ── ConteoActivoDialog ────────────────────────────────────────────────────────

class ConteoActivoDialog(QDialog):
    def __init__(self, db, conteo_id, parent=None):
        super().__init__(parent)
        self.db = db
        self.conteo_id = conteo_id
        self.codigos_ctrl = CodigosController(db)
        self._fila_por_insumo = {}
        self.setWindowTitle(f"Conteo Activo #{conteo_id}")
        self.setMinimumSize(960, 600)
        self._build_ui()
        self._cargar_datos()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(8)

        row = self.db.fetch_one(
            "SELECT fecha, descripcion FROM conteos_inventario WHERE id = ?",
            (self.conteo_id,),
        )
        if row:
            info = QLabel(f"Sesión #{self.conteo_id}  |  Fecha: {row[0]}  |  {row[1] or ''}")
            info.setStyleSheet("font-size:12px; color:#555555;")
            layout.addWidget(info)

        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, 1)

        # ── Tab 1: Ingreso de cantidades ──────────────────────────────────────
        tab1 = QWidget()
        t1_layout = QVBoxLayout(tab1)
        t1_layout.setContentsMargins(0, 8, 0, 0)

        lbl_hint = QLabel(
            "Seleccione la unidad de conteo por fila (unidad base o una presentación de compra). "
            "Ingrese la cantidad contada — la columna <b>Equiv. (base)</b> muestra la conversión en tiempo real."
        )
        lbl_hint.setWordWrap(True)
        lbl_hint.setStyleSheet("color:#666666; font-size:11px;")
        t1_layout.addWidget(lbl_hint)

        # ── Barra de escaneo (lector QR/código de barras USB) ─────────────────
        scan_row = QHBoxLayout()
        lbl_scan = QLabel("📷 Escanear:")
        lbl_scan.setStyleSheet("font-weight:bold; color:#a20f22;")
        self.txt_scan = QLineEdit()
        self.txt_scan.setPlaceholderText(
            "Coloque el cursor aquí y escanee el código del producto…"
        )
        self.txt_scan.returnPressed.connect(self._on_scan)
        scan_row.addWidget(lbl_scan)
        scan_row.addWidget(self.txt_scan, 1)
        btn_cargar_excel = QPushButton("Cargar Excel con cantidades…")
        btn_cargar_excel.setToolTip(
            "Carga el formato de esta sesión ya lleno (columnas «Contar en» y «Cant. Física»). Llena la tabla "
            "para revisarla; luego pulse «Guardar Cantidades».")
        btn_cargar_excel.clicked.connect(self._cargar_excel)
        scan_row.addWidget(btn_cargar_excel)
        t1_layout.addLayout(scan_row)

        self.tbl_ingreso = QTableWidget()
        self.tbl_ingreso.setColumnCount(7)
        self.tbl_ingreso.setHorizontalHeaderLabels(
            ["ID", "Categoría", "Insumo", "Teórico (base)", "Contar en", "Cantidad", "Equiv. (base)"]
        )
        self.tbl_ingreso.setColumnHidden(0, True)
        hdr = self.tbl_ingreso.horizontalHeader()
        hdr.setSectionResizeMode(2, QHeaderView.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(4, QHeaderView.Fixed)
        self.tbl_ingreso.setColumnWidth(4, 180)
        hdr.setSectionResizeMode(5, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(6, QHeaderView.ResizeToContents)
        self.tbl_ingreso.setSelectionBehavior(QTableWidget.SelectRows)
        self.tbl_ingreso.setAlternatingRowColors(True)
        self.tbl_ingreso.verticalHeader().setDefaultSectionSize(36)
        t1_layout.addWidget(self.tbl_ingreso, 1)

        btn_row = QHBoxLayout()
        btn_guardar = QPushButton("Guardar Cantidades")
        btn_guardar.setProperty("class", "btn-success")
        btn_guardar.clicked.connect(self._guardar_cantidades)
        btn_row.addStretch()
        btn_row.addWidget(btn_guardar)
        t1_layout.addLayout(btn_row)
        self.tabs.addTab(tab1, "1. Ingreso de Cantidades")

        # ── Tab 2: Revisión y aprobación ──────────────────────────────────────
        tab2 = QWidget()
        t2_layout = QVBoxLayout(tab2)
        t2_layout.setContentsMargins(0, 8, 0, 0)

        lbl_hint2 = QLabel(
            "Revise las diferencias línea por línea. Ingrese el motivo y marque como aprobado "
            "para incluir el ajuste al kardex. Solo las líneas aprobadas serán ajustadas."
        )
        lbl_hint2.setWordWrap(True)
        lbl_hint2.setStyleSheet("color:#666666; font-size:11px;")
        t2_layout.addWidget(lbl_hint2)

        self.tbl_revision = QTableWidget()
        self.tbl_revision.setColumnCount(8)
        self.tbl_revision.setHorizontalHeaderLabels(
            ["ID", "Insumo", "Unidad", "Teórico", "Contado", "Diferencia", "Motivo", "Aprobar"]
        )
        self.tbl_revision.setColumnHidden(0, True)
        hdr2 = self.tbl_revision.horizontalHeader()
        hdr2.setSectionResizeMode(1, QHeaderView.Stretch)
        hdr2.setSectionResizeMode(6, QHeaderView.Stretch)
        for col in [2, 3, 4, 5, 7]:
            hdr2.setSectionResizeMode(col, QHeaderView.ResizeToContents)
        self.tbl_revision.setSelectionBehavior(QTableWidget.SelectRows)
        self.tbl_revision.setAlternatingRowColors(True)
        t2_layout.addWidget(self.tbl_revision, 1)

        btn_row2 = QHBoxLayout()
        btn_aplicar = QPushButton("Aplicar Ajustes y Cerrar Sesión")
        btn_aplicar.setProperty("class", "btn-danger")
        btn_aplicar.clicked.connect(self._aplicar_y_cerrar)
        btn_row2.addStretch()
        btn_row2.addWidget(btn_aplicar)
        t2_layout.addLayout(btn_row2)
        self.tabs.addTab(tab2, "2. Revisión y Aprobación")

        # Footer
        footer = QHBoxLayout()
        btn_excel = QPushButton("Volver a Generar Excel")
        btn_excel.clicked.connect(self._generar_excel)
        footer.addWidget(btn_excel)
        footer.addStretch()
        layout.addLayout(footer)

    def _cargar_datos(self):
        filas = self.db.fetch_all(
            """SELECT id, categoria_nombre, insumo_id, unidad_nombre, stock_teorico, cantidad_contada
               FROM detalle_conteo_inventario WHERE conteo_id = ?
               ORDER BY categoria_nombre, id""",
            (self.conteo_id,),
        )

        self.tbl_ingreso.setRowCount(len(filas))
        self._fila_por_insumo = {}
        for r, fila in enumerate(filas):
            det_id, cat, insumo_id, unidad, teorico, contada = fila
            nombre_row = self.db.fetch_one("SELECT nombre FROM insumos WHERE id = ?", (insumo_id,))
            nombre = nombre_row[0] if nombre_row else str(insumo_id)
            self._fila_por_insumo[insumo_id] = r

            self.tbl_ingreso.setItem(r, 0, QTableWidgetItem(str(det_id)))

            cat_item = QTableWidgetItem(cat or "")
            cat_item.setFlags(cat_item.flags() & ~Qt.ItemIsEditable)
            self.tbl_ingreso.setItem(r, 1, cat_item)

            nombre_item = QTableWidgetItem(nombre)
            nombre_item.setFlags(nombre_item.flags() & ~Qt.ItemIsEditable)
            self.tbl_ingreso.setItem(r, 2, nombre_item)

            teorico_item = QTableWidgetItem(f"{teorico:.4f} {unidad}")
            teorico_item.setFlags(teorico_item.flags() & ~Qt.ItemIsEditable)
            teorico_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.tbl_ingreso.setItem(r, 3, teorico_item)

            cmb = QComboBox()
            cmb.addItem(unidad or "unidad", 1.0)
            # presentacion_id de la unidad base = None (rol UserRole+1)
            cmb.setItemData(0, None, Qt.UserRole + 1)
            presentaciones = self.db.fetch_all(
                "SELECT id, nombre, cantidad_contenido FROM presentaciones_compra WHERE insumo_id = ? ORDER BY nombre",
                (insumo_id,),
            )
            for p in presentaciones:
                p_id = p[0]
                factor = float(p[2]) if p[2] else 1.0
                cmb.addItem(f"{p[1]}  (×{factor:g})", factor)
                cmb.setItemData(cmb.count() - 1, p_id, Qt.UserRole + 1)
            self.tbl_ingreso.setCellWidget(r, 4, cmb)

            spin = QDoubleSpinBox()
            spin.setRange(0, 9999999)
            spin.setDecimals(4)
            spin.setValue(contada if contada is not None else 0.0)
            self.tbl_ingreso.setCellWidget(r, 5, spin)

            equiv_val = contada if contada is not None else 0.0
            lbl_equiv = QLabel(f"= {equiv_val:.4f} {unidad}")
            lbl_equiv.setAlignment(Qt.AlignCenter)
            lbl_equiv.setStyleSheet(
                "color:#2c3e50; font-size:11px; padding:0 4px;"
                "background-color:#f0fff4; border-radius:3px;"
            )
            self.tbl_ingreso.setCellWidget(r, 6, lbl_equiv)

            cmb.currentIndexChanged.connect(
                lambda _, row=r, u=unidad: self._actualizar_equivalente(row, u)
            )
            spin.valueChanged.connect(
                lambda _, row=r, u=unidad: self._actualizar_equivalente(row, u)
            )

        self._cargar_revision()

    def _actualizar_equivalente(self, r, unidad):
        cmb  = self.tbl_ingreso.cellWidget(r, 4)
        spin = self.tbl_ingreso.cellWidget(r, 5)
        lbl  = self.tbl_ingreso.cellWidget(r, 6)
        if not (cmb and spin and lbl):
            return
        factor = cmb.currentData() or 1.0
        equiv  = round(spin.value() * factor, 4)
        lbl.setText(f"= {equiv:.4f} {unidad}")

    def _on_scan(self):
        """Resuelve el código escaneado, ubica la fila y suma la cantidad pesada."""
        codigo = self.txt_scan.text().strip()
        self.txt_scan.clear()
        if not codigo:
            return

        info = self.codigos_ctrl.resolver_codigo(codigo)
        if not info:
            QMessageBox.warning(
                self, "Código no registrado",
                f"El código '{codigo}' no está asignado a ningún insumo.\n\n"
                "Regístrelo en el módulo «Etiquetas / Códigos».",
            )
            self.txt_scan.setFocus()
            return

        insumo_id = info["insumo_id"]
        if insumo_id not in self._fila_por_insumo:
            QMessageBox.information(
                self, "Fuera de esta sesión",
                f"'{info['nombre']}' no forma parte de las categorías de este conteo.",
            )
            self.txt_scan.setFocus()
            return

        r = self._fila_por_insumo[insumo_id]
        self.tbl_ingreso.selectRow(r)
        self.tbl_ingreso.scrollToItem(self.tbl_ingreso.item(r, 2))

        cmb  = self.tbl_ingreso.cellWidget(r, 4)
        spin = self.tbl_ingreso.cellWidget(r, 5)

        # Si el código apunta a una presentación, seleccionarla en el combo
        if cmb and info.get("presentacion_id"):
            for i in range(cmb.count()):
                if cmb.itemData(i, Qt.UserRole + 1) == info["presentacion_id"]:
                    cmb.setCurrentIndex(i)
                    break

        unidad_txt = cmb.currentText() if cmb else "unidad"
        valor, ok = QInputDialog.getDouble(
            self,
            "Cantidad contada",
            f"{info['nombre']}\nIngrese la cantidad pesada/contada en «{unidad_txt}»:",
            0.0, 0.0, 9999999.0, 4,
        )
        if ok and spin:
            spin.setValue(spin.value() + valor)

        self.txt_scan.setFocus()

    def _cargar_revision(self):
        filas = self.db.fetch_all(
            """SELECT d.id, i.nombre, d.unidad_nombre, d.stock_teorico,
                      d.cantidad_contada, d.diferencia, d.motivo_ajuste, d.aprobado
               FROM detalle_conteo_inventario d
               JOIN insumos i ON i.id = d.insumo_id
               WHERE d.conteo_id = ? AND d.cantidad_contada IS NOT NULL
               ORDER BY i.nombre""",
            (self.conteo_id,),
        )
        self.tbl_revision.setRowCount(len(filas))
        for r, fila in enumerate(filas):
            det_id, nombre, unidad, teorico, contada, dif, motivo, aprobado = fila
            self.tbl_revision.setItem(r, 0, QTableWidgetItem(str(det_id)))
            self.tbl_revision.setItem(r, 1, QTableWidgetItem(nombre))
            self.tbl_revision.setItem(r, 2, QTableWidgetItem(unidad or ""))

            for col, val in [(3, teorico), (4, contada)]:
                item = QTableWidgetItem(f"{val:.4f}" if val is not None else "—")
                item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.tbl_revision.setItem(r, col, item)

            dif_val  = dif if dif is not None else 0.0
            dif_item = QTableWidgetItem(f"{dif_val:+.4f}")
            dif_item.setFlags(dif_item.flags() & ~Qt.ItemIsEditable)
            dif_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            if dif_val < 0:
                dif_item.setForeground(QColor("#a20f22"))
            elif dif_val > 0:
                dif_item.setForeground(QColor("#2e7d32"))
            self.tbl_revision.setItem(r, 5, dif_item)

            motivo_edit = QLineEdit(motivo or "")
            motivo_edit.setPlaceholderText("Ingrese motivo del ajuste…")
            self.tbl_revision.setCellWidget(r, 6, motivo_edit)

            chk = QCheckBox()
            chk.setChecked(bool(aprobado))
            chk_widget = QWidget()
            chk_layout = QHBoxLayout(chk_widget)
            chk_layout.addWidget(chk)
            chk_layout.setAlignment(Qt.AlignCenter)
            chk_layout.setContentsMargins(0, 0, 0, 0)
            self.tbl_revision.setCellWidget(r, 7, chk_widget)

    # ── Carga desde el Excel lleno ────────────────────────────────────────────
    def _cargar_excel(self):
        from PyQt5.QtWidgets import QFileDialog

        from app.reports.conteo_excel import leer_excel_conteo

        ruta, _ = QFileDialog.getOpenFileName(self, "Excel de la toma de inventario (lleno)", "",
                                              "Excel (*.xlsx *.xlsm)")
        if not ruta:
            return
        try:
            datos = leer_excel_conteo(ruta)
        except Exception as e:
            QMessageBox.warning(self, "Cargar Excel", f"No se pudo leer el archivo:\n{e}")
            return
        res = self.aplicar_cantidades(datos)
        if res.get("rechazado"):
            QMessageBox.warning(self, "Cargar Excel", res["rechazado"])
            return
        texto = (f"Cantidades cargadas: {res['cargadas']}\nFilas vacías (sin contar): {res['vacias']}\n")
        if res["avisos"]:
            texto += "\n" + "\n".join(res["avisos"]) + "\n"
        if res["problemas"]:
            texto += f"\nNo se cargaron {len(res['problemas'])} fila(s):\n" + "\n".join(
                f"• {p}" for p in res["problemas"][:25])
            if len(res["problemas"]) > 25:
                texto += f"\n… y {len(res['problemas']) - 25} más"
        texto += "\n\nRevise la tabla (las filas cargadas quedan resaltadas) y pulse «Guardar Cantidades»."
        QMessageBox.information(self, "Excel cargado", texto)

    def aplicar_cantidades(self, datos):
        """Pone en la tabla de ingreso lo leído del Excel. No guarda: el usuario revisa y pulsa Guardar.

        datos: resultado de leer_excel_conteo. Devuelve {cargadas, vacias, problemas, avisos, rechazado}.
        """
        from app.utils.importar_costeo_excel import norm

        res = {"cargadas": 0, "vacias": datos.get("vacias", 0), "problemas": [], "avisos": [], "rechazado": None}
        archivo_id = datos.get("conteo_id")
        if archivo_id is not None and int(archivo_id) != int(self.conteo_id):
            res["rechazado"] = (f"Este Excel es de la sesión #{archivo_id} y está abierta la sesión #{self.conteo_id}. "
                                "Abra la sesión correcta o genere el formato de esta sesión.")
            return res
        if archivo_id is None:
            res["avisos"].append("El archivo es de un formato anterior (sin identificación): los insumos se "
                                 "buscaron por nombre.")
        por_nombre = {norm(self.tbl_ingreso.item(r, 2).text()): r for r in range(self.tbl_ingreso.rowCount())}
        resaltado = QColor("#fff3c4")
        for ln in datos.get("lineas", []):
            ref = f"Fila {ln['fila']} «{ln['nombre']}»"
            if ln.get("error"):
                res["problemas"].append(f"{ref}: {ln['error']}")
                continue
            r = self._fila_por_insumo.get(ln["insumo_id"]) if ln.get("insumo_id") is not None else \
                por_nombre.get(norm(ln["nombre"]))
            if r is None:
                res["problemas"].append(f"{ref}: el insumo no forma parte de esta sesión")
                continue
            cmb = self.tbl_ingreso.cellWidget(r, 4)
            spin = self.tbl_ingreso.cellWidget(r, 5)
            idx = 0
            unidad = norm(ln.get("unidad"))
            if unidad:
                idx = next((i for i in range(cmb.count())
                            if norm(cmb.itemText(i).split("  (×")[0]) == unidad), -1)
                if idx < 0:
                    opciones = ", ".join(cmb.itemText(i).split("  (×")[0] for i in range(cmb.count()))
                    res["problemas"].append(f"{ref}: unidad «{ln['unidad']}» no reconocida (use: {opciones})")
                    continue
            cmb.setCurrentIndex(idx)
            spin.setValue(ln["cantidad"])
            for c in (1, 2, 3):
                item = self.tbl_ingreso.item(r, c)
                if item:
                    item.setBackground(resaltado)
            res["cargadas"] += 1
        return res

    def _guardar_cantidades(self):
        with self.db.transaccion(), _cursor_espera():
            for r in range(self.tbl_ingreso.rowCount()):
                det_id = int(self.tbl_ingreso.item(r, 0).text())
                cmb    = self.tbl_ingreso.cellWidget(r, 4)
                spin   = self.tbl_ingreso.cellWidget(r, 5)
                factor = cmb.currentData() if cmb else 1.0
                contada_base = round(spin.value() * factor, 4)

                row = self.db.fetch_one(
                    "SELECT stock_teorico FROM detalle_conteo_inventario WHERE id = ?", (det_id,)
                )
                teorico    = row[0] if row else 0.0
                diferencia = round(contada_base - teorico, 4)

                self.db.execute_query(
                    "UPDATE detalle_conteo_inventario SET cantidad_contada=?, diferencia=? WHERE id=?",
                    (contada_base, diferencia, det_id),
                )

        QMessageBox.information(self, "Guardado", "Cantidades guardadas correctamente.")
        self._cargar_revision()
        self.tabs.setCurrentIndex(1)

    def _aplicar_y_cerrar(self):
        reply = QMessageBox.question(
            self,
            "Confirmar cierre",
            "¿Está seguro de aplicar los ajustes aprobados y cerrar esta sesión?\n\n"
            "Esta acción modificará el inventario y no puede deshacerse.",
            QMessageBox.Yes | QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return

        with self.db.transaccion(), _cursor_espera():  # ajustes + cierre: todo o nada
            ajustados = 0
            for r in range(self.tbl_revision.rowCount()):
                det_id     = int(self.tbl_revision.item(r, 0).text())
                chk_widget = self.tbl_revision.cellWidget(r, 7)
                chk        = chk_widget.findChild(QCheckBox)
                if not chk or not chk.isChecked():
                    continue

                motivo_edit = self.tbl_revision.cellWidget(r, 6)
                motivo      = motivo_edit.text().strip() if motivo_edit else ""

                row = self.db.fetch_one(
                    "SELECT insumo_id, diferencia, ajuste_aplicado FROM detalle_conteo_inventario WHERE id = ?",
                    (det_id,),
                )
                if not row or row[2]:
                    continue
                insumo_id, diferencia, _ = row
                if diferencia is None or diferencia == 0:
                    continue

                _registrar_ajuste_kardex(self.db, insumo_id, diferencia, self.conteo_id, motivo)
                self.db.execute_query(
                    "UPDATE detalle_conteo_inventario SET aprobado=1, ajuste_aplicado=1, motivo_ajuste=? WHERE id=?",
                    (motivo, det_id),
                )
                ajustados += 1

            guardar_costo_conteo(self.db, self.conteo_id)
            from datetime import datetime
            self.db.execute_query(
                "UPDATE conteos_inventario SET estado='CERRADO', fecha_cierre=? WHERE id=?",
                (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), self.conteo_id),
            )

        QMessageBox.information(
            self,
            "Sesión cerrada",
            f"Se aplicaron {ajustados} ajuste(s) al inventario.\nLa sesión ha sido cerrada.",
        )
        self.accept()

    def _generar_excel(self):
        row = self.db.fetch_one(
            "SELECT fecha, descripcion, categoria_id, categorias_ids FROM conteos_inventario WHERE id = ?",
            (self.conteo_id,),
        )
        if not row:
            return
        fecha, desc, cat_id, categorias_ids = row
        cat_nombre = _resolver_cat_nombre(self.db, cat_id, categorias_ids)

        filas = self.db.fetch_all(
            """SELECT ROW_NUMBER() OVER (ORDER BY i.nombre) num, i.nombre, u.nombre, i.id
               FROM detalle_conteo_inventario d
               JOIN insumos i ON i.id = d.insumo_id
               JOIN unidades_medida u ON u.id = i.unidad_base_id
               WHERE d.conteo_id = ? ORDER BY i.nombre""",
            (self.conteo_id,),
        )
        filas_excel = []
        for f in filas:
            num, nombre, unidad, insumo_id = f
            presentaciones = self.db.fetch_all(
                "SELECT nombre FROM presentaciones_compra WHERE insumo_id = ? ORDER BY nombre",
                (insumo_id,),
            )
            filas_excel.append({
                "numero": num,
                "nombre": nombre,
                "unidad": unidad,
                "presentaciones": [p[0] for p in presentaciones],
                "insumo_id": insumo_id,
            })
        try:
            path = generar_excel_conteo(self.conteo_id, fecha, desc, cat_nombre, filas_excel,
                                        restaurante=RestauranteController(self.db).encabezado_reporte())
            _open_file(path)
        except Exception as e:
            QMessageBox.warning(self, "Error Excel", str(e))


# ── VerDetalleDialog ──────────────────────────────────────────────────────────

class VerDetalleDialog(QDialog):
    def __init__(self, db, conteo_id, parent=None):
        super().__init__(parent)
        self.db = db
        self.conteo_id = conteo_id
        self.setWindowTitle(f"Detalle Conteo #{conteo_id}")
        self.setMinimumSize(800, 520)
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)

        row = self.db.fetch_one(
            "SELECT fecha, descripcion, estado, fecha_cierre, categoria_id, categorias_ids FROM conteos_inventario WHERE id = ?",
            (self.conteo_id,),
        )
        if row:
            fecha, desc, estado, fecha_cierre, cat_id, categorias_ids = row
            cat_nombre = _resolver_cat_nombre(self.db, cat_id, categorias_ids)
            bg, fg = _ESTADO_STYLE.get(estado, ("#9e9e9e", "#ffffff"))
            info_row = QHBoxLayout()
            info_row.addWidget(
                QLabel(
                    f"<b>Sesión #{self.conteo_id}</b>  |  Fecha: {fecha}  |  "
                    f"Categorías: {cat_nombre}  |  {desc or ''}"
                )
            )
            info_row.addStretch()
            info_row.addWidget(_badge(estado, bg, fg))
            layout.addLayout(info_row)

        tbl = QTableWidget()
        tbl.setColumnCount(7)
        tbl.setHorizontalHeaderLabels(
            ["Insumo", "Categoría", "Unidad", "Teórico", "Contado", "Diferencia", "Motivo"]
        )
        hdr = tbl.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.Stretch)
        hdr.setSectionResizeMode(6, QHeaderView.Stretch)
        for col in [1, 2, 3, 4, 5]:
            hdr.setSectionResizeMode(col, QHeaderView.ResizeToContents)
        tbl.setAlternatingRowColors(True)
        tbl.setEditTriggers(QTableWidget.NoEditTriggers)
        tbl.setSelectionBehavior(QTableWidget.SelectRows)

        filas = self.db.fetch_all(
            """SELECT i.nombre, d.categoria_nombre, d.unidad_nombre,
                      d.stock_teorico, d.cantidad_contada, d.diferencia,
                      d.motivo_ajuste, d.aprobado
               FROM detalle_conteo_inventario d
               JOIN insumos i ON i.id = d.insumo_id
               WHERE d.conteo_id = ?
               ORDER BY d.categoria_nombre, i.nombre""",
            (self.conteo_id,),
        )
        tbl.setRowCount(len(filas))
        for r, fila in enumerate(filas):
            nombre, cat, unidad, teorico, contada, dif, motivo, aprobado = fila
            tbl.setItem(r, 0, QTableWidgetItem(nombre))
            tbl.setItem(r, 1, QTableWidgetItem(cat or ""))
            tbl.setItem(r, 2, QTableWidgetItem(unidad or ""))

            for col, val in [(3, teorico), (4, contada)]:
                item = QTableWidgetItem(f"{val:.4f}" if val is not None else "—")
                item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                tbl.setItem(r, col, item)

            dif_val  = dif if dif is not None else 0.0
            dif_item = QTableWidgetItem(f"{dif_val:+.4f}")
            dif_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            if dif_val < 0:
                dif_item.setForeground(QColor("#a20f22"))
            elif dif_val > 0:
                dif_item.setForeground(QColor("#2e7d32"))
            tbl.setItem(r, 5, dif_item)

            tbl.setItem(r, 6, QTableWidgetItem(motivo or ""))

            if aprobado:
                for col in range(7):
                    item = tbl.item(r, col)
                    if item:
                        item.setBackground(QColor("#e8f5e9"))

        layout.addWidget(tbl, 1)

        btns = QDialogButtonBox(QDialogButtonBox.Close)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)


# ── ConteoInventarioView (main module widget) ─────────────────────────────────

class ConteoInventarioView(QWidget):
    def __init__(self, db):
        super().__init__()
        self.db = db
        self._build_ui()
        self._cargar_sesiones()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        header = QHBoxLayout()
        title = QLabel("<h2>Toma de Inventario Físico</h2>")
        header.addWidget(title)
        header.addStretch()

        btn_nuevo = QPushButton("Nueva Sesión de Conteo")
        btn_nuevo.clicked.connect(self._nuevo_conteo)
        header.addWidget(btn_nuevo)

        btn_refresh = QPushButton("Actualizar")
        btn_refresh.clicked.connect(self._cargar_sesiones)
        header.addWidget(btn_refresh)
        layout.addLayout(header)

        desc = QLabel(
            "Gestione los conteos físicos de inventario. Cree una sesión para generar el formato Excel "
            "que se entrega al personal, ingrese las cantidades contadas y aplique los ajustes al kardex. "
            "Las sesiones en BORRADOR o EN_PROCESO pueden eliminarse si fueron creadas por error."
        )
        desc.setWordWrap(True)
        desc.setStyleSheet("color:#666666; font-size:11px;")
        layout.addWidget(desc)

        self.tbl = QTableWidget()
        self.tbl.setColumnCount(6)
        self.tbl.setHorizontalHeaderLabels(
            ["ID", "Fecha", "Descripción", "Categoría(s)", "Estado", "Acciones"]
        )
        self.tbl.setColumnHidden(0, True)
        hdr = self.tbl.horizontalHeader()
        hdr.setSectionResizeMode(2, QHeaderView.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(5, QHeaderView.ResizeToContents)
        self.tbl.setSelectionBehavior(QTableWidget.SelectRows)
        self.tbl.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tbl.setAlternatingRowColors(True)
        self.tbl.verticalHeader().setDefaultSectionSize(42)
        layout.addWidget(self.tbl, 1)

    def _cargar_sesiones(self):
        rows = self.db.fetch_all(
            """SELECT c.id, c.fecha, c.descripcion, cat.nombre, c.estado, c.categorias_ids, c.categoria_id
               FROM conteos_inventario c
               LEFT JOIN categorias_insumos cat ON cat.id = c.categoria_id
               ORDER BY c.id DESC"""
        )
        self.tbl.setRowCount(len(rows))
        for r, row in enumerate(rows):
            conteo_id, fecha, desc, cat_nombre_legacy, estado, categorias_ids, cat_id = row

            display_cat = _resolver_cat_nombre(self.db, cat_id, categorias_ids)

            self.tbl.setItem(r, 0, QTableWidgetItem(str(conteo_id)))
            self.tbl.setItem(r, 1, QTableWidgetItem(fecha or ""))
            self.tbl.setItem(r, 2, QTableWidgetItem(desc or ""))
            self.tbl.setItem(r, 3, QTableWidgetItem(display_cat))

            bg, fg = _ESTADO_STYLE.get(estado, ("#9e9e9e", "#ffffff"))
            badge_widget = QWidget()
            bl = QHBoxLayout(badge_widget)
            bl.addWidget(_badge(estado, bg, fg))
            bl.setAlignment(Qt.AlignCenter)
            bl.setContentsMargins(4, 2, 4, 2)
            self.tbl.setCellWidget(r, 4, badge_widget)

            btn_widget  = QWidget()
            btn_layout  = QHBoxLayout(btn_widget)
            btn_layout.setContentsMargins(4, 2, 4, 2)
            btn_layout.setSpacing(4)

            if estado == "EN_PROCESO":
                btn_abrir = QPushButton("Ingresar Conteo")
                btn_abrir.setProperty("class", "btn-warning")
                btn_abrir.setFixedHeight(28)
                btn_abrir.setProperty("skip-auto-icon", True)
                btn_abrir.clicked.connect(lambda _, cid=conteo_id: self._abrir_conteo(cid))
                btn_layout.addWidget(btn_abrir)

                btn_del = QPushButton("Eliminar")
                btn_del.setProperty("class", "btn-danger")
                btn_del.setFixedHeight(28)
                btn_del.setProperty("skip-auto-icon", True)
                btn_del.clicked.connect(lambda _, cid=conteo_id, est=estado: self._eliminar_conteo(cid, est))
                btn_layout.addWidget(btn_del)

            elif estado == "BORRADOR":
                btn_del = QPushButton("Eliminar")
                btn_del.setProperty("class", "btn-danger")
                btn_del.setFixedHeight(28)
                btn_del.setProperty("skip-auto-icon", True)
                btn_del.clicked.connect(lambda _, cid=conteo_id, est=estado: self._eliminar_conteo(cid, est))
                btn_layout.addWidget(btn_del)

            else:  # CERRADO
                btn_ver = QPushButton("Ver Detalle")
                btn_ver.setProperty("class", "btn-view")
                btn_ver.setFixedHeight(28)
                btn_ver.setProperty("skip-auto-icon", True)
                btn_ver.clicked.connect(lambda _, cid=conteo_id: self._ver_detalle(cid))
                btn_layout.addWidget(btn_ver)

            self.tbl.setCellWidget(r, 5, btn_widget)

    def _nuevo_conteo(self):
        dlg = NuevoConteoDialog(self.db, self)
        if dlg.exec_() == QDialog.Accepted:
            self._cargar_sesiones()

    def _abrir_conteo(self, conteo_id):
        dlg = ConteoActivoDialog(self.db, conteo_id, self)
        dlg.exec_()
        self._cargar_sesiones()

    def _ver_detalle(self, conteo_id):
        dlg = VerDetalleDialog(self.db, conteo_id, self)
        dlg.exec_()

    def _eliminar_conteo(self, conteo_id, estado):
        reply = QMessageBox.question(
            self,
            "Confirmar eliminación",
            f"¿Está seguro de eliminar la sesión #{conteo_id}?\n\n"
            "Se eliminarán todos los datos del conteo. Esta acción no puede deshacerse.\n"
            "El inventario no será modificado.",
            QMessageBox.Yes | QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return
        self.db.execute_query(
            "DELETE FROM conteos_inventario WHERE id = ?", (conteo_id,)
        )
        self._cargar_sesiones()
