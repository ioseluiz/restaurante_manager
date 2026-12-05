# Toma de Inventario

Sirve para **contar físicamente** las existencias y **corregir el sistema** con la diferencia. Se trabaja por *sesiones* de conteo y tiene dos pestañas:

1. **Ingreso de Cantidades**
2. **Revisión y Aprobación**

## Flujo completo

1. **Nueva Sesión de Conteo**: elija la fecha y las **categorías a incluir** (el contador muestra cuántos insumos entran), escriba una descripción opcional y pulse **Crear y Generar Excel**.
2. Al crear la sesión se genera y abre una **hoja de Excel** para imprimir y contar en papel (botón **Crear y Generar Excel**). **Volver a Generar Excel** la regenera si la perdió.
3. Con la sesión abierta, pulse **Ingresar Conteo** y registre lo contado de cada insumo de una de estas formas (se pueden combinar):
   - escribir la cantidad en la tabla;
   - **escanear** el código (📷 Escanear);
   - **Cargar Excel con cantidades…**: el formato de la sesión ya lleno, ver abajo.

   Al terminar, pulse **Guardar Cantidades**.
4. En **Revisión y Aprobación** compare *sistema vs. contado* y revise las diferencias.
5. Para cada diferencia que quiera corregir, escriba el **motivo** y marque **Aprobar**. Pulse **Aplicar Ajustes y Cerrar Sesión**: solo las líneas aprobadas (con diferencia distinta de cero) ajustan el stock y quedan en el Kardex.

## Cargar el conteo desde el Excel

En lugar de digitar campo por campo, puede llenar el **Excel de la sesión** (el que se genera al crearla o con **Volver a Generar Excel**) y cargarlo:

1. En el Excel, para cada insumo contado:
   - en **Contar en** elija la unidad en que contó (la unidad base o una presentación de compra, por ejemplo «Saco 10 kg»); si la deja vacía se toma la unidad base;
   - escriba la cantidad en **Cant. Física**.

   Deje vacía «Cant. Física» si no contó ese insumo. Guarde el archivo.
2. En la sesión: **Ingresar Conteo → Cargar Excel con cantidades…** y elija el archivo.
3. La tabla se llena con lo leído (las filas cargadas quedan resaltadas), con la unidad elegida y su equivalente en la unidad base. Las filas vacías del Excel **no cambian** lo que ya tenía la tabla (por ejemplo lo escaneado).
4. Un resumen indica cuántas filas se cargaron, cuántas venían vacías y cuáles no se pudieron cargar (unidad no reconocida, cantidad que no es número o negativa, insumo que no pertenece a la sesión), con su número de fila en el Excel.
5. Revise y pulse **Guardar Cantidades**. Nada se aplica al inventario hasta que apruebe las diferencias en **Revisión y Aprobación**.

El Excel lleva oculto el número de sesión: **no se puede cargar el Excel de otra sesión** (la app lo rechaza). Los formatos generados con versiones anteriores, sin esa identificación, se cargan buscando los insumos por nombre. No cambie el orden de las columnas.

## Antes de empezar

- Los insumos deben estar en el [Catálogo](ayuda:insumos) y clasificados por **categoría**.
- Para escanear, los insumos necesitan códigos de barras/QR ([Etiquetas y Códigos](ayuda:etiquetas)).

## Consejos

- Cuente por categorías (carnes, secos, bebidas…) para que cada sesión sea corta.
- **Ver Detalle** aparece solo en sesiones **cerradas** y muestra qué se ajustó. **Eliminar** y **Ingresar Conteo** aparecen solo en sesiones abiertas (*En proceso*); eliminar una sesión abierta no modifica el inventario.
- Una vez aplicados los ajustes, el cambio no se deshace desde este módulo: revise antes de confirmar.
- Hacer el conteo con el local cerrado evita que las compras y ventas del día lo desajusten.
