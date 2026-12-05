"""Formato de Toma de Inventario en Excel: se imprime o se llena en la computadora y se vuelve a CARGAR.

Columnas: # | Descripción | Unidad base | Presentaciones | Contar en | Cant. Física | ID (oculta).
«Contar en» es una lista con la unidad base y las presentaciones de compra: la cantidad se anota en esa unidad y
la app la convierte a la unidad base al cargarla. La hoja oculta «_datos» guarda el número de sesión, para no cargar
el Excel de una sesión en otra. `leer_excel_conteo` lee el archivo de vuelta (sin Qt).
"""
import os
import re
import tempfile

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.datavalidation import DataValidation

_RED     = "A20F22"
_GRAY    = "F5F5F5"
_YELLOW  = "FFFDE7"
_DARK    = "2C3E50"
_BORDER  = "CCCCCC"
_WHITE   = "FFFFFF"
_HINT    = "555555"

VERSION_FORMATO = 2
ENC_CONTAR_EN = "Contar en"
ENC_CANTIDAD = "Cant. Física"
ENC_ID = "ID"

_thin = lambda: Side(style="thin", color=_BORDER)  # noqa: E731


def _border():
    s = _thin()
    return Border(left=s, right=s, top=s, bottom=s)


def _fill(hex_color):
    return PatternFill(fill_type="solid", fgColor=hex_color)


def _font(color=_DARK, bold=False, italic=False, size=10, name="Calibri"):
    return Font(color=color, bold=bold, italic=italic, size=size, name=name)


def _align(h="center", v="center", wrap=True):
    return Alignment(horizontal=h, vertical=v, wrap_text=wrap)


def _nombres_presentaciones(fila):
    """Acepta presentaciones como ['Caja 10 kg', …] o [('Caja 10 kg', 10000), …]."""
    return [p[0] if isinstance(p, (list, tuple)) else p for p in (fila.get("presentaciones") or [])]


def generar_excel_conteo(conteo_id, fecha, descripcion, categoria_nombre, filas, restaurante=None, ruta=None):
    """
    Genera el formato de toma de inventario y devuelve la ruta del archivo.

    filas: lista de dicts con
        numero          int
        nombre          str
        unidad          str   (unidad base)
        presentaciones  list[str] o list[(nombre, factor)]
        insumo_id       int   (va en la columna oculta ID; permite cargar el Excel de vuelta)
    """
    path = ruta or os.path.join(tempfile.gettempdir(), f"conteo_inventario_{conteo_id}.xlsx")

    wb = Workbook()
    ws = wb.active
    ws.title = f"Conteo #{conteo_id}"

    for col, ancho in zip("ABCDEFG", (5, 38, 12, 30, 18, 14, 8)):
        ws.column_dimensions[col].width = ancho

    r = 1
    ws.merge_cells(f"A{r}:F{r}")
    c = ws[f"A{r}"]
    # restaurante: líneas de RestauranteController.encabezado_reporte() (nombre · sucursal, RUC...)
    c.value = " — ".join(restaurante) if restaurante else "Restaurante Italos"
    c.font = _font(color=_RED, bold=True, size=15)
    c.alignment = _align()
    ws.row_dimensions[r].height = 26
    r += 1

    ws.merge_cells(f"A{r}:F{r}")
    c = ws[f"A{r}"]
    c.value = "Formato de Toma de Inventario Físico"
    c.font = _font(color=_DARK, bold=True, size=11)
    c.alignment = _align()
    ws.row_dimensions[r].height = 20
    r += 1

    ws.merge_cells(f"A{r}:F{r}")
    meta = (f"Conteo N°: {conteo_id}     Fecha: {fecha}     "
            f"Categoría: {categoria_nombre or 'Todas las categorías'}")
    if descripcion:
        meta += f"     Descripción: {descripcion}"
    c = ws[f"A{r}"]
    c.value = meta
    c.font = _font(color=_DARK, size=9)
    c.alignment = _align()
    ws.row_dimensions[r].height = 16
    r += 1

    ws.merge_cells(f"A{r}:F{r}")
    c = ws[f"A{r}"]
    c.value = (
        "Instrucciones: cuente el stock real y anote la cantidad en «Cant. Física», en la unidad elegida en "
        "«Contar en» (unidad base o una presentación de compra; si la deja vacía se toma la unidad base). "
        "Deje «Cant. Física» vacía si no contó el insumo. Puede usar decimales. Si lo llena en la computadora, "
        "guárdelo y cárguelo en la sesión con «Cargar Excel con cantidades…». No cambie el orden de las columnas."
    )
    c.font = _font(color=_HINT, italic=True, size=8)
    c.alignment = _align(h="left")
    ws.row_dimensions[r].height = 40
    r += 1

    headers = ["#", "Descripción del Insumo", "Unidad Base", "Presentaciones Disponibles", ENC_CONTAR_EN,
               ENC_CANTIDAD, ENC_ID]
    hdr_row = r
    for col, text in enumerate(headers, 1):
        c = ws.cell(row=r, column=col)
        c.value = text
        c.font = _font(color=_WHITE, bold=True, size=9)
        c.fill = _fill(_RED)
        c.alignment = _align()
        c.border = _border()
    ws.row_dimensions[r].height = 28
    r += 1
    ws.freeze_panes = ws.cell(row=r, column=1)

    # Estilos creados una sola vez: crearlos por celda hacía lento el formato con cientos de insumos
    f_datos, b_datos = _font(size=9), _border()
    a_izq, a_centro = _align(h="left"), _align()
    r_gris, r_blanco, r_amarillo = _fill(_GRAY), _fill(_WHITE), _fill(_YELLOW)
    for i, fila in enumerate(filas):
        row_fill = r_gris if i % 2 == 0 else r_blanco
        pres = _nombres_presentaciones(fila)
        pres_text = "\n".join(pres) if pres else "—"
        values = [fila["numero"], fila["nombre"], fila["unidad"], pres_text, fila["unidad"], None,
                  fila.get("insumo_id")]
        for col, val in enumerate(values, 1):
            c = ws.cell(row=r, column=col)
            c.value = val
            c.font = f_datos
            c.border = b_datos
            c.alignment = a_izq if col in (2, 4) else a_centro
            c.fill = r_amarillo if col in (5, 6) else row_fill
        # Lista de unidades para «Contar en» (si los nombres lo permiten)
        opciones = [fila["unidad"]] + pres
        lista = ",".join(opciones)
        if opciones and all("," not in o and '"' not in o for o in opciones) and len(lista) <= 250:
            dv = DataValidation(type="list", formula1=f'"{lista}"', allow_blank=True, showErrorMessage=True,
                                errorTitle="Unidad", error="Elija la unidad base o una presentación de la lista.")
            ws.add_data_validation(dv)
            dv.add(ws.cell(row=r, column=5))
        ws.row_dimensions[r].height = max(18, 14 * len(pres)) if pres else 18
        r += 1
    ws.column_dimensions["G"].hidden = True

    r += 1
    for label, start_col in [("Elaborado por:", 1), ("Revisado por:", 4)]:
        ws.merge_cells(start_row=r, start_column=start_col, end_row=r, end_column=start_col + 1)
        c = ws.cell(row=r, column=start_col)
        c.value = label
        c.font = _font(size=9)
    r += 1
    for start_col in [1, 4]:
        ws.merge_cells(start_row=r, start_column=start_col, end_row=r, end_column=start_col + 1)
        c = ws.cell(row=r, column=start_col)
        c.value = "_________________________"
        c.font = _font(size=9)
    r += 1
    for start_col in [1, 4]:
        ws.merge_cells(start_row=r, start_column=start_col, end_row=r, end_column=start_col + 1)
        c = ws.cell(row=r, column=start_col)
        c.value = "Nombre y Firma"
        c.font = _font(color=_HINT, italic=True, size=8)

    datos = wb.create_sheet("_datos")
    datos.append(["conteo_id", conteo_id])
    datos.append(["version_formato", VERSION_FORMATO])
    datos.sheet_state = "hidden"

    ws.page_setup.orientation = "portrait"
    ws.page_setup.paperSize = 1   # Letter
    ws.page_margins.left = 0.6
    ws.page_margins.right = 0.6
    ws.page_margins.top = 0.75
    ws.page_margins.bottom = 0.75
    # Una página de ancho (todas las columnas visibles al imprimir), tantas de alto como haga falta
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.print_title_rows = f"1:{hdr_row}"
    ws.print_area = f"A1:F{r}"   # la columna ID (oculta) no se imprime
    wb.save(path)
    return path


# ----------------------------------------------------------------------------- lectura
def _numero(valor):
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        return None, None
    if isinstance(valor, bool):
        return None, "cantidad no válida"
    if isinstance(valor, (int, float)):
        n = float(valor)
    else:
        t = str(valor).strip().replace(" ", "")
        t = t.replace(",", ".") if t.count(",") == 1 and "." not in t else t.replace(",", "")
        if not re.fullmatch(r"-?\d+(\.\d+)?", t):
            return None, f"cantidad «{valor}» no es un número"
        n = float(t)
    if n < 0:
        return None, f"cantidad negativa ({n:g})"
    return n, None


def leer_excel_conteo(ruta):
    """Lee un formato de toma de inventario lleno.

    Devuelve {"conteo_id": int|None, "lineas": [...], "vacias": int}; cada línea:
    {"fila", "insumo_id" (o None en formatos anteriores), "nombre", "unidad", "cantidad", "error"}.
    Las filas con «Cant. Física» vacía no se devuelven (cuentan en «vacias»).
    """
    import openpyxl

    wb = openpyxl.load_workbook(ruta, data_only=True)
    conteo_id = None
    if "_datos" in wb.sheetnames:
        for k, v in wb["_datos"].iter_rows(min_row=1, max_col=2, values_only=True):
            if k == "conteo_id" and v is not None:
                conteo_id = int(v)
    ws = next(w for w in wb.worksheets if w.title != "_datos")

    # Encabezados: la fila que tiene «Cant. Física»
    cols, fila_enc = {}, None
    for row in ws.iter_rows(min_row=1, max_row=min(ws.max_row, 30)):
        textos = {str(c.value).strip().lower(): c.column for c in row if c.value is not None}
        if ENC_CANTIDAD.lower() in textos:
            fila_enc, cols = row[0].row, textos
            break
    if fila_enc is None:
        raise ValueError("El archivo no tiene la columna «Cant. Física»: use el formato generado por la app.")
    c_nom = cols.get("descripción del insumo") or cols.get("descripcion del insumo") or 2
    c_uni_base = cols.get("unidad base")
    c_contar = cols.get(ENC_CONTAR_EN.lower())
    c_cant = cols[ENC_CANTIDAD.lower()]
    c_id = cols.get(ENC_ID.lower())

    lineas, vacias = [], 0
    for r in range(fila_enc + 1, ws.max_row + 1):
        nombre = ws.cell(r, c_nom).value
        if nombre is None or not str(nombre).strip():
            continue  # filas de firmas o en blanco
        if str(ws.cell(r, 1).value or "").strip().lower().startswith(("elaborado", "nombre y firma", "___")):
            continue
        cantidad, error = _numero(ws.cell(r, c_cant).value)
        if cantidad is None and error is None:
            vacias += 1
            continue
        unidad = ws.cell(r, c_contar).value if c_contar else None
        if unidad is None or not str(unidad).strip():
            unidad = ws.cell(r, c_uni_base).value if c_uni_base else None
        iid = ws.cell(r, c_id).value if c_id else None
        try:
            iid = int(iid) if iid not in (None, "") else None
        except (TypeError, ValueError):
            iid = None
        lineas.append({"fila": r, "insumo_id": iid, "nombre": str(nombre).strip(),
                       "unidad": str(unidad).strip() if unidad else "", "cantidad": cantidad, "error": error})
    return {"conteo_id": conteo_id, "lineas": lineas, "vacias": vacias}
