# Demostración: septiembre 2025 completo y verificable

Un mes completo del restaurante, con **datos reales del cliente** y lo que faltaba completado con **supuestos
explícitos**, donde cada cálculo de la app se puede comprobar:

- **Automáticamente:** `tests/e2e/test_mes_completo_sep2025.py` (12 pruebas) y `tests/e2e/test_libro_verificacion.py`.
- **A mano:** `docs/demo_sep2025/Verificacion_Septiembre_2025.xlsx`, un libro con **fórmulas de Excel**. Sus 68
  comparaciones contra la app dan **diferencia 0**, y la utilidad de la contadora se reconstruye desde la de la app.
- **En la app:** la base demo y el nuevo **Rentabilidad → Cierre de mes**.

## Preparación (5 minutos)

```
python scripts/crear_bd_demo_sep2025.py            # crea C:/temp/italos_demo_sep2025.db
python scripts/libro_verificacion_sep2025.py       # regenera el libro de verificación (opcional)
```

1. Abra la app → en el inicio de sesión, **Restaurante → Abrir otra base de datos…** → `C:/temp/italos_demo_sep2025.db`.
2. Entre como `admin` / `admin123`. El título muestra **«Italos (demo) · Septiembre 2025»**.
3. Tenga a mano el libro `Verificacion_Septiembre_2025.xlsx`.

## Guion de la demostración

| # | Dónde | Qué mostrar | Número | En el libro |
|---|---|---|---|---|
| 1 | **Ventas → Reportes POS** | El reporte real del POS (01/09–07/11/2025) cargado tal cual | 115 códigos, B/. 100,899.98 | — |
| 2 | **Ventas diarias** | 30 días de septiembre por plato | Ventas por plato 42,140.01 | Ventas |
| 3 | **Consolidados → Diario de ventas** | Cobro diario por medio de pago, con el sobrante | Total del mes 42,892.46 | Caja |
| 4 | **Compras** | 4 compras semanales, recibidas | 23,183.09 (= costo de la contadora sin gas) | Inventario |
| 5 | **Inventario → Kardex** (p. ej. Pollo) | Compra (+), ventas del día (−), ajuste del conteo | Stock final = stock inicial | Consumo teórico / Inventario |
| 6 | **Toma de Inventario** | Conteo de apertura (31/08) y de cierre (30/09) | Inventario 3,679.95 al inicio y al final | Inventario |
| 7 | **Costo de Platos** (septiembre 2025) | Costo por plato e indirectos | Combo 1: 1.28 (300 g de pollo + sazón) | Costo por plato |
| 8 | **Planilla** | 6 colaboradores, 2 quincenas | Bruto 4,912.39 (contadora) · devengado 6,575.76 | Planilla |
| 9 | **Consolidados** (cheques, Yappy, tarjeta, efectivo) | Gastos del mes por canal y tipo | 29 tipos de gasto | Gastos |
| 10 | **Presupuestos → Control** | Presupuesto (desde el POS + planilla + gastos del presupuesto del cliente) contra lo ejecutado | Compras ejecutadas 23,183.09 | — |
| 11 | **Rentabilidad → Estado de Resultados** | P&L del mes | Ventas 42,892.46 · costo 23,183.09 · gastos 17,030.65 · **utilidad 2,678.72** | P&L |
| 12 | **Rentabilidad → Cierre de mes** | Las 6 conciliaciones en ✓ | Ver abajo | — |
| 13 | **Libro de verificación → Contadora** | De la utilidad de la app (2,678.72) a la de la contadora (8,349.68) | Diferencia 0 | Contadora |

### Cierre de mes (lo que se le muestra al cliente)

1. **Ventas por plato contra caja:**
   - ventas por plato 42,140.01; cobros 42,140.01;
   - con el sobrante de 752.45, la caja da 42,892.46;
   - **sin explicar: 0.**
2. **Inventario:**
   - inicial 3,679.95 + compras 23,183.09 − final 3,679.95 = **consumo real 23,183.09**;
   - consumo teórico por recetas: 15,771.21;
   - **no explicado: 7,411.88 (32 %)**;
   - cobertura de recetas: 95.6 % de las ventas.

   Explicado por categoría:

   | Categoría | % explicado por recetas |
   |---|---|
   | Pollo | 91.5 % |
   | Sodas | 85.7 % |
   | Víveres | 79.2 % |
   | Mariscos | 76.8 % |
   | Carnes | 47.9 % |
   | Arroz/legumbres/papitas | 46.2 % |
   | Envases | 16.4 % |

   El Kardex cuadra con los conteos.
3. **Compras recibidas contra costo pagado:** 23,183.09 contra 23,183.09; diferencia 0.
4. **Planilla:**
   - bruto 4,912.39 = salarios pagados;
   - cargas patronales calculadas 778.61 contra CSS pagada 996.24;
   - provisiones 884.76;
   - devengado − pagado = 667.13 (pasivo laboral).
5. **Gastos:** 17,030.65; todo clasificado por tipo; sin clasificar 0.
6. **Resultado:** utilidad neta 2,678.72 (6.2 %).

### De la app a la contadora (hoja «Contadora» del libro)

| Concepto | B/. |
|---|---|
| Utilidad neta de la app (base caja) | 2,678.72 |
| + Otros ingresos (no pasan por el POS ni la caja) | 6,663.15 |
| − Depreciación (no es salida de caja) | −1,012.30 |
| + Redondeo de ventas (cantidades enteras por día) | 20.11 |
| **= Utilidad neta de la contadora** | **8,349.68** |

El gas (2,184.48) es costo de venta para la contadora y gasto operativo en la app. El sobrante (752.45) es gasto
negativo para la contadora y venta en la app. Los dos se compensan dentro de la utilidad.

## Datos reales y supuestos

| Dato | Fuente |
|---|---|
| Ventas por plato y precios | **Real:** reporte del POS 01/09–07/11/2025, escalado a las ventas de la contadora (factor 0.9507) |
| Estado de resultados (ventas, costo por categoría, salarios, CSS, gastos) | **Real:** contadora, septiembre 2025 |
| Reparto de cobros (efectivo 49.7 %, tarjeta 44.6 %, Yappy 5.7 %) | **Real:** ventas del 01–07/11 |
| Precios de aceite, sodas, arroz, envases | **Real:** pedido del 30/10/2025 |
| Porciones de chuleta (290 g), pescado (155 g), lomo, pernil | **Real:** producción semanal y fichas Baño María |
| Costos de desayunos y cafetería | **Real:** costo unitario del POS |
| Recetas del resto de platos, precios de pollo/res/costilla/papitas | **Supuesto** |
| Planilla por colaborador (6 personas, horas) | **Supuesto** calibrado al bruto real de 4,912.39 |
| Inventario inicial y final (7 días de consumo) | **Supuesto** |
| Canal y fecha de cada gasto | **Supuesto** (montos reales) |

La lista completa está en la hoja «Supuestos» del libro y en `tests/e2e/escenario_sep2025.py`.

## Hallazgos para conversar con el cliente

1. **32 % del consumo no lo explican las recetas,** sobre todo carnes, arroz/papitas y envases. Con las recetas
   reales del cliente, este indicador pasa a ser la **merma real** del restaurante. Hoy las recetas son supuestas.
2. **Cargas patronales:** la app calcula 778.61 (SS 12.25 % + SE 1.5 % + riesgo 2.10 %), pero la CSS pagada fue
   996.24. Hay que confirmar con la contadora los porcentajes o qué incluye la cuota.
3. **Indirectos por plato (Costo de Platos):**
   - **(a)** la CSS pagada se suma como gasto y otra vez dentro de la planilla devengada;
   - **(b)** las líneas de acompañamiento del POS (taza de arroz, papitas, soda a precio simbólico) cuentan como
     «platos vendidos» y bajan el indirecto por plato.

   Hay que decidir el criterio.
4. **Gas:** la contadora lo trata como costo de venta y la app como gasto. Se puede reclasificar.
5. **Otros ingresos (6,663.15) y depreciación (1,012.30)** no tienen lugar en la app, que trabaja en base caja.

## Brechas que siguen abiertas (próximos pasos)
- Vincular cada compra con su pago. Hoy el cierre los compara por mes.
- Costo de ventas por **categoría de insumo** y no por medio de pago: hoy una compra pagada con cheque cuenta como
  gasto.
- Guardar el Kardex con la **fecha del negocio**. El cierre ya la reconstruye uniendo cada movimiento con su
  venta, compra o conteo.
