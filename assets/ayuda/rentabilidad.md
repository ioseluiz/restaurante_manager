# Rentabilidad

Estado de resultados (P&L) del negocio: **Ventas − Costo de ventas − Gastos = Utilidad neta**. Elija **mes y año** arriba a la derecha (**Mes Actual** vuelve al mes en curso). Tiene tres pestañas:

1. **Estado de Resultados**: el P&L del mes con el **% sobre ventas** de cada línea, tarjetas de resumen, y la variación **vs. el mes anterior** y **vs. el año anterior**. Se puede exportar a CSV.
2. **Desglose de Gastos**: los gastos del mes por categoría (tabla y gráfico) y las compras por categoría de insumo (solo como referencia, no se suman).
3. **Comparativo Anual**: los 12 meses en columnas, con gráfico de la utilidad neta.

## De dónde salen los números

| Concepto | Fuente |
|---|---|
| **Ventas** | Diario de Ventas ([Consolidados](ayuda:consolidados)) |
| **Costo real de ventas** | Pagos en efectivo de víveres, carnes y desayunos ([Consolidados](ayuda:consolidados)) |
| **Costo teórico** | Ventas por plato × costo de los **ingredientes** del plato, calculado igual que en [Costo de Platos](ayuda:costo_platos) (misma fuente de costo de Parámetros, sub-recetas y tandas). Usa las ventas diarias de [Ventas](ayuda:ventas); si no hay, el costo del reporte del POS |
| *Ref.: teórico con extras del plato* | Referencia en gris: suma además acompañamientos y bebida de cada plato, como la pantalla de Costo de Platos. Si la caja también los registra como líneas propias, se cuentan dos veces; por eso la merma usa el teórico sin extras |
| **Gastos** | Pagos por categoría: planilla, honorarios, mantenimiento… |

## Cómo interpretarlo

Comparar el **costo real** con el **teórico** indica la **merma**: si el real es mucho mayor, se está gastando más de lo que las recetas justifican (desperdicio, porciones excesivas, faltantes o recetas desactualizadas).

## Cierre de mes

La pestaña **Cierre de mes** comprueba que los módulos cuadren entre sí en el mes elegido. Cada sección dice cómo se calcula y si cuadra (✓) o hay que revisar (⚠):

1. **Ventas: por plato contra caja.** Las ventas por plato (cantidad × precio) contra el diario de caja. La diferencia debe explicarse con el sobrante, el faltante y los vales.
2. **Inventario: consumo real contra teórico.** Inventario inicial + compras recibidas − inventario final = **consumo real**, contra el **consumo teórico** (lo que el Kardex descontó por las ventas según las recetas). La diferencia es la **merma** o el consumo que las recetas no explican. Se muestra por categoría, junto con la **cobertura de recetas** (% de las ventas que tienen receta). Comprueba también que el Kardex cuadre con los conteos.
3. **Compras recibidas contra costo pagado.** Lo que entró al inventario contra lo pagado como costo de ventas.
4. **Planilla: devengada contra pagada.** Bruto + cargas + provisiones contra salarios y CSS pagados. La diferencia es el pasivo laboral del mes.
5. **Gastos.** Los del estado de resultados contra los clasificados por tipo de gasto.
6. **Resultado.** El estado de resultados del mes.

Necesita **dos tomas de inventario**: una antes del mes (apertura, por ejemplo el último día del mes anterior) y otra dentro del mes (cierre). El inventario se valora con el costo guardado al cerrar cada conteo. **Exportar cierre (Excel)** genera una hoja por sección.

## Antes de empezar

- Registre el **Diario de Ventas** y los **pagos** del mes en Consolidados.
- Para el costo teórico necesita [recetas](ayuda:recetas), insumos con costo y **ventas diarias** por plato.

## Problemas frecuentes

- **Ventas en cero:** falta el Diario de Ventas de ese mes.
- **Costo teórico vacío o muy bajo:** platos sin receta o insumos sin costo.
- **Gastos que no aparecen:** el pago no tiene categoría o tipo de gasto.
