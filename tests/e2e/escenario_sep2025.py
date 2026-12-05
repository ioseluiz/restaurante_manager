"""Mes completo de demostración: SEPTIEMBRE 2025 con datos reales del cliente + supuestos calibrados.

Dos partes:
  - plan_mes(): cálculo PURO en Python (sin la app) de todo lo que debe pasar en el mes: ventas por día y plato,
    diario de caja, consumo teórico por insumo, compras, inventario, planilla, gastos y el P&L esperado. Es la
    «cuenta a mano» contra la que se compara la app (pruebas y libro de verificación).
  - construir(db, plan): crea la base usando la API real de la app donde existe (recepción de compras, Kardex de
    ventas, ajuste de conteo, parser del POS) y SQL donde la captura vive en diálogos.

Fuentes reales (assets/datos_presupuesto_2025/):
  - REPORTE EJEMPLO PROM DE VENTAS X PLATO ITALOS (2).csv : ventas por plato del POS, 01/09–07/11/2025 (67 días),
    por día de la semana. Precio de cada plato = total vendido / cantidad.
  - INFORME E. RESULTADOS hasta sep 2025-contadora.xlsx : estado de resultados de septiembre 2025 (CONTADORA).
  - PEDIDOS SEMANALES/lista de pedido NOVIEMBRE.xlsx : precios de proveedor (aceite, sodas, envases, arroz…).
  - calculos de insumos/produccion semanal *.xlsx : porciones y costos (chuleta 290 g a 4.48 $/kg, lomo 6.50 $/kg).
  - PRESUPUESTO MAYO 2024 resultado.xlsx (hoja «ventas», 01–07/11) : reparto de las ventas por medio de pago.
  - Fichas «BAÑO MARIA» : porciones de filete de pescado, lomo, pernil, pollo guisado.
Todo lo demás es SUPUESTO y está en la lista SUPUESTOS.
"""
from __future__ import annotations

import calendar
import datetime
import math
import os
from collections import defaultdict
from dataclasses import dataclass, field
from types import SimpleNamespace

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
CSV_POS = os.path.join(RAIZ, "assets", "datos_presupuesto_2025", "REPORTE EJEMPLO PROM DE VENTAS X PLATO ITALOS (2).csv")
ANIO, MES = 2025, 9
NOMBRE_RESTAURANTE = "Italos (demo)"
SUCURSAL = "Septiembre 2025"

# ------------------------------------------------------------------------------------------------ CONTADORA
# Estado de resultados real de septiembre 2025 (columna «Current Month»).
CONTADORA = {
    "ventas_no_gravadas": 42160.12, "otros_ingresos": 6663.15, "total_ingresos": 48823.27,
    "costo": {"Carnes": 6060.91, "Pollo": 5978.23, "Mariscos": 298.75, "Víveres": 5365.10, "Sodas": 1782.09,
              "Arroz, legumbres y papitas": 2650.11, "Envases": 1047.90, "Gas": 2184.48},
    "costo_total": 25367.57, "utilidad_bruta": 23455.70,
    "gastos": {"Salarios": 4912.39, "CSS": 996.24, "Alquiler": 2150.00, "Electricidad": 1421.60,
               "Teléfono e internet": 76.35, "Agua": 19.76, "Cargos bancarios": 68.15, "Seguros": 149.92,
               "Honorarios": 1399.80, "Atención al cliente": 453.66, "Atención al empleado": 453.66,
               "Faltantes y sobrantes": -752.45, "Donación": 765.00, "Gasolina": 229.51,
               "Intereses de préstamos": 398.00, "Impuestos": 102.00, "Depreciación": 1012.30,
               "Varios": 15.00, "Fletes y acarreos": 60.00, "Gasto de ITBMS": 38.71, "Impresos y materiales": 11.58,
               "Reparación freidora": 246.00, "Reparación equipo informático": 17.42,
               "Reparación equipo de oficina": 23.52, "Reparación equipo rodante": 153.43,
               "Reparación oficina/local": 25.00, "Gastos médicos": 175.88, "Papelería": 5.00,
               "Publicidad y marketing": 250.00, "Uniformes": 19.99, "Útiles de aseo": 208.60},
    "total_gastos": 15106.02, "utilidad_neta": 8349.68,
}

# ------------------------------------------------------------------------------------------------ INSUMOS
# clave: (nombre, unidad, categoría contadora, columna de pago en efectivo, presentación, contenido, precio)
INSUMOS = {
    "chuleta":   ("Chuleta de cerdo", "g", "Carnes", "costo_carnes", "Caja 10 kg", 10000, 44.80),
    "costilla":  ("Costilla de cerdo", "g", "Carnes", "costo_carnes", "Caja 10 kg", 10000, 55.00),
    "res":       ("Carne de res", "g", "Carnes", "costo_carnes", "Caja 10 kg", 10000, 80.00),
    "cerdo":     ("Pernil / lomo de cerdo", "g", "Carnes", "costo_carnes", "Caja 10 kg", 10000, 65.00),
    "pollo":     ("Pollo", "g", "Pollo", "costo_carnes", "Bolsa 10 kg", 10000, 41.00),
    "pescado":   ("Filete de pescado", "g", "Mariscos", "costo_carnes", "Caja 5 kg", 5000, 25.00),
    "aceite":    ("Aceite vegetal", "ml", "Víveres", "costo_viveres", "Caneca 18.9 L", 18900, 28.00),
    "sazon":     ("Sazonadores (consomé, caldo, ajo)", "g", "Víveres", "costo_viveres", "Caja 1 kg", 1000, 12.00),
    "vegetales": ("Vegetales (cebolla, ají, apio, culantro)", "g", "Víveres", "costo_viveres", "Saco 10 kg", 10000, 18.00),
    "desayuno":  ("Insumos de desayuno y cafetería", "und", "Víveres", "costo_viveres", "Lote de $1", 1, 1.00),
    "soda":      ("Soda lata", "und", "Sodas", "costo_viveres", "Caja 12", 12, 7.25),
    "arroz":     ("Arroz", "g", "Arroz, legumbres y papitas", "costo_viveres", "Bulto 100 lb", 45359.2, 31.70),
    "papitas":   ("Papitas congeladas", "g", "Arroz, legumbres y papitas", "costo_viveres", "Caja 10 kg", 10000, 35.00),
    "platano":   ("Plátano / yuca", "g", "Arroz, legumbres y papitas", "costo_viveres", "Saco 20 kg", 20000, 30.00),
    "lentejas":  ("Lentejas / porotos", "g", "Arroz, legumbres y papitas", "costo_viveres", "Saco 25 lb", 11339.8, 22.00),
    "fiambrera": ("Fiambrera 8x8", "und", "Envases", "costo_viveres", "Bulto 200", 200, 13.00),
    "vaso":      ("Vaso #16 con tapa", "und", "Envases", "costo_viveres", "Caja 1000", 1000, 41.50),
}
CATEGORIAS_COMPRA = ["Carnes", "Pollo", "Mariscos", "Víveres", "Sodas", "Arroz, legumbres y papitas", "Envases"]

# ------------------------------------------------------------------------------------------------ RECETAS
# Por porción (cantidades crudas). Los acompañamientos (taza de arroz, papitas, soda, lentejas…) se venden en el
# POS como líneas propias a precio simbólico, así que los combos llevan solo la proteína.
RECETAS = {
    "COMBO01": [("pollo", 300), ("sazon", 4)],
    "COMBO09": [("pollo", 300), ("sazon", 4)],
    "ORDEN03": [("pollo", 1200), ("sazon", 15)],
    "COMBO07": [("res", 200), ("chuleta", 150), ("pollo", 200), ("sazon", 6)],
    "COMPL07": [("pescado", 155), ("aceite", 25), ("sazon", 3)],          # ficha: 5.12 lb = 15 filetes
    "COMBO03": [("chuleta", 290), ("aceite", 20)],                         # producción semanal: 290 g
    "PROMO02": [("pollo", 1200), ("sazon", 15)],
    "PROMO01": [("pollo", 600), ("sazon", 8)],
    "COMBO04": [("chuleta", 580), ("aceite", 30)],
    "ORDEN02": [("pollo", 600), ("sazon", 8)],
    "COMBO05": [("costilla", 400), ("sazon", 5)],
    "BEBID02": [("vaso", 1)],                                              # chicha: el vaso
    "COMPL26": [("costilla", 300), ("sazon", 5)],
    "COMPL01": [("cerdo", 170), ("sazon", 4), ("vegetales", 20)],           # ficha lomo: porción 126 g servida
    "COMPL03": [("cerdo", 260), ("sazon", 4)],                             # ficha pernil: porción 204 g servida
    "ORDEN01": [("pollo", 300), ("sazon", 4)],
    "COMBO02": [("res", 300), ("aceite", 20)],
    "BEBID01": [("soda", 1)],
    "COMBO08": [("res", 250), ("vegetales", 40)],
    "SOPAS04": [("pollo", 150), ("vegetales", 80), ("arroz", 60), ("sazon", 5)],
    "COMPL17": [("pollo", 250), ("vegetales", 40), ("sazon", 5)],          # ficha pollo guisado
    "COMPL08": [("arroz", 90), ("pollo", 110), ("vegetales", 30), ("aceite", 10)],
    "COMPL20": [("res", 180), ("vegetales", 40)],
    "COMPL09": [("arroz", 90), ("pollo", 40), ("cerdo", 40), ("res", 40), ("aceite", 10)],
    "SOPAS06": [("res", 150), ("vegetales", 80), ("arroz", 60), ("sazon", 5)],
    "COMPL23": [("res", 180), ("vegetales", 40), ("sazon", 5)],
    "ACOMP01": [("papitas", 150), ("aceite", 15)],
    "ACOMP10": [("arroz", 60)],
    "ACOMP11": [("lentejas", 40)],
    "ACOMP12": [("lentejas", 40)],
    "ACOMP04": [("vegetales", 80)],
    "SOPAS03": [("pollo", 150), ("vegetales", 80), ("sazon", 5)],
    "SOPAS05": [("res", 150), ("vegetales", 80), ("sazon", 5)],
    "ORDEN05": [("chuleta", 290)],
    "ORDEN06": [("costilla", 400)],
    "COMBO06": [("pollo", 250), ("aceite", 20)],
    "COMPL02": [("res", 180), ("vegetales", 30)],        # lengua
    "COMPL21": [("res", 200), ("vegetales", 40)],        # mondongo
    "COMPL10": [("cerdo", 100), ("arroz", 90)],          # arroz con puerco
    "COMPL33": [("cerdo", 200), ("vegetales", 30)],      # puerco liso (ficha)
    "COMPL15": [("res", 200)],                           # bistec de cinta
    "COMPL11": [("res", 150), ("vegetales", 20)],        # bolita de carne
    "COMPL14": [("res", 180), ("vegetales", 40)],        # bistec encebollado
    "COMPL32": [("pollo", 200), ("vegetales", 40)],      # pollo a la cantonesa
    "COMPL34": [("pollo", 200), ("aceite", 10)],         # pechuga al ajillo
    "COMPL27": [("pollo", 300), ("sazon", 5)],           # pollo al horno (ficha)
    "COMPL28": [("pollo", 200), ("aceite", 10)],         # pechuga a la parmesana
    "COMPL05": [("pollo", 180), ("vegetales", 30)],      # pechuga salteada
    "ORDEN04": [("cerdo", 100)],                         # orden de chorizo
    "ACOMP03": [("platano", 120), ("aceite", 10)],       # patacones
    "ACOMP02": [("platano", 150), ("aceite", 10)],       # yuca frita
}
# Desayunos, cafetería y bebidas que el POS ya trae COSTEADOS: su receta es el costo unitario real del reporte
# (insumo «Insumos de desayuno y cafetería», 1 unidad = $1). Se excluyen los que ya tienen receta arriba.
DESAYUNO_POR_COSTO_POS = True
# Platos que llevan fiambrera cuando salen para llevar (extra EMPAQUE, canal LLEVAR)
CON_FIAMBRERA = ("COMBO", "ORDEN", "PROMO", "COMPL")
PCT_PLATOS_LLEVAR = 35.0

# ------------------------------------------------------------------------------------------------ PLANILLA
# 6 colaboradores, 2 quincenas, solo horas regulares: salario bruto del mes = 4 912.39 (contadora).
EMPLEADOS = [  # (nombre, apellido, puesto, salario por hora, horas 1ª quincena, horas 2ª quincena, contrato)
    ("María", "Rodríguez", "Cocinera jefe", 5.25, 96, 96, "INDEFINIDO"),
    ("Carlos", "Méndez", "Cocinero", 4.50, 96, 96, "INDEFINIDO"),
    ("Yaritza", "Castillo", "Cajera", 4.00, 96, 96, "INDEFINIDO"),
    ("José", "Batista", "Parrillero", 4.25, 96, 96, "INDEFINIDO"),
    ("Ana", "Herrera", "Ayudante de cocina", 3.82, 96, 96, "DEFINIDO"),
    ("Luis", "Ortega", "Ayudante / despacho", 3.80, 96, 94.25, "DEFINIDO"),
]

# ------------------------------------------------------------------------------------------------ GASTOS
# (fecha, canal, beneficiario, monto, tipo de gasto). Montos de la contadora; canal y fecha son supuestos.
GASTOS = [
    ("2025-09-01", "cheque", "Inmobiliaria Atrio", 2150.00, "Alquiler"),
    ("2025-09-10", "cheque", "Despacho contable", 1399.80, "Honorarios"),
    ("2025-09-12", "cheque", "Aseguradora", 149.92, "Seguros"),
    ("2025-09-15", "cheque", "Caja de Seguro Social", 996.24, "CSS (cuota patronal)"),
    ("2025-09-20", "cheque", "Fundación (donación)", 765.00, "Donación"),
    ("2025-09-25", "cheque", "Banco (intereses préstamo)", 398.00, "Intereses de préstamos"),
    ("2025-09-28", "cheque", "Municipio / DGI", 102.00, "Impuestos"),
    ("2025-09-15", "yappy", "Naturgy", 1421.60, "Luz (electricidad)"),
    ("2025-09-18", "yappy", "IDAAN", 19.76, "Agua"),
    ("2025-09-12", "tarjeta", "Cable & Wireless", 76.35, "Internet / Teléfono"),
    ("2025-09-30", "tarjeta", "Banco (cargos)", 68.15, "Cargos bancarios"),
    ("2025-09-08", "efectivo:otros", "Distribuidora de gas", 2184.48, "Gas"),
    ("2025-09-14", "efectivo:combustible", "Estación de servicio", 229.51, "Gasolina"),
    ("2025-09-16", "efectivo:otros", "Atención al cliente", 453.66, "Atención al cliente"),
    ("2025-09-26", "efectivo:atencion_empleados", "Atención al empleado", 453.66, "Atención al empleado"),
    ("2025-09-05", "efectivo:otros", "Varios", 15.00, "Varios"),
    ("2025-09-06", "efectivo:otros", "Transporte de mercancía", 60.00, "Fletes y acarreos"),
    ("2025-09-30", "tarjeta", "DGI (ITBMS)", 38.71, "Gasto de ITBMS"),
    ("2025-09-09", "efectivo:otros", "Librería", 11.58, "Impresos y materiales"),
    ("2025-09-11", "efectivo:reparaciones_mantenimiento", "Técnico de freidoras", 246.00, "Reparación freidora"),
    ("2025-09-13", "efectivo:reparaciones_mantenimiento", "Soporte informático", 17.42, "Reparación equipo informático"),
    ("2025-09-17", "efectivo:reparaciones_mantenimiento", "Taller de oficina", 23.52, "Reparación equipo de oficina"),
    ("2025-09-19", "efectivo:reparaciones_mantenimiento", "Taller mecánico", 153.43, "Reparación equipo rodante"),
    ("2025-09-21", "efectivo:reparaciones_mantenimiento", "Mantenimiento local", 25.00, "Reparación oficina/local"),
    ("2025-09-23", "efectivo:medicamentos", "Farmacia / clínica", 175.88, "Gastos médicos"),
    ("2025-09-24", "efectivo:otros", "Papelería", 5.00, "Papelería"),
    ("2025-09-10", "tarjeta", "Redes sociales", 250.00, "Publicidad y marketing"),
    ("2025-09-27", "efectivo:otros", "Uniformes", 19.99, "Uniformes"),
    ("2025-09-29", "efectivo:otros", "Útiles de aseo", 208.60, "Útiles de aseo"),
]
REPARTO_COBRO = {"efectivo": 5053.14, "yappy": 581.52, "visa_mastercard": 4527.12}  # ventas 01–07/11 (real)
SOBRANTE_MES = 752.45   # «Faltantes y sobrantes» de la contadora (−752.45 = sobrante neto)
DIAS_INVENTARIO = 7     # el inventario inicial cubre 7 días de consumo teórico
FECHAS_COMPRA = ("2025-09-01", "2025-09-08", "2025-09-15", "2025-09-22")

SUPUESTOS = [
    ("Ventas por plato", "Septiembre repite la mezcla por día de la semana del reporte del POS (01/09–07/11/2025), "
                         "escalada para que el total vendido iguale las «ventas no gravadas» de la contadora (42 160.12). "
                         "Cantidades enteras por día (redondeo acumulado)."),
    ("Precios de venta", "Precio de cada plato = total vendido ÷ cantidad en el reporte del POS (redondeado a centavos)."),
    ("Diario de caja", "Cobro diario = ventas por plato del día, repartido como las ventas reales del 01–07/11 "
                       "(efectivo 49.7 %, tarjeta 44.6 %, Yappy 5.7 %). Sobrante de caja del mes = 752.45 (contadora)."),
    ("Recetas", "36 platos con receta por porción (proteína según producción semanal y fichas Baño María); los "
                "combos llevan solo la proteína porque arroz, papitas y sodas se venden como líneas propias en el POS."),
    ("Empaques", f"Fiambrera en combos, órdenes y platos completos cuando salen para llevar: {PCT_PLATOS_LLEVAR:g} % de los platos."),
    ("Precios de insumos", "Constantes en el mes: pedido del 30/10/2025 (aceite 28, soda 7.25 la caja, arroz 31.70, "
                           "envases) y producción semanal (chuleta 4.48 $/kg, lomo 6.50 $/kg); el resto, estimado."),
    ("Compras", "Montos por categoría = costo de venta de la contadora (sin gas). Dentro de cada categoría se reparten "
                "según el consumo teórico de cada insumo; 4 compras semanales recibidas y pagadas en efectivo."),
    ("Inventario", f"Inicial = {DIAS_INVENTARIO} días de consumo teórico; el conteo final encuentra lo mismo que el "
                   "inicial (inventario estable), así que el consumo real del mes = compras."),
    ("Planilla", "6 colaboradores ficticios, 2 quincenas de horas regulares; salario bruto = 4 912.39 (contadora). "
                 "La CSS pagada es la de la contadora (996.24)."),
    ("Gastos", "Montos de la contadora; canal de pago y fecha supuestos. La depreciación (1 012.30) no es salida de "
               "caja y no se registra. Los «otros ingresos» (6 663.15) no pasan por el POS."),
]


# ------------------------------------------------------------------------------------------------ helpers
def _dia_semana(texto):
    t = (texto or "").strip().lower()
    for i, pref in enumerate(("lu", "ma", "mi", "ju", "vi", "s", "do")):
        if t.startswith(pref):
            return i
    raise ValueError(texto)


def leer_pos():
    """{codigo: {nombre, qty_dia[0..6], venta, costo}} + metadatos del reporte real del POS."""
    from app.controllers.report_parser import ReportParser

    meta, registros, err = ReportParser.parse_csv(CSV_POS)
    if err:
        raise RuntimeError(err)
    pos = {}
    for r in registros:
        p = pos.setdefault(r["code"], {"nombre": r["desc"].strip(), "qty_dia": [0.0] * 7, "venta": 0.0, "costo": 0.0})
        p["qty_dia"][_dia_semana(r["day"])] += r["qty"]
        p["venta"] += r["total_venta"]
        p["costo"] += r["total_costo"]
    return meta, registros, pos


def _ocurrencias(desde, hasta):
    occ = [0] * 7
    d = desde
    while d <= hasta:
        occ[d.weekday()] += 1
        d += datetime.timedelta(days=1)
    return occ


@dataclass
class PlanMes:
    platos: dict = field(default_factory=dict)        # codigo -> {nombre, precio}
    ventas: dict = field(default_factory=dict)        # fecha -> {codigo: cantidad}
    diario: dict = field(default_factory=dict)        # fecha -> {efectivo, yappy, visa_mastercard, sobrante, total}
    consumo: dict = field(default_factory=dict)       # insumo -> cantidad teórica del mes (base)
    precio_u: dict = field(default_factory=dict)      # insumo -> costo por unidad base
    compras: dict = field(default_factory=dict)       # insumo -> monto del mes
    inicial: dict = field(default_factory=dict)       # insumo -> cantidad inicial (= final contada)
    planilla: list = field(default_factory=list)      # [(empleado, quincena, horas, bruto)]
    recetas: dict = field(default_factory=dict)       # codigo -> [(insumo, cantidad por porción)]
    factor_escala: float = 1.0

    @property
    def total_platos(self):
        return sum(self.platos[c]["precio"] * q for dia in self.ventas.values() for c, q in dia.items())

    def total_por_codigo(self):
        t = defaultdict(int)
        for dia in self.ventas.values():
            for c, q in dia.items():
                t[c] += q
        return dict(t)


def recetas_mes(pos):
    """RECETAS + los artículos con costo en el POS (desayunos/cafetería), con su costo unitario real."""
    rec = dict(RECETAS)
    if DESAYUNO_POR_COSTO_POS:
        for c, p in pos.items():
            qty = sum(p["qty_dia"])
            if c not in rec and p["costo"] > 0 and qty > 0 and not c.startswith(("BEBID01", "PROMO")):
                rec[c] = [("desayuno", round(p["costo"] / qty, 4))]
    return rec


def plan_mes():
    """Todo el mes calculado en Python puro (sin la app)."""
    meta, _regs, pos = leer_pos()
    desde = datetime.datetime.strptime(meta["desde"], "%d/%m/%Y").date()
    hasta = datetime.datetime.strptime(meta["hasta"], "%d/%m/%Y").date()
    occ = _ocurrencias(desde, hasta)
    dias = [datetime.date(ANIO, MES, d) for d in range(1, calendar.monthrange(ANIO, MES)[1] + 1)]

    plan = PlanMes()
    for cod, p in pos.items():
        qty = sum(p["qty_dia"])
        if qty > 0 and p["venta"] > 0:
            plan.platos[cod] = {"nombre": p["nombre"], "precio": round(p["venta"] / qty, 2)}

    # Esperado sin escalar: promedio por día de la semana
    esperado = {c: [pos[c]["qty_dia"][d.weekday()] / occ[d.weekday()] for d in dias] for c in plan.platos}
    bruto = sum(plan.platos[c]["precio"] * sum(v) for c, v in esperado.items())
    plan.factor_escala = CONTADORA["ventas_no_gravadas"] / bruto
    for d in dias:
        plan.ventas[d.isoformat()] = {}
    for c, serie in esperado.items():
        acum, anterior = 0.0, 0
        for d, x in zip(dias, serie):
            acum += x * plan.factor_escala
            q = int(math.floor(acum + 0.5)) - anterior   # redondeo acumulado: el total del mes queda redondeado
            anterior += q
            if q:
                plan.ventas[d.isoformat()][c] = q

    # Diario de caja: cobro = ventas por plato; sobrante repartido en centavos
    total_reparto = sum(REPARTO_COBRO.values())
    sobr_cent = int(round(SOBRANTE_MES * 100))
    for i, d in enumerate(dias):
        f = d.isoformat()
        venta = round(sum(plan.platos[c]["precio"] * q for c, q in plan.ventas[f].items()), 2)
        yappy = round(venta * REPARTO_COBRO["yappy"] / total_reparto, 2)
        tarjeta = round(venta * REPARTO_COBRO["visa_mastercard"] / total_reparto, 2)
        efectivo = round(venta - yappy - tarjeta, 2)
        sobrante = (sobr_cent // len(dias) + (1 if i < sobr_cent % len(dias) else 0)) / 100
        plan.diario[f] = {"venta_platos": venta, "efectivo": efectivo, "yappy": yappy, "visa_mastercard": tarjeta,
                          "sobrante": sobrante, "total": round(venta + sobrante, 2)}

    # Consumo teórico (ingredientes + fiambreras de los platos para llevar)
    totales = plan.total_por_codigo()
    for k, (_n, _u, _cat, _col, _pres, contenido, precio) in INSUMOS.items():
        plan.precio_u[k] = precio / contenido
        plan.consumo[k] = 0.0
    plan.recetas = recetas_mes(pos)
    for c, q in totales.items():
        for ins, cant in plan.recetas.get(c, []):
            plan.consumo[ins] += cant * q
        if c.startswith(CON_FIAMBRERA) and c in plan.platos:
            plan.consumo["fiambrera"] += q * PCT_PLATOS_LLEVAR / 100

    # Compras: montos de la contadora por categoría, repartidos según el consumo teórico valorado
    for cat in CATEGORIAS_COMPRA:
        miembros = [k for k, v in INSUMOS.items() if v[2] == cat]
        valor = {k: plan.consumo[k] * plan.precio_u[k] for k in miembros}
        total = sum(valor.values())
        cents = int(round(CONTADORA["costo"][cat] * 100))
        asignado = 0
        for i, k in enumerate(miembros):
            parte = cents - asignado if i == len(miembros) - 1 else int(round(cents * valor[k] / total))
            asignado += parte
            plan.compras[k] = parte / 100
    for k in INSUMOS:
        plan.inicial[k] = round(plan.consumo[k] * DIAS_INVENTARIO / len(dias), 3)

    for nom, ape, _puesto, tarifa, h1, h2, _c in EMPLEADOS:
        for q, h in ((1, h1), (2, h2)):
            plan.planilla.append((f"{nom} {ape}", q, h, round(h * tarifa, 2)))
    return plan


# ------------------------------------------------------------------------------------------------ construir
def _ins(db, sql, params=()):
    return db.execute_query(sql, params).lastrowid


def construir(db, plan=None, procesar=True):
    """Crea el mes completo en `db`. Devuelve un SimpleNamespace con ids y el plan."""
    from app.controllers.kardex_controller import KardexController
    from app.controllers.restaurante_controller import RestauranteController
    from app.controllers.report_parser import ReportParser
    from app.views.modulos.conteo_inventario import _registrar_ajuste_kardex, guardar_costo_conteo

    plan = plan or plan_mes()
    e = SimpleNamespace(plan=plan, insumo={}, pres={}, plato={})
    RestauranteController(db).guardar(NOMBRE_RESTAURANTE, sucursal=SUCURSAL)
    db.execute_query("UPDATE costeo_config SET valor=? WHERE clave='pct_platos_llevar'", (str(PCT_PLATOS_LLEVAR),))

    unidades = {}
    for nombre, ab in (("Gramo", "g"), ("Mililitro", "ml"), ("Unidad", "und")):
        r = db.fetch_one("SELECT id FROM unidades_medida WHERE abreviatura=?", (ab,))
        unidades[ab] = r[0] if r else _ins(db, "INSERT INTO unidades_medida (nombre, abreviatura) VALUES (?,?)", (nombre, ab))
    cats = {}
    for cat in CATEGORIAS_COMPRA:
        cats[cat] = _ins(db, "INSERT INTO categorias_insumos (codigo, nombre) VALUES (?,?)", (cat[:3].upper(), cat))

    # Insumos con su stock y costo inicial (= precio constante del mes) y presentación de compra
    for k, (nombre, u, cat, _col, pres, contenido, precio) in INSUMOS.items():
        e.insumo[k] = _ins(db, "INSERT INTO insumos (nombre, unidad_base_id, categoria_id, stock_actual, costo_unitario, "
                               "codigo) VALUES (?,?,?,?,?,?)",
                           (nombre, unidades[u], cats[cat], plan.inicial[k], plan.precio_u[k], k.upper()))
        e.pres[k] = _ins(db, "INSERT INTO presentaciones_compra (insumo_id, nombre, cantidad_contenido, precio_compra, "
                             "costo_unitario_calculado) VALUES (?,?,?,?,?)",
                         (e.insumo[k], pres, contenido, precio, precio / contenido))

    # Conteo de apertura (31/08) con el costo a esa fecha
    e.conteo_inicial = _ins(db, "INSERT INTO conteos_inventario (fecha, descripcion, estado) "
                                "VALUES ('2025-08-31','Conteo de apertura','CERRADO')")
    for k in INSUMOS:
        _ins(db, "INSERT INTO detalle_conteo_inventario (conteo_id, insumo_id, stock_teorico, cantidad_contada, "
                 "diferencia, aprobado) VALUES (?,?,?,?,0,1)", (e.conteo_inicial, e.insumo[k], plan.inicial[k], plan.inicial[k]))
    guardar_costo_conteo(db, e.conteo_inicial)

    # Menú (todos los platos del POS) y recetas
    for cod, p in plan.platos.items():
        e.plato[cod] = _ins(db, "INSERT INTO menu_items (codigo, nombre, precio_venta, es_preparado) VALUES (?,?,?,1)",
                            (cod, p["nombre"].title(), p["precio"]))
    for cod, lineas in plan.recetas.items():
        for ins, cant in lineas:
            _ins(db, "INSERT INTO recetas (menu_item_id, insumo_id, cantidad_necesaria, unidad_id) VALUES (?,?,?,?)",
                 (e.plato[cod], e.insumo[ins], cant,
                  db.fetch_one("SELECT unidad_base_id FROM insumos WHERE id=?", (e.insumo[ins],))[0]))
    e.c_fiambrera = _ins(db, "INSERT INTO menu_items (codigo, nombre, precio_venta, es_preparado, es_componente) "
                             "VALUES ('EMP-8X8','Fiambrera para llevar',0,1,1)")
    _ins(db, "INSERT INTO recetas (menu_item_id, insumo_id, cantidad_necesaria) VALUES (?,?,1)", (e.c_fiambrera, e.insumo["fiambrera"]))
    for cod in plan.platos:
        if cod.startswith(CON_FIAMBRERA):
            _ins(db, "INSERT INTO plato_extras (menu_item_id, componente_id, cantidad_porciones, tipo, canal) "
                     "VALUES (?,?,1,'EMPAQUE','LLEVAR')", (e.plato[cod], e.c_fiambrera))

    # Reporte real del POS (para el presupuesto)
    meta, registros, _ = ReportParser.parse_csv(CSV_POS)
    e.reporte = db.guardar_reporte_mensual(meta, registros) if hasattr(db, "guardar_reporte_mensual") else None

    # Compras semanales (recibidas con la API real) y su pago en efectivo
    kardex = KardexController(db)
    e.proveedor = _ins(db, "INSERT INTO proveedores (nombre) VALUES ('Proveedores varios (pedido semanal)')")
    e.compras = []
    for i, fecha in enumerate(FECHAS_COMPRA):
        lineas = []
        for k, (_n, _u, cat, col, _p, contenido, precio) in INSUMOS.items():
            cents = int(round(plan.compras[k] * 100))
            parte = (cents // 4 + (cents % 4 if i == 3 else 0)) / 100
            if parte > 0:
                lineas.append((k, parte / precio, precio, parte, col))
        total = round(sum(x[3] for x in lineas), 2)
        cid = _ins(db, "INSERT INTO compras (proveedor_id, fecha_compra, total, tipo_pago) VALUES (?,?,?,'CONTADO')",
                   (e.proveedor, fecha, total))
        recibir = {}
        for k, cant, precio, monto, _col in lineas:
            det = _ins(db, "INSERT INTO detalle_compras (compra_id, presentacion_id, cantidad, precio_unitario, subtotal) "
                           "VALUES (?,?,?,?,?)", (cid, e.pres[k], cant, precio, monto))
            recibir[det] = cant
        if procesar:
            kardex.recibir_compra(cid, recibir)
        por_col = defaultdict(float)
        for _k, _c, _p, monto, col in lineas:
            por_col[col] += monto
        pe = _ins(db, "INSERT INTO pagos_efectivo (fecha, proveedor, descripcion, total, costo_viveres, costo_carnes) "
                      "VALUES (?,?,?,?,?,?)", (fecha, "Proveedores varios", f"Pago compra #{cid}", total,
                                              round(por_col["costo_viveres"], 2), round(por_col["costo_carnes"], 2)))
        for col, monto in por_col.items():
            _ins(db, "INSERT INTO detalle_pagos_efectivo (pago_efectivo_id, categoria, monto) VALUES (?,?,?)",
                 (pe, col, round(monto, 2)))
        e.compras.append(cid)

    # Ventas diarias (Kardex) y diario de caja
    e.registros = []
    from app.utils.diario_ventas_calc import total_ventas_diario
    for f, ventas in plan.ventas.items():
        rid = _ins(db, "INSERT INTO registro_ventas_diarias (fecha) VALUES (?)", (f,))
        for cod, q in ventas.items():
            _ins(db, "INSERT INTO detalle_ventas_diarias (registro_diario_id, menu_item_id, cantidad) VALUES (?,?,?)",
                 (rid, e.plato[cod], q))
        if procesar:
            kardex.procesar_ventas_diarias(rid)
        e.registros.append(rid)
        d = plan.diario[f]
        total = total_ventas_diario(yappy=d["yappy"], visa_mastercard=d["visa_mastercard"], efectivo=d["efectivo"],
                                    sobrante=d["sobrante"])
        _ins(db, "INSERT INTO diario_ventas (fecha, total_ventas, yappy, visa_mastercard, efectivo, sobrante) "
                 "VALUES (?,?,?,?,?,?)", (f, round(total, 2), d["yappy"], d["visa_mastercard"], d["efectivo"], d["sobrante"]))

    # Conteo de cierre (30/09): se cuenta lo mismo que había al inicio; la diferencia se ajusta en el Kardex
    e.conteo_final = _ins(db, "INSERT INTO conteos_inventario (fecha, descripcion, estado) "
                              "VALUES ('2025-09-30','Conteo de cierre de septiembre','CERRADO')")
    for k in INSUMOS:
        stock = db.fetch_one("SELECT stock_actual FROM insumos WHERE id=?", (e.insumo[k],))[0]
        dif = round(plan.inicial[k] - stock, 4)
        det = _ins(db, "INSERT INTO detalle_conteo_inventario (conteo_id, insumo_id, stock_teorico, cantidad_contada, "
                       "diferencia, aprobado) VALUES (?,?,?,?,?,1)", (e.conteo_final, e.insumo[k], stock, plan.inicial[k], dif))
        if procesar and dif:
            _registrar_ajuste_kardex(db, e.insumo[k], dif, e.conteo_final, "Merma y consumo no explicado por recetas")
            db.execute_query("UPDATE detalle_conteo_inventario SET ajuste_aplicado=1 WHERE id=?", (det,))
    guardar_costo_conteo(db, e.conteo_final)

    # Planilla: 6 colaboradores, 2 quincenas; pago en efectivo del bruto de cada quincena
    e.suc = db.fetch_one("SELECT id FROM sucursales WHERE es_principal=1")[0]
    e.empleados = []
    for nom, ape, puesto, tarifa, _h1, _h2, contrato in EMPLEADOS:
        e.empleados.append(_ins(db, "INSERT INTO empleados (nombre, apellido, puesto, salario_hora, tipo_contrato, "
                                    "sucursal_id, fecha_ingreso) VALUES (?,?,?,?,?,?, '2024-01-15')",
                                (nom, ape, puesto, tarifa, contrato, e.suc)))
    e.periodos = []
    for q, (ini, fin) in enumerate((("2025-09-01", "2025-09-15"), ("2025-09-16", "2025-09-30")), 1):
        per = _ins(db, "INSERT INTO periodos_pago (nombre, fecha_inicio, fecha_fin) VALUES (?,?,?)",
                   (f"{'1ra' if q == 1 else '2da'} quincena septiembre 2025", ini, fin))
        e.periodos.append(per)
        bruto_q = 0.0
        for emp, (_n, _a, _p, tarifa, h1, h2, _c) in zip(e.empleados, EMPLEADOS):
            horas = h1 if q == 1 else h2
            _ins(db, "INSERT INTO horas_empleado (empleado_id, periodo_id, horas_regulares) VALUES (?,?,?)", (emp, per, horas))
            bruto_q += round(horas * tarifa, 2)
        _ins(db, "INSERT INTO pagos_efectivo (fecha, proveedor, descripcion, total, planilla) VALUES (?,?,?,?,?)",
             (fin, "Planilla", f"Pago {q}ª quincena (salario bruto)", round(bruto_q, 2), round(bruto_q, 2)))

    # Gastos del mes por canal
    tarjeta = _ins(db, "INSERT INTO tarjetas_credito (numero, tipo, banco) VALUES ('4321','VISA','Banistmo')")
    yappy = _ins(db, "INSERT INTO yappy_cuentas (nombre, numero) VALUES ('Italos','6000-0000')")
    for n, (fecha, canal, benef, monto, tipo) in enumerate(GASTOS, 1):
        if canal == "cheque":
            _ins(db, "INSERT INTO chequera (fecha, no_ck, nombre_cheque, monto, tipo_gasto) VALUES (?,?,?,?,?)",
                 (fecha, str(500 + n), benef, monto, tipo))
        elif canal == "yappy":
            _ins(db, "INSERT INTO transacciones_yappy (yappy_id, fecha, proveedor, monto, tipo_gasto) VALUES (?,?,?,?,?)",
                 (yappy, fecha, benef, monto, tipo))
        elif canal == "tarjeta":
            _ins(db, "INSERT INTO transacciones_tarjeta (tarjeta_id, fecha, comercio, tipo_transaccion, monto, tipo_gasto) "
                     "VALUES (?,?,?,'COMPRA',?,?)", (tarjeta, fecha, benef, monto, tipo))
        else:
            col = canal.split(":")[1]
            pe = _ins(db, f"INSERT INTO pagos_efectivo (fecha, proveedor, total, {col}) VALUES (?,?,?,?)",
                      (fecha, benef, monto, monto))
            _ins(db, "INSERT INTO detalle_pagos_efectivo (pago_efectivo_id, categoria, monto, tipo_gasto) VALUES (?,?,?,?)",
                 (pe, col, monto, tipo))
    return e


# Presupuesto real del cliente (PRESUPUESTO MAYO 2024 resultado.xlsx, columna «SEGÚN CANT ENERO 24»)
GASTOS_PRESUPUESTO = {"Alquiler": 2800.00, "Luz (electricidad)": 1700.00, "Honorarios": 1500.00,
                      "CSS (cuota patronal)": 943.60}


def preparar_presupuesto(db, e):
    """Presupuesto de septiembre con el diálogo real (requiere Qt): compras desde el reporte POS real,
    planilla de los 6 colaboradores y gastos fijos del presupuesto del cliente. Vincula las compras del mes."""
    from PyQt5.QtCore import Qt

    from app.views.modulos.presupuestos import (CrearPresupuestoDialog, _guardar_fila_planilla,
                                                recalcular_total_gastos, recalcular_total_planilla)

    rep_id = db.fetch_one("SELECT MAX(id) FROM reportes_ventas")[0]
    dlg = CrearPresupuestoDialog(db)
    dlg.cmb_mes.setCurrentText(str(MES))
    dlg.spin_anio.setValue(ANIO)
    for i in range(dlg.list_reportes.count()):
        item = dlg.list_reportes.item(i)
        if item.data(Qt.UserRole) == rep_id:
            item.setCheckState(Qt.Checked)
    dlg.generar_presupuesto()
    pid = dlg.nuevo_presupuesto_id
    for emp, (nom, ape, _p, tarifa, h1, h2, _c) in zip(e.empleados, EMPLEADOS):
        _guardar_fila_planilla(db, pid, {"empleado_id": emp, "empleado_nombre": f"{nom} {ape}", "salario_hora": tarifa,
                                         "horas_regulares": h1 + h2})
    recalcular_total_planilla(db, pid)
    for concepto, monto in GASTOS_PRESUPUESTO.items():
        db.execute_query("INSERT INTO detalle_presupuesto_gastos (presupuesto_id, concepto, monto) VALUES (?,?,?)",
                         (pid, concepto, monto))
    recalcular_total_gastos(db, pid)
    db.execute_query(f"UPDATE compras SET presupuesto_id=? WHERE id IN ({','.join('?' * len(e.compras))})",
                     (pid, *e.compras))
    e.presupuesto = pid
    return pid
