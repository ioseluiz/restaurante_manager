"""Cierre de mes: concilia los módulos entre sí para comprobar que todo cuadra.

Secciones (cada una con sus valores, la fórmula en palabras y un estado OK / AVISO):
  1. Ventas       ventas por plato (cantidad × precio) contra el diario de caja (cobros + sobrante − faltante + vale).
  2. Inventario   inventario inicial + compras recibidas − inventario final = CONSUMO REAL, contra el CONSUMO
                  TEÓRICO (lo que el Kardex descontó por las ventas según las recetas). Diferencia = merma y
                  consumo no explicado por recetas. Por categoría y con la cobertura de recetas.
  3. Compras      compras recibidas del mes contra el costo de ventas pagado (P&L, base caja).
  4. Planilla     costo devengado (bruto + cargas patronales + provisiones) contra lo pagado (salarios + CSS).
  5. Gastos       gastos del P&L contra lo clasificado por tipo de gasto; lo que queda sin clasificar.
  6. Resultado    el estado de resultados del mes.

Usa la FECHA DEL NEGOCIO de cada movimiento: la venta por la fecha del registro diario, la compra por su fecha de
compra y los ajustes por la fecha del conteo (el Kardex guarda la fecha en que se procesó). El inventario se valora
con el costo guardado al cerrar cada conteo; los consumos, con el costo promedio actual del insumo.
No modifica nada: solo lee.
"""

from __future__ import annotations

import calendar
import datetime
from collections import defaultdict

from app.controllers.rentabilidad_controller import RentabilidadController
from app.utils.calculo_planilla import cargar_config, cargar_isr_tramos, calcular_costo_empleado
from app.utils.gastos_reales import ejecutado_gastos_mes

OK, AVISO = "OK", "AVISO"
_PALABRAS_CSS = ("css", "seguro social", "cuota patronal")


def _tol(base):
    """Tolerancia de cuadre: 1 dólar o el 0.1 % del monto, lo que sea mayor."""
    return max(1.0, abs(base) * 0.001)


class CierreMes:
    def __init__(self, db):
        self.db = db

    # ------------------------------------------------------------------ utilidades
    def _rango(self, anio, mes):
        ini = datetime.date(anio, mes, 1)
        fin = datetime.date(anio, mes, calendar.monthrange(anio, mes)[1])
        return ini.isoformat(), fin.isoformat(), f"{anio:04d}-{mes:02d}"

    def _costos(self):
        return {iid: float(c or 0) for iid, c in self.db.fetch_all("SELECT id, costo_unitario FROM insumos")}

    # ------------------------------------------------------------------ 1. ventas
    def ventas(self, anio, mes):
        _ini, _fin, mk = self._rango(anio, mes)
        platos = self.db.fetch_one(
            "SELECT COALESCE(SUM(d.cantidad * m.precio_venta), 0), COUNT(DISTINCT r.fecha) "
            "FROM detalle_ventas_diarias d JOIN registro_ventas_diarias r ON r.id = d.registro_diario_id "
            "JOIN menu_items m ON m.id = d.menu_item_id WHERE strftime('%Y-%m', r.fecha) = ?", (mk,))
        caja = self.db.fetch_one(
            "SELECT COALESCE(SUM(total_ventas),0), COALESCE(SUM(efectivo),0), COALESCE(SUM(visa_mastercard),0), "
            "COALESCE(SUM(yappy),0), COALESCE(SUM(pedidos_ya),0), COALESCE(SUM(clave),0), COALESCE(SUM(vale),0), "
            "COALESCE(SUM(sobrante),0), COALESCE(SUM(faltante),0), COUNT(*) "
            "FROM diario_ventas WHERE strftime('%Y-%m', fecha) = ?", (mk,))
        v_platos, dias_platos = float(platos[0] or 0), int(platos[1] or 0)
        total, efectivo, tarjeta, yappy, pya, clave, vale, sobrante, faltante, dias_caja = (float(x or 0) for x in caja)
        cobros = efectivo + tarjeta + yappy + pya + clave
        diferencia = total - v_platos
        explicada = sobrante - faltante + vale
        no_explicada = diferencia - explicada
        estado = OK if abs(no_explicada) <= _tol(v_platos) and v_platos > 0 else AVISO
        return {
            "clave": "ventas", "titulo": "Ventas: por plato contra caja", "estado": estado,
            "filas": [
                ("Ventas por plato (Σ cantidad × precio)", v_platos, "Registro de ventas diarias del mes"),
                ("Cobros del diario de caja", cobros, "efectivo + tarjeta + Yappy + PedidosYa + Clave"),
                ("  Efectivo", efectivo, ""), ("  Tarjeta (Visa/MC)", tarjeta, ""), ("  Yappy", yappy, ""),
                ("  PedidosYa", pya, ""), ("  Clave", clave, ""),
                ("Vales", vale, ""), ("Sobrantes de caja", sobrante, ""), ("Faltantes de caja", -faltante, ""),
                ("Total del diario de caja (ventas del P&L)", total, "cobros + vale + sobrante − faltante"),
                ("Diferencia caja − platos", diferencia, ""),
                ("  explicada por sobrante/faltante/vale", explicada, ""),
                ("  sin explicar", no_explicada, "debe ser ≈ 0"),
            ],
            "nota": (f"{dias_platos} días con ventas por plato y {int(dias_caja)} días con cierre de caja. "
                     + ("Las ventas por plato y la caja cuadran." if estado == OK else
                        "Hay diferencia sin explicar entre lo vendido por plato y lo cobrado: revise precios, días "
                        "sin registrar o cobros mal digitados.")),
            "valores": {"platos": v_platos, "caja": total, "cobros": cobros, "sobrante": sobrante,
                        "faltante": faltante, "vale": vale, "no_explicada": no_explicada},
        }

    # ------------------------------------------------------------------ 2. inventario
    def _conteo(self, desde=None, hasta=None, antes_de=None):
        if antes_de:
            row = self.db.fetch_one("SELECT id, fecha FROM conteos_inventario WHERE fecha < ? "
                                    "ORDER BY fecha DESC, id DESC LIMIT 1", (antes_de,))
        else:
            row = self.db.fetch_one("SELECT id, fecha FROM conteos_inventario WHERE fecha BETWEEN ? AND ? "
                                    "ORDER BY fecha DESC, id DESC LIMIT 1", (desde, hasta))
        return row

    def _valor_conteo(self, conteo_id, costos, avisos):
        detalle = {}
        sin_costo = 0
        for iid, cant, costo in self.db.fetch_all(
                "SELECT insumo_id, COALESCE(cantidad_contada, stock_teorico), costo_unitario "
                "FROM detalle_conteo_inventario WHERE conteo_id = ?", (conteo_id,)):
            if costo is None:
                sin_costo += 1
                costo = costos.get(iid, 0.0)
            detalle[iid] = (float(cant or 0), float(costo or 0))
        if sin_costo:
            avisos.append(f"El conteo #{conteo_id} no guardó el costo de {sin_costo} insumo(s): se usó el costo actual.")
        return detalle

    def inventario(self, anio, mes):
        ini, fin, mk = self._rango(anio, mes)
        costos = self._costos()
        avisos = []
        c_ini, c_fin = self._conteo(antes_de=ini), self._conteo(ini, fin)
        if not c_ini or not c_fin:
            return {"clave": "inventario", "titulo": "Inventario: consumo real contra teórico", "estado": AVISO,
                    "filas": [], "categorias": [],
                    "nota": "Falta el conteo de " + ("apertura (antes del mes)" if not c_ini else "cierre (dentro del mes)")
                            + ": haga una Toma de Inventario para poder calcular el consumo real.",
                    "valores": {}}
        d_ini = self._valor_conteo(c_ini[0], costos, avisos)
        d_fin = self._valor_conteo(c_fin[0], costos, avisos)

        compras_q = defaultdict(float)
        compras_v = defaultdict(float)
        for iid, q, v in self.db.fetch_all(
                "SELECT pc.insumo_id, SUM(dc.cantidad * pc.cantidad_contenido), SUM(dc.subtotal) "
                "FROM detalle_compras dc JOIN compras c ON c.id = dc.compra_id "
                "JOIN presentaciones_compra pc ON pc.id = dc.presentacion_id "
                "WHERE c.estado = 'RECIBIDO' AND strftime('%Y-%m', c.fecha_compra) = ? GROUP BY pc.insumo_id", (mk,)):
            compras_q[iid], compras_v[iid] = float(q or 0), float(v or 0)
        venta_q = defaultdict(float)
        for iid, q in self.db.fetch_all(
                "SELECT m.insumo_id, SUM(m.cantidad) FROM movimientos_inventario m "
                "JOIN registro_ventas_diarias r ON r.id = m.referencia_id "
                "WHERE m.tipo_movimiento IN ('VENTA','REVERSO_VENTA') AND strftime('%Y-%m', r.fecha) = ? "
                "GROUP BY m.insumo_id", (mk,)):
            venta_q[iid] = -float(q or 0)
        ajuste_q = defaultdict(float)
        for iid, q in self.db.fetch_all(
                "SELECT m.insumo_id, SUM(m.cantidad) FROM movimientos_inventario m "
                "JOIN conteos_inventario c ON c.id = m.referencia_id "
                "WHERE m.tipo_movimiento = 'AJUSTE_INVENTARIO' AND c.fecha BETWEEN ? AND ? GROUP BY m.insumo_id",
                (ini, fin)):
            ajuste_q[iid] = float(q or 0)

        info = {iid: (n, cat or "Sin categoría") for iid, n, cat in self.db.fetch_all(
            "SELECT i.id, i.nombre, c.nombre FROM insumos i LEFT JOIN categorias_insumos c ON c.id = i.categoria_id")}
        ids = set(d_ini) | set(d_fin) | set(compras_q) | set(venta_q)
        por_cat = defaultdict(lambda: defaultdict(float))
        descuadres = []
        for iid in ids:
            q_ini, cu_ini = d_ini.get(iid, (0.0, costos.get(iid, 0.0)))
            q_fin, cu_fin = d_fin.get(iid, (0.0, costos.get(iid, 0.0)))
            costo = costos.get(iid, 0.0)
            cat = info.get(iid, ("?", "Sin categoría"))[1]
            fila = por_cat[cat]
            fila["inicial"] += q_ini * cu_ini
            fila["compras"] += compras_v[iid]
            fila["final"] += q_fin * cu_fin
            fila["teorico"] += venta_q[iid] * costo
            fila["ajustes"] += ajuste_q[iid] * costo
            # Kardex: inicial + compras − ventas + ajustes debe dar lo contado al cierre
            esperado = q_ini + compras_q[iid] - venta_q[iid] + ajuste_q[iid]
            if abs(esperado - q_fin) > max(0.01, abs(q_fin) * 0.001):
                descuadres.append(f"{info.get(iid, ('?',))[0]}: Kardex {esperado:,.2f} vs contado {q_fin:,.2f}")
        categorias = []
        tot = defaultdict(float)
        for cat in sorted(por_cat):
            f = por_cat[cat]
            real = f["inicial"] + f["compras"] - f["final"]
            categorias.append({"categoria": cat, "inicial": f["inicial"], "compras": f["compras"], "final": f["final"],
                               "real": real, "teorico": f["teorico"], "merma": real - f["teorico"],
                               "explicado_pct": (f["teorico"] / real * 100) if real else None})
            for k in ("inicial", "compras", "final", "teorico", "ajustes"):
                tot[k] += f[k]
        real = tot["inicial"] + tot["compras"] - tot["final"]
        merma = real - tot["teorico"]
        cobertura = self._cobertura_recetas(mk)
        if descuadres:
            avisos.append("Movimientos que no cuadran con el conteo de cierre: " + "; ".join(descuadres[:8]))
        estado = OK if not descuadres else AVISO
        return {
            "clave": "inventario", "titulo": "Inventario: consumo real contra teórico", "estado": estado,
            "filas": [
                (f"Inventario inicial (conteo #{c_ini[0]} del {c_ini[1]})", tot["inicial"], "cantidad contada × costo al cerrar el conteo"),
                ("+ Compras recibidas en el mes", tot["compras"], "compras en estado RECIBIDO por su fecha de compra"),
                (f"− Inventario final (conteo #{c_fin[0]} del {c_fin[1]})", tot["final"], "cantidad contada × costo"),
                ("= Consumo real", real, "inicial + compras − final"),
                ("Consumo teórico (recetas × ventas)", tot["teorico"], "lo que el Kardex descontó por las ventas"),
                ("Merma y consumo no explicado por recetas", merma, "real − teórico"),
                ("  % del consumo real", (merma / real * 100) if real else 0.0, "%"),
                ("Ajustes registrados en el conteo de cierre", tot["ajustes"], "debe ≈ −(merma) si todo se procesó"),
                ("Cobertura de recetas (% de ventas con receta)", cobertura, "%"),
            ],
            "categorias": categorias,
            "nota": " ".join(avisos) or "El Kardex cuadra con los conteos: inicial + compras − ventas + ajustes = final.",
            "valores": {"inicial": tot["inicial"], "compras": tot["compras"], "final": tot["final"], "real": real,
                        "teorico": tot["teorico"], "merma": merma, "ajustes": tot["ajustes"], "cobertura": cobertura,
                        "descuadres": descuadres},
        }

    def _cobertura_recetas(self, mk):
        rows = self.db.fetch_all(
            "SELECT d.menu_item_id, SUM(d.cantidad * m.precio_venta), "
            "  (SELECT COUNT(*) FROM recetas WHERE menu_item_id = d.menu_item_id) + "
            "  (SELECT COUNT(*) FROM receta_componentes WHERE menu_item_id = d.menu_item_id) "
            "FROM detalle_ventas_diarias d JOIN registro_ventas_diarias r ON r.id = d.registro_diario_id "
            "JOIN menu_items m ON m.id = d.menu_item_id WHERE strftime('%Y-%m', r.fecha) = ? "
            "GROUP BY d.menu_item_id", (mk,))
        total = sum(float(v or 0) for _i, v, _n in rows)
        con = sum(float(v or 0) for _i, v, n in rows if n)
        return (con / total * 100) if total else 0.0

    # ------------------------------------------------------------------ 3. compras contra pagos
    def compras_pagos(self, anio, mes, pyl, inv):
        _ini, _fin, mk = self._rango(anio, mes)
        recibidas = float(self.db.fetch_one(
            "SELECT COALESCE(SUM(total),0) FROM compras WHERE estado='RECIBIDO' AND strftime('%Y-%m', fecha_compra)=?",
            (mk,))[0] or 0)
        pendientes = float(self.db.fetch_one(
            "SELECT COALESCE(SUM(total),0) FROM compras WHERE estado<>'RECIBIDO' AND strftime('%Y-%m', fecha_compra)=?",
            (mk,))[0] or 0)
        pagado = pyl["costo_real"]
        dif = recibidas - pagado
        estado = OK if abs(dif) <= _tol(recibidas) else AVISO
        return {
            "clave": "compras", "titulo": "Compras recibidas contra costo pagado", "estado": estado,
            "filas": [
                ("Compras recibidas del mes (inventario)", recibidas, "módulo Compras"),
                ("Compras registradas sin recibir", pendientes, "no entran al inventario"),
                ("Costo de ventas pagado (P&L)", pagado, "pagos en efectivo de víveres/carnes/desayunos"),
                ("Diferencia", dif, "compras a crédito, pagos de otros meses o compras pagadas por otro canal"),
            ],
            "nota": ("Lo recibido en inventario coincide con lo pagado como costo de ventas." if estado == OK else
                     "Lo recibido no coincide con lo pagado: revise compras a crédito, pagos de meses anteriores o "
                     "compras pagadas con cheque/tarjeta/Yappy (el P&L las cuenta como gasto, no como costo)."),
            "valores": {"recibidas": recibidas, "pagado": pagado, "diferencia": dif, "pendientes": pendientes},
        }

    # ------------------------------------------------------------------ 4. planilla
    def planilla(self, anio, mes, pyl, ejecutado):
        mes_p, anio_s = f"{mes:02d}", str(anio)
        recargos, pcts = cargar_config(self.db)
        ctx = (recargos, pcts, cargar_isr_tramos(self.db))
        comp = defaultdict(float)
        for sal, h_reg, h_fest, h_dom, h_exd, h_exn, contrato in self.db.fetch_all(
                "SELECT e.salario_hora, h.horas_regulares, h.horas_festivos, h.horas_domingos, h.horas_extra_diurnas, "
                "h.horas_extra_nocturnas, COALESCE(e.tipo_contrato,'INDEFINIDO') FROM horas_empleado h "
                "JOIN empleados e ON e.id = h.empleado_id JOIN periodos_pago p ON p.id = h.periodo_id "
                "WHERE strftime('%m', p.fecha_inicio) = ? AND strftime('%Y', p.fecha_inicio) = ?", (mes_p, anio_s)):
            c = calcular_costo_empleado(self.db, sal, {
                "horas_regulares": h_reg, "horas_festivos": h_fest, "horas_domingos": h_dom,
                "horas_extra_diurnas": h_exd, "horas_extra_nocturnas": h_exn}, tipo_contrato=contrato, ctx=ctx)
            comp["bruto"] += c["salario_bruto"]
            comp["patronal"] += c["costo_patronal_total"]
            comp["provisiones"] += c["provisiones_total"]
            comp["total"] += c["costo_total_completo"]
        salarios_pagados = pyl["gastos"].get("planilla", 0.0)
        css_pagada = sum(v for k, v in ejecutado.items() if any(p in k.lower() for p in _PALABRAS_CSS))
        pagado = salarios_pagados + css_pagada
        por_pagar = comp["total"] - pagado
        estado = OK if abs(comp["bruto"] - salarios_pagados) <= _tol(comp["bruto"]) else AVISO
        return {
            "clave": "planilla", "titulo": "Planilla: devengada contra pagada", "estado": estado,
            "filas": [
                ("Salario bruto devengado (horas × tarifa + recargos)", comp["bruto"], "módulo Planilla"),
                ("Cargas patronales (SS, SE, riesgo profesional)", comp["patronal"], "% de Parámetros de planilla"),
                ("Provisiones (XIII, vacaciones, prima)", comp["provisiones"], ""),
                ("Costo devengado total", comp["total"], "bruto + cargas + provisiones (lo usan Costo de Platos y Presupuesto)"),
                ("Salarios pagados (P&L)", salarios_pagados, "pagos en efectivo de planilla"),
                ("CSS pagada (P&L)", css_pagada, "gastos con tipo «CSS» / «Seguro Social»"),
                ("Cargas patronales calculadas − CSS pagada", comp["patronal"] - css_pagada, "≠ 0: revisar % o la cuota pagada"),
                ("Devengado − pagado (provisiones y cargas por pagar)", por_pagar, "pasivo laboral del mes"),
            ],
            "nota": ("Los salarios pagados coinciden con el bruto de la planilla. La diferencia restante son provisiones "
                     "que se acumulan y cargas calculadas distintas de la cuota pagada." if estado == OK else
                     "Los salarios pagados no coinciden con el bruto de la planilla del mes: revise los pagos de "
                     "planilla o los períodos registrados."),
            "valores": dict(comp, salarios_pagados=salarios_pagados, css_pagada=css_pagada, por_pagar=por_pagar),
        }

    # ------------------------------------------------------------------ 5. gastos
    def gastos(self, pyl, ejecutado):
        total = pyl["total_gastos"]
        planilla_ef = pyl["gastos"].get("planilla", 0.0)
        clasificado = sum(ejecutado.values())
        sin_clasificar = total - planilla_ef - clasificado
        estado = OK if abs(sin_clasificar) <= _tol(total) else AVISO
        filas = [("Gastos operativos del P&L", total, "efectivo (sin costo) + cheques + Yappy + tarjeta"),
                 ("  de ellos, salarios pagados", planilla_ef, "")]
        filas += [(f"  {k}", v, "tipo de gasto") for k, v in sorted(ejecutado.items(), key=lambda kv: -kv[1])]
        filas.append(("Sin tipo de gasto", sin_clasificar, "egresos que no se pueden comparar con el presupuesto"))
        return {
            "clave": "gastos", "titulo": "Gastos: P&L contra clasificación por tipo", "estado": estado,
            "filas": filas,
            "nota": ("Todos los gastos del mes tienen tipo de gasto." if estado == OK else
                     "Hay egresos sin tipo de gasto: el control del presupuesto no los ve."),
            "valores": {"total": total, "clasificado": clasificado, "sin_clasificar": sin_clasificar},
        }

    # ------------------------------------------------------------------ 6. resultado
    @staticmethod
    def resultado(pyl):
        return {
            "clave": "resultado", "titulo": "Resultado del mes (P&L)", "estado": OK,
            "filas": [
                ("Ventas (diario de caja)", pyl["ventas"], ""),
                ("Costo de ventas pagado", pyl["costo_real"], f"{pyl['pct']['costo_real']:.1f} % de las ventas"),
                ("Utilidad bruta", pyl["utilidad_bruta"], f"margen {pyl['margen_bruto']:.1f} %"),
                ("Gastos operativos", pyl["total_gastos"], ""),
                ("Utilidad neta", pyl["utilidad_neta"], f"margen {pyl['margen_neto']:.1f} %"),
                ("Costo teórico (recetas)", pyl["costo_teorico"] or 0.0, ""),
            ],
            "nota": "Estado de resultados base caja (módulo Rentabilidad).",
            "valores": {k: pyl[k] for k in ("ventas", "costo_real", "utilidad_bruta", "total_gastos", "utilidad_neta")},
        }

    # ------------------------------------------------------------------ todo
    def calcular(self, anio, mes):
        pyl = RentabilidadController(self.db).pyl_mensual(anio, mes)
        ejecutado = ejecutado_gastos_mes(self.db, mes, anio)
        inv = self.inventario(anio, mes)
        secciones = [self.ventas(anio, mes), inv, self.compras_pagos(anio, mes, pyl, inv),
                     self.planilla(anio, mes, pyl, ejecutado), self.gastos(pyl, ejecutado), self.resultado(pyl)]
        return {"anio": anio, "mes": mes, "secciones": secciones,
                "ok": all(s["estado"] == OK for s in secciones)}


def cierre_mes(db, anio, mes):
    return CierreMes(db).calcular(anio, mes)


def exportar_cierre(cierre, ruta, nombre_restaurante=""):
    """Excel del cierre: una hoja por sección (concepto, valor, fórmula) + la tabla de inventario por categoría."""
    import openpyxl
    from openpyxl.styles import Font, PatternFill

    rojo = PatternFill("solid", fgColor="A20F22")
    blanco = Font(color="FFFFFF", bold=True)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Resumen"
    ws.append([f"Cierre de mes {cierre['mes']:02d}/{cierre['anio']} — {nombre_restaurante}".strip(" —")])
    ws["A1"].font = Font(bold=True, size=14)
    ws.append([])
    ws.append(["Sección", "Estado", "Nota"])
    for c in ws[3]:
        c.fill, c.font = rojo, blanco
    for s in cierre["secciones"]:
        ws.append([s["titulo"], "✓ OK" if s["estado"] == OK else "⚠ Revisar", s["nota"]])
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width, ws.column_dimensions["C"].width = 44, 12, 110
    for s in cierre["secciones"]:
        h = wb.create_sheet(s["titulo"].replace(":", " -")[:31])
        h.append(["Concepto", "Valor", "Cómo se calcula"])
        for c in h[1]:
            c.fill, c.font = rojo, blanco
        for concepto, valor, formula in s["filas"]:
            h.append([concepto, round(valor, 2) if isinstance(valor, float) else valor, formula])
        if s.get("categorias"):
            h.append([])
            h.append(["Categoría", "Inicial", "Compras", "Final", "Consumo real", "Consumo teórico", "Merma / no explicado",
                      "% explicado por recetas"])
            for c in h[h.max_row]:
                c.font = Font(bold=True)
            for f in s["categorias"]:
                h.append([f["categoria"], round(f["inicial"], 2), round(f["compras"], 2), round(f["final"], 2),
                          round(f["real"], 2), round(f["teorico"], 2), round(f["merma"], 2),
                          None if f["explicado_pct"] is None else round(f["explicado_pct"], 1)])
        h.column_dimensions["A"].width, h.column_dimensions["B"].width, h.column_dimensions["C"].width = 52, 14, 70
    wb.save(ruta)
    return ruta
