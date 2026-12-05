import contextlib
# [FILE: app/database/connection.py]
import sqlite3
import os
import shutil
from datetime import datetime

from app.controllers.auth_controller import hash_password


class DatabaseManager:
    def __init__(self, db_name=None):
        # Si no se pasa nombre, intenta cargar de la configuración o usa el default
        if db_name is None:
            from app.database.config import get_db_path

            db_name = get_db_path()

        self.db_path = db_name
        self.connect()

    def connect(self):
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self.conn = sqlite3.connect(self.db_path)
        self.conn.execute("PRAGMA foreign_keys = ON;")
        self.cursor = self.conn.cursor()
        self.initialize_tables()
        self.create_default_admin()
        self._migrate_tables()

    def switch_database(self, new_path):
        """Cambia a otra base de datos de forma segura.

        Valida la ruta ANTES de tocar nada y solo guarda la nueva ruta en la configuración cuando la base
        abre correctamente. Si falla, se conserva la conexión anterior y se lanza ValueError con el motivo
        (así una selección equivocada no deja el programa sin poder arrancar).
        """
        from app.database.config import save_db_path, validar_base_datos

        ok, motivo = validar_base_datos(new_path)
        if not ok:
            raise ValueError(motivo)

        ruta_anterior, conn_anterior = self.db_path, self.conn
        try:
            self.db_path = new_path
            self.connect()
        except Exception as e:
            try:
                self.conn.close()  # la conexión nueva, a medio abrir
            except Exception:
                pass
            self.db_path, self.conn = ruta_anterior, conn_anterior
            self.cursor = conn_anterior.cursor()
            raise ValueError(f"No se pudo abrir la base de datos seleccionada: {e}") from e

        conn_anterior.close()
        save_db_path(new_path)

    def create_backup(self, dest_folder):
        """Crea una copia de seguridad del archivo actual."""
        try:
            filename = (
                f"backup_restaurante_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
            )
            dest_path = os.path.join(dest_folder, filename)
            shutil.copy2(self.db_path, dest_path)
            return True, dest_path
        except Exception as e:
            return False, str(e)

    def initialize_tables(self):
        """
        Inicializa las tablas de la base de datos.
        """
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS unidades_medida (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT NOT NULL,
                abreviatura TEXT NOT NULL
            );
        """)
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS conversiones_unidades (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                unidad_origen_id INTEGER NOT NULL,
                unidad_destino_id INTEGER NOT NULL,
                factor_conversion REAL NOT NULL,
                FOREIGN KEY (unidad_origen_id) REFERENCES unidades_medida(id),
                FOREIGN KEY (unidad_destino_id) REFERENCES unidades_medida(id)
            );
        """)
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS insumos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT NOT NULL,
                unidad_base_id INTEGER NOT NULL,
                categoria_id INTEGER, 
                stock_actual REAL DEFAULT 0.0,
                costo_unitario REAL DEFAULT 0.0,
                grupo_calculo TEXT,
                factor_calculo REAL DEFAULT 1.0,
                FOREIGN KEY (unidad_base_id) REFERENCES unidades_medida(id)
            );
        """)
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS presentaciones_compra (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                insumo_id INTEGER NOT NULL,
                nombre TEXT NOT NULL,
                cantidad_contenido REAL NOT NULL,
                precio_compra REAL NOT NULL, 
                costo_unitario_calculado REAL, 
                FOREIGN KEY (insumo_id) REFERENCES insumos(id)
            );
        """)
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS composicion_empaque (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                presentacion_id INTEGER NOT NULL,
                nombre_empaque_interno TEXT NOT NULL,
                cantidad_interna INTEGER NOT NULL,
                peso_o_volumen_unitario REAL NOT NULL,
                FOREIGN KEY (presentacion_id) REFERENCES presentaciones_compra(id) ON DELETE CASCADE
            );
        """)
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS tipos_empaque (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT NOT NULL UNIQUE
            );
        """)
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS historial_precios_presentacion (
                id                       INTEGER PRIMARY KEY AUTOINCREMENT,
                presentacion_id          INTEGER NOT NULL,
                proveedor_id             INTEGER,
                precio_compra            REAL NOT NULL,
                costo_unitario_calculado REAL NOT NULL,
                fecha_registro           DATE NOT NULL,
                es_precio_actual         INTEGER DEFAULT 0,
                observacion              TEXT,
                FOREIGN KEY (presentacion_id) REFERENCES presentaciones_compra(id) ON DELETE CASCADE,
                FOREIGN KEY (proveedor_id)    REFERENCES proveedores(id)
            );
        """)
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS proveedores (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT NOT NULL,
                contacto TEXT,
                telefono TEXT,
                tipo TEXT DEFAULT 'PROVEEDOR'
            );
        """)

        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS compras (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                proveedor_id INTEGER NOT NULL,
                fecha_registro DATETIME DEFAULT CURRENT_TIMESTAMP,
                fecha_compra TEXT,
                total REAL DEFAULT 0.0,
                estado TEXT DEFAULT 'PENDIENTE',
                tipo_pago TEXT DEFAULT 'CONTADO',
                presupuesto_id INTEGER,
                FOREIGN KEY (proveedor_id) REFERENCES proveedores(id),
                FOREIGN KEY (presupuesto_id) REFERENCES presupuestos(id)
            );
        """)

        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS detalle_compras (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                compra_id INTEGER NOT NULL,
                presentacion_id INTEGER NOT NULL,
                cantidad REAL NOT NULL,
                precio_unitario REAL NOT NULL,
                subtotal REAL NOT NULL,
                FOREIGN KEY (compra_id) REFERENCES compras(id) ON DELETE CASCADE,
                FOREIGN KEY (presentacion_id) REFERENCES presentaciones_compra(id)
            );
        """)
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS categorias_insumos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                codigo TEXT NOT NULL UNIQUE,
                nombre TEXT NOT NULL
            )
        """)

        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS reportes_ventas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                fecha_registro DATETIME DEFAULT CURRENT_TIMESTAMP,
                fecha_inicio_periodo DATE,
                fecha_fin_periodo DATE,
                mes INTEGER, 
                anio INTEGER,
                total_venta_reportada REAL DEFAULT 0.0,
                porcentaje_sugerido REAL DEFAULT 0.0,
                observaciones TEXT
            )
        """)
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS detalle_reportes_ventas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                reporte_id INTEGER NOT NULL,
                codigo_producto TEXT,
                nombre_producto TEXT,
                dia_semana TEXT, 
                cantidad REAL DEFAULT 0.0,
                promedio_medida REAL DEFAULT 0.0,
                total_venta REAL DEFAULT 0.0,
                total_costo REAL DEFAULT 0.0,
                total_utilidad REAL DEFAULT 0.0,
                FOREIGN KEY (reporte_id) REFERENCES reportes_ventas(id) ON DELETE CASCADE
            )
        """)

        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS menu_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                codigo TEXT NOT NULL UNIQUE,
                nombre TEXT NOT NULL,
                precio_venta REAL NOT NULL,
                es_preparado BOOLEAN DEFAULT 1
            )
        """)
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS recetas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                menu_item_id INTEGER,
                insumo_id INTEGER,
                cantidad_necesaria REAL,
                FOREIGN KEY(menu_item_id) REFERENCES menu_items(id),
                FOREIGN KEY(insumo_id) REFERENCES insumos(id)
            )
        """)
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS ventas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                fecha DATETIME DEFAULT CURRENT_TIMESTAMP,
                total REAL
            )
        """)
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS usuarios (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                rol TEXT DEFAULT 'empleado'
            )
        """)

        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS movimientos_inventario (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                insumo_id INTEGER NOT NULL,
                fecha DATETIME DEFAULT CURRENT_TIMESTAMP,
                tipo_movimiento TEXT NOT NULL, 
                cantidad REAL NOT NULL,
                stock_anterior REAL,
                stock_nuevo REAL,
                referencia_id INTEGER,
                observacion TEXT,
                FOREIGN KEY (insumo_id) REFERENCES insumos(id)
            );
        """)

        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS registro_ventas_diarias (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                fecha DATE UNIQUE NOT NULL,
                inventario_descontado BOOLEAN DEFAULT 0,
                fecha_registro DATETIME DEFAULT CURRENT_TIMESTAMP
            );
        """)
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS detalle_ventas_diarias (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                registro_diario_id INTEGER NOT NULL,
                menu_item_id INTEGER NOT NULL,
                cantidad REAL DEFAULT 0.0,
                FOREIGN KEY (registro_diario_id) REFERENCES registro_ventas_diarias(id) ON DELETE CASCADE,
                FOREIGN KEY (menu_item_id) REFERENCES menu_items(id)
            );
        """)

        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS presupuestos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                numero INTEGER,
                mes INTEGER,
                anio INTEGER,
                descripcion TEXT,
                monto_total REAL DEFAULT 0.0,
                fecha_creacion DATETIME DEFAULT CURRENT_TIMESTAMP
            );
        """)
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS presupuesto_reportes (
                presupuesto_id INTEGER,
                reporte_id INTEGER,
                FOREIGN KEY (presupuesto_id) REFERENCES presupuestos(id) ON DELETE CASCADE,
                FOREIGN KEY (reporte_id) REFERENCES reportes_ventas(id) ON DELETE CASCADE,
                PRIMARY KEY (presupuesto_id, reporte_id)
            );
        """)

        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS detalle_presupuestos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                presupuesto_id INTEGER,
                categoria_nombre TEXT,
                insumo_nombre TEXT,
                unidad_nombre TEXT,
                cantidad_requerida REAL,
                monto_estimado REAL,
                items_menu TEXT,
                detalle_calculo TEXT,
                porcentaje_usado REAL DEFAULT 0.0,
                FOREIGN KEY (presupuesto_id) REFERENCES presupuestos(id) ON DELETE CASCADE
            );
        """)

        # Bloque de planilla del presupuesto: snapshot editable por empleado.
        # Es independiente del bloque de compras (detalle_presupuestos); solo
        # se suma al total general y NO participa del Control Presupuestal.
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS detalle_presupuesto_planilla (
                id                    INTEGER PRIMARY KEY AUTOINCREMENT,
                presupuesto_id        INTEGER NOT NULL,
                empleado_id           INTEGER,
                empleado_nombre       TEXT,
                puesto                TEXT,
                sucursal_nombre       TEXT,
                salario_hora          REAL DEFAULT 0.0,
                horas_regulares       REAL DEFAULT 0.0,
                horas_festivos        REAL DEFAULT 0.0,
                horas_domingos        REAL DEFAULT 0.0,
                horas_extra_diurnas   REAL DEFAULT 0.0,
                horas_extra_nocturnas REAL DEFAULT 0.0,
                salario_bruto         REAL DEFAULT 0.0,
                deducciones_colab     REAL DEFAULT 0.0,
                costo_patronal        REAL DEFAULT 0.0,
                costo_total           REAL DEFAULT 0.0,
                observacion           TEXT,
                FOREIGN KEY (presupuesto_id) REFERENCES presupuestos(id) ON DELETE CASCADE
            );
        """)

        # Bloque de gastos fijos del presupuesto (alquiler, luz, agua, otros).
        # Independiente de compras y planilla; solo suma al total general.
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS detalle_presupuesto_gastos (
                id             INTEGER PRIMARY KEY AUTOINCREMENT,
                presupuesto_id INTEGER NOT NULL,
                concepto       TEXT NOT NULL,
                monto          REAL DEFAULT 0.0,
                observacion    TEXT,
                FOREIGN KEY (presupuesto_id) REFERENCES presupuestos(id) ON DELETE CASCADE
            );
        """)

        # Catálogo/historial de conceptos de gasto fijo reutilizables.
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS gastos_fijos_catalogo (
                id       INTEGER PRIMARY KEY AUTOINCREMENT,
                concepto TEXT NOT NULL UNIQUE
            );
        """)
        for _concepto in [
            "Alquiler", "Luz (electricidad)", "Agua", "Internet / Teléfono",
            "Gas", "Seguros", "Contabilidad / Honorarios", "Publicidad",
            "Mantenimiento", "Otros",
        ]:
            self.cursor.execute(
                "INSERT OR IGNORE INTO gastos_fijos_catalogo (concepto) VALUES (?)",
                (_concepto,),
            )

        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS chequera (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                fecha DATE NOT NULL,
                no_ck TEXT,
                nombre_cheque TEXT,
                detalle TEXT,
                monto REAL DEFAULT 0.0
            );
        """)

        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS tarjetas_credito (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                numero TEXT NOT NULL,
                tipo TEXT NOT NULL,
                banco TEXT NOT NULL,
                fecha_corte TEXT,
                fecha_pago TEXT,
                tasa_interes REAL
            );
        """)

        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS transacciones_tarjeta (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tarjeta_id INTEGER NOT NULL,
                fecha DATE NOT NULL,
                comercio TEXT,
                descripcion TEXT,
                tipo_transaccion TEXT NOT NULL,
                monto REAL DEFAULT 0.0,
                FOREIGN KEY(tarjeta_id) REFERENCES tarjetas_credito(id) ON DELETE CASCADE
            );
        """)

        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS pagos_efectivo (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                fecha DATE NOT NULL,
                proveedor TEXT,
                descripcion TEXT,
                total REAL DEFAULT 0.0,
                costo_viveres REAL DEFAULT 0.0,
                costo_carnes REAL DEFAULT 0.0,
                desayunos REAL DEFAULT 0.0,
                otros REAL DEFAULT 0.0,
                planilla REAL DEFAULT 0.0,
                gastos_propietarios REAL DEFAULT 0.0,
                honorarios REAL DEFAULT 0.0,
                reparaciones_mantenimiento REAL DEFAULT 0.0,
                atencion_empleados REAL DEFAULT 0.0,
                combustible REAL DEFAULT 0.0,
                medicamentos REAL DEFAULT 0.0
            );
        """)

        # Desglose por línea de un pago en efectivo, con tipo de gasto opcional
        # por línea (para vincular gastos fijos mezclados en un mismo pago).
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS detalle_pagos_efectivo (
                id               INTEGER PRIMARY KEY AUTOINCREMENT,
                pago_efectivo_id INTEGER NOT NULL,
                categoria        TEXT,
                monto            REAL DEFAULT 0.0,
                tipo_gasto       TEXT,
                FOREIGN KEY (pago_efectivo_id) REFERENCES pagos_efectivo(id) ON DELETE CASCADE
            );
        """)

        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS yappy_cuentas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT NOT NULL,
                numero TEXT NOT NULL
            );
        """)

        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS transacciones_yappy (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                yappy_id INTEGER NOT NULL,
                fecha DATE NOT NULL,
                proveedor TEXT,
                descripcion TEXT,
                monto REAL DEFAULT 0.0,
                FOREIGN KEY(yappy_id) REFERENCES yappy_cuentas(id) ON DELETE CASCADE
            );
        """)

        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS diario_ventas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                fecha DATE NOT NULL,
                total_ventas REAL DEFAULT 0.0,
                yappy REAL DEFAULT 0.0,
                pedidos_ya REAL DEFAULT 0.0,
                clave REAL DEFAULT 0.0,
                visa_mastercard REAL DEFAULT 0.0,
                vale REAL DEFAULT 0.0,
                vale_descripcion TEXT,
                no_facturas INTEGER DEFAULT 0,
                sobrante REAL DEFAULT 0.0,
                faltante REAL DEFAULT 0.0,
                depositos REAL DEFAULT 0.0,
                efectivo REAL DEFAULT 0.0
            );
        """)

        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS configuracion_comisiones (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                metodo TEXT UNIQUE,
                porcentaje REAL DEFAULT 0.0,
                frecuencia TEXT DEFAULT 'Mensual'
            );
        """)

        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS sucursales (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT NOT NULL,
                direccion TEXT,
                telefono TEXT,
                es_principal INTEGER DEFAULT 0
            );
        """)

        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS abastecimiento_interno (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                fecha DATE NOT NULL,
                sucursal_origen_id INTEGER NOT NULL,
                sucursal_destino_id INTEGER NOT NULL,
                estado TEXT DEFAULT 'COMPLETADO',
                FOREIGN KEY(sucursal_origen_id) REFERENCES sucursales(id),
                FOREIGN KEY(sucursal_destino_id) REFERENCES sucursales(id)
            );
        """)

        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS detalle_abastecimiento (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                abastecimiento_id INTEGER NOT NULL,
                insumo_id INTEGER NOT NULL,
                cantidad REAL NOT NULL,
                unidad_id INTEGER NOT NULL,
                FOREIGN KEY(abastecimiento_id) REFERENCES abastecimiento_interno(id) ON DELETE CASCADE,
                FOREIGN KEY(insumo_id) REFERENCES insumos(id),
                FOREIGN KEY(unidad_id) REFERENCES unidades_medida(id)
            );
        """)

        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS conteos_inventario (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                fecha DATE NOT NULL,
                descripcion TEXT,
                categoria_id INTEGER,
                categorias_ids TEXT,
                estado TEXT DEFAULT 'BORRADOR',
                fecha_cierre DATETIME,
                FOREIGN KEY (categoria_id) REFERENCES categorias_insumos(id)
            );
        """)

        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS empleados (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre        TEXT NOT NULL,
                apellido      TEXT NOT NULL,
                cedula        TEXT,
                puesto        TEXT,
                sucursal_id   INTEGER,
                salario_hora  REAL DEFAULT 0.0,
                tipo_contrato TEXT DEFAULT 'INDEFINIDO',
                activo        INTEGER DEFAULT 1,
                fecha_ingreso DATE,
                fecha_baja    DATE,
                FOREIGN KEY (sucursal_id) REFERENCES sucursales(id)
            );
        """)

        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS periodos_pago (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre       TEXT NOT NULL,
                fecha_inicio DATE NOT NULL,
                fecha_fin    DATE NOT NULL,
                sucursal_id  INTEGER,
                estado       TEXT DEFAULT 'ABIERTO',
                FOREIGN KEY (sucursal_id) REFERENCES sucursales(id)
            );
        """)

        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS horas_empleado (
                id                    INTEGER PRIMARY KEY AUTOINCREMENT,
                empleado_id           INTEGER NOT NULL,
                periodo_id            INTEGER NOT NULL,
                horas_regulares       REAL DEFAULT 0.0,
                horas_extra           REAL DEFAULT 0.0,
                horas_festivos        REAL DEFAULT 0.0,
                horas_domingos        REAL DEFAULT 0.0,
                horas_extra_diurnas   REAL DEFAULT 0.0,
                horas_extra_nocturnas REAL DEFAULT 0.0,
                observacion           TEXT,
                FOREIGN KEY (empleado_id) REFERENCES empleados(id) ON DELETE CASCADE,
                FOREIGN KEY (periodo_id)  REFERENCES periodos_pago(id) ON DELETE CASCADE
            );
        """)

        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS planilla_config_recargos (
                id             INTEGER PRIMARY KEY AUTOINCREMENT,
                tipo_hora      TEXT NOT NULL UNIQUE,
                nombre_display TEXT NOT NULL,
                recargo        REAL DEFAULT 1.0
            );
        """)

        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS planilla_config_deducciones (
                id             INTEGER PRIMARY KEY AUTOINCREMENT,
                concepto       TEXT NOT NULL UNIQUE,
                nombre_display TEXT NOT NULL,
                porcentaje     REAL DEFAULT 0.0,
                aplica_a       TEXT NOT NULL
            );
        """)

        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS planilla_deducciones_otras (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                empleado_id INTEGER NOT NULL,
                periodo_id  INTEGER NOT NULL,
                tipo        TEXT NOT NULL,
                descripcion TEXT,
                monto       REAL DEFAULT 0.0,
                FOREIGN KEY (empleado_id) REFERENCES empleados(id),
                FOREIGN KEY (periodo_id)  REFERENCES periodos_pago(id) ON DELETE CASCADE
            );
        """)

        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS vales_empleados (
                id                INTEGER PRIMARY KEY AUTOINCREMENT,
                empleado_id       INTEGER NOT NULL,
                fecha_emision     DATE NOT NULL,
                monto_original    REAL NOT NULL,
                descripcion       TEXT,
                diario_ventas_id  INTEGER,
                estado            TEXT DEFAULT 'PENDIENTE',
                fecha_cancelacion DATE,
                FOREIGN KEY (empleado_id)      REFERENCES empleados(id),
                FOREIGN KEY (diario_ventas_id) REFERENCES diario_ventas(id)
            );
        """)

        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS vale_pagos (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                vale_id     INTEGER NOT NULL,
                fecha       DATE NOT NULL,
                monto       REAL NOT NULL,
                periodo_id  INTEGER,
                descripcion TEXT,
                FOREIGN KEY (vale_id)    REFERENCES vales_empleados(id) ON DELETE CASCADE,
                FOREIGN KEY (periodo_id) REFERENCES periodos_pago(id)
            );
        """)

        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS codigos_barras (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                codigo          TEXT NOT NULL UNIQUE,
                insumo_id       INTEGER NOT NULL,
                presentacion_id INTEGER,
                tipo            TEXT DEFAULT 'INTERNO',
                descripcion     TEXT,
                fecha_registro  DATETIME DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (insumo_id)       REFERENCES insumos(id) ON DELETE CASCADE,
                FOREIGN KEY (presentacion_id) REFERENCES presentaciones_compra(id) ON DELETE SET NULL
            );
        """)

        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS detalle_conteo_inventario (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conteo_id INTEGER NOT NULL,
                insumo_id INTEGER NOT NULL,
                categoria_nombre TEXT,
                unidad_nombre TEXT,
                stock_teorico REAL NOT NULL,
                cantidad_contada REAL,
                diferencia REAL,
                aprobado INTEGER DEFAULT 0,
                ajuste_aplicado INTEGER DEFAULT 0,
                motivo_ajuste TEXT,
                FOREIGN KEY (conteo_id) REFERENCES conteos_inventario(id) ON DELETE CASCADE,
                FOREIGN KEY (insumo_id) REFERENCES insumos(id)
            );
        """)

        # Tramos de ISR (tabla progresiva DGE/DGI, configurable)
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS planilla_isr_tramos (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                desde      REAL NOT NULL DEFAULT 0.0,
                hasta      REAL,
                tasa       REAL NOT NULL DEFAULT 0.0,
                cuota_fija REAL NOT NULL DEFAULT 0.0,
                orden      INTEGER NOT NULL DEFAULT 0
            );
        """)

        # Provisiones laborales devengadas por período (XIII, vacaciones, prima)
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS provisiones_laborales (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                empleado_id INTEGER NOT NULL,
                periodo_id  INTEGER,
                tipo        TEXT NOT NULL,
                monto       REAL NOT NULL DEFAULT 0.0,
                fecha       DATE,
                FOREIGN KEY (empleado_id) REFERENCES empleados(id) ON DELETE CASCADE,
                FOREIGN KEY (periodo_id)  REFERENCES periodos_pago(id) ON DELETE CASCADE
            );
        """)

        # Pagos reales de las provisiones (pago de XIII, vacaciones tomadas, etc.)
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS pagos_provisiones (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                empleado_id INTEGER NOT NULL,
                tipo        TEXT NOT NULL,
                fecha       DATE NOT NULL,
                monto       REAL NOT NULL DEFAULT 0.0,
                descripcion TEXT,
                periodo_id  INTEGER,
                FOREIGN KEY (empleado_id) REFERENCES empleados(id) ON DELETE CASCADE,
                FOREIGN KEY (periodo_id)  REFERENCES periodos_pago(id) ON DELETE SET NULL
            );
        """)

        self.conn.commit()
    def _migrate_tables(self):
        try:
            self.cursor.execute("ALTER TABLE insumos ADD COLUMN grupo_calculo TEXT")
        except sqlite3.OperationalError:
            pass

        try:
            self.cursor.execute(
                "ALTER TABLE insumos ADD COLUMN factor_calculo REAL DEFAULT 1.0"
            )
        except sqlite3.OperationalError:
            pass

        # Código propio del insumo (#V002, #IC005… en las fichas del cliente; se guarda sin «#», en
        # mayúsculas) y gramos que pesa 1 ml tal como se mide en cocina (cebolla picada ≈ 0.5): permite
        # convertir recetas medidas con taza/cucharón a la unidad del insumo.
        for ddl in ("ALTER TABLE insumos ADD COLUMN codigo TEXT",
                    "ALTER TABLE insumos ADD COLUMN gramos_por_ml REAL",
                    # costo del insumo al cerrar el conteo: valora el inventario a esa fecha (Cierre de mes)
                    "ALTER TABLE detalle_conteo_inventario ADD COLUMN costo_unitario REAL"):
            try:
                self.cursor.execute(ddl)
            except sqlite3.OperationalError:
                pass
        self.cursor.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS ux_insumos_codigo ON insumos(codigo) "
            "WHERE codigo IS NOT NULL AND codigo <> ''")

        try:
            self.cursor.execute(
                "ALTER TABLE detalle_presupuestos ADD COLUMN unidad_nombre TEXT"
            )
        except sqlite3.OperationalError:
            pass

        try:
            self.cursor.execute(
                "ALTER TABLE detalle_presupuestos ADD COLUMN detalle_calculo TEXT"
            )
        except sqlite3.OperationalError:
            pass

        try:
            self.cursor.execute("ALTER TABLE compras ADD COLUMN presupuesto_id INTEGER")
        except sqlite3.OperationalError:
            pass

        try:
            self.cursor.execute(
                "ALTER TABLE reportes_ventas ADD COLUMN porcentaje_sugerido REAL DEFAULT 0.0"
            )
        except sqlite3.OperationalError:
            pass

        # --- NUEVO: Migración para añadir el porcentaje_usado por insumo en el presupuesto ---
        try:
            self.cursor.execute(
                "ALTER TABLE detalle_presupuestos ADD COLUMN porcentaje_usado REAL DEFAULT 0.0"
            )
        except sqlite3.OperationalError:
            pass

        try:
            self.cursor.execute(
                "ALTER TABLE diario_ventas ADD COLUMN efectivo REAL DEFAULT 0.0"
            )
        except sqlite3.OperationalError:
            pass

        # --- NUEVO: bloque de planilla en presupuestos (instalaciones existentes) ---
        try:
            self.cursor.execute(
                "ALTER TABLE presupuestos ADD COLUMN monto_planilla REAL DEFAULT 0.0"
            )
        except sqlite3.OperationalError:
            pass

        try:
            self.cursor.execute("""
                CREATE TABLE IF NOT EXISTS detalle_presupuesto_planilla (
                    id                    INTEGER PRIMARY KEY AUTOINCREMENT,
                    presupuesto_id        INTEGER NOT NULL,
                    empleado_id           INTEGER,
                    empleado_nombre       TEXT,
                    puesto                TEXT,
                    sucursal_nombre       TEXT,
                    salario_hora          REAL DEFAULT 0.0,
                    horas_regulares       REAL DEFAULT 0.0,
                    horas_festivos        REAL DEFAULT 0.0,
                    horas_domingos        REAL DEFAULT 0.0,
                    horas_extra_diurnas   REAL DEFAULT 0.0,
                    horas_extra_nocturnas REAL DEFAULT 0.0,
                    salario_bruto         REAL DEFAULT 0.0,
                    deducciones_colab     REAL DEFAULT 0.0,
                    costo_patronal        REAL DEFAULT 0.0,
                    costo_total           REAL DEFAULT 0.0,
                    observacion           TEXT,
                    FOREIGN KEY (presupuesto_id) REFERENCES presupuestos(id) ON DELETE CASCADE
                )
            """)
        except sqlite3.OperationalError:
            pass

        # --- NUEVO: bloque de gastos fijos en presupuestos (instalaciones existentes) ---
        try:
            self.cursor.execute(
                "ALTER TABLE presupuestos ADD COLUMN monto_gastos REAL DEFAULT 0.0"
            )
        except sqlite3.OperationalError:
            pass

        try:
            self.cursor.execute("""
                CREATE TABLE IF NOT EXISTS detalle_presupuesto_gastos (
                    id             INTEGER PRIMARY KEY AUTOINCREMENT,
                    presupuesto_id INTEGER NOT NULL,
                    concepto       TEXT NOT NULL,
                    monto          REAL DEFAULT 0.0,
                    observacion    TEXT,
                    FOREIGN KEY (presupuesto_id) REFERENCES presupuestos(id) ON DELETE CASCADE
                )
            """)
        except sqlite3.OperationalError:
            pass

        try:
            self.cursor.execute("""
                CREATE TABLE IF NOT EXISTS gastos_fijos_catalogo (
                    id       INTEGER PRIMARY KEY AUTOINCREMENT,
                    concepto TEXT NOT NULL UNIQUE
                )
            """)
            for _concepto in [
                "Alquiler", "Luz (electricidad)", "Agua", "Internet / Teléfono",
                "Gas", "Seguros", "Contabilidad / Honorarios", "Publicidad",
                "Mantenimiento", "Otros",
            ]:
                self.cursor.execute(
                    "INSERT OR IGNORE INTO gastos_fijos_catalogo (concepto) VALUES (?)",
                    (_concepto,),
                )
        except sqlite3.OperationalError:
            pass

        # --- NUEVO: etiqueta "tipo de gasto" en los egresos de consolidados,
        #            para vincular lo ejecutado con los gastos fijos del presupuesto.
        for _tabla in ["chequera", "transacciones_tarjeta",
                       "transacciones_yappy", "pagos_efectivo"]:
            try:
                self.cursor.execute(
                    f"ALTER TABLE {_tabla} ADD COLUMN tipo_gasto TEXT"
                )
            except sqlite3.OperationalError:
                pass

        try:
            self.cursor.execute("""
                CREATE TABLE IF NOT EXISTS detalle_pagos_efectivo (
                    id               INTEGER PRIMARY KEY AUTOINCREMENT,
                    pago_efectivo_id INTEGER NOT NULL,
                    categoria        TEXT,
                    monto            REAL DEFAULT 0.0,
                    tipo_gasto       TEXT,
                    FOREIGN KEY (pago_efectivo_id) REFERENCES pagos_efectivo(id) ON DELETE CASCADE
                )
            """)
        except sqlite3.OperationalError:
            pass

        try:
            self.cursor.execute(
                "ALTER TABLE conteos_inventario ADD COLUMN categorias_ids TEXT"
            )
        except sqlite3.OperationalError:
            pass

        # Tablas planilla config/vales — instalaciones existentes
        for ddl in [
            """CREATE TABLE IF NOT EXISTS planilla_config_recargos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tipo_hora TEXT NOT NULL UNIQUE,
                nombre_display TEXT NOT NULL,
                recargo REAL DEFAULT 1.0)""",
            """CREATE TABLE IF NOT EXISTS planilla_config_deducciones (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                concepto TEXT NOT NULL UNIQUE,
                nombre_display TEXT NOT NULL,
                porcentaje REAL DEFAULT 0.0,
                aplica_a TEXT NOT NULL)""",
            """CREATE TABLE IF NOT EXISTS planilla_deducciones_otras (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                empleado_id INTEGER NOT NULL, periodo_id INTEGER NOT NULL,
                tipo TEXT NOT NULL, descripcion TEXT, monto REAL DEFAULT 0.0,
                FOREIGN KEY (empleado_id) REFERENCES empleados(id),
                FOREIGN KEY (periodo_id) REFERENCES periodos_pago(id) ON DELETE CASCADE)""",
            """CREATE TABLE IF NOT EXISTS vales_empleados (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                empleado_id INTEGER NOT NULL,
                fecha_emision DATE NOT NULL,
                monto_original REAL NOT NULL,
                descripcion TEXT,
                diario_ventas_id INTEGER,
                estado TEXT DEFAULT 'PENDIENTE',
                fecha_cancelacion DATE,
                FOREIGN KEY (empleado_id) REFERENCES empleados(id),
                FOREIGN KEY (diario_ventas_id) REFERENCES diario_ventas(id))""",
            """CREATE TABLE IF NOT EXISTS vale_pagos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                vale_id INTEGER NOT NULL, fecha DATE NOT NULL,
                monto REAL NOT NULL, periodo_id INTEGER, descripcion TEXT,
                FOREIGN KEY (vale_id) REFERENCES vales_empleados(id) ON DELETE CASCADE,
                FOREIGN KEY (periodo_id) REFERENCES periodos_pago(id))""",
        ]:
            try:
                self.cursor.execute(ddl)
            except Exception:
                pass

        # Seed recargos por defecto (INSERT OR IGNORE no sobrescribe personalizaciones)
        for tipo, nombre, recargo in [
            ("regulares",       "Horas Regulares",        1.00),
            ("festivos",        "Horas Días Festivos",    2.50),
            ("domingos",        "Horas Domingos",         1.50),
            ("extra_diurnas",   "Horas Extra Diurnas",    1.25),
            ("extra_nocturnas", "Horas Extra Nocturnas",  1.50),
        ]:
            try:
                self.cursor.execute(
                    "INSERT OR IGNORE INTO planilla_config_recargos (tipo_hora, nombre_display, recargo) VALUES (?,?,?)",
                    (tipo, nombre, recargo),
                )
            except Exception:
                pass

        # Seed deducciones por defecto (Panamá)
        for concepto, nombre, pct, aplica_a in [
            ("seguro_social_colaborador",    "Seguro Social (Colaborador)",    9.75,  "colaborador"),
            ("seguro_social_empleador",      "Seguro Social (Empleador)",     12.25,  "empleador"),
            ("seguro_educativo_colaborador", "Seguro Educativo (Colaborador)",  1.25, "colaborador"),
            ("seguro_educativo_empleador",   "Seguro Educativo (Empleador)",    1.50, "empleador"),
        ]:
            try:
                self.cursor.execute(
                    "INSERT OR IGNORE INTO planilla_config_deducciones (concepto, nombre_display, porcentaje, aplica_a) VALUES (?,?,?,?)",
                    (concepto, nombre, pct, aplica_a),
                )
            except Exception:
                pass

        # Tablas planilla — instalaciones existentes
        for ddl in [
            """CREATE TABLE IF NOT EXISTS empleados (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT NOT NULL, apellido TEXT NOT NULL,
                puesto TEXT, sucursal_id INTEGER,
                salario_hora REAL DEFAULT 0.0,
                activo INTEGER DEFAULT 1, fecha_ingreso DATE,
                FOREIGN KEY (sucursal_id) REFERENCES sucursales(id))""",
            """CREATE TABLE IF NOT EXISTS periodos_pago (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT NOT NULL,
                fecha_inicio DATE NOT NULL, fecha_fin DATE NOT NULL,
                sucursal_id INTEGER, estado TEXT DEFAULT 'ABIERTO',
                FOREIGN KEY (sucursal_id) REFERENCES sucursales(id))""",
            """CREATE TABLE IF NOT EXISTS horas_empleado (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                empleado_id INTEGER NOT NULL, periodo_id INTEGER NOT NULL,
                horas_regulares REAL DEFAULT 0.0,
                horas_extra REAL DEFAULT 0.0,
                horas_festivos REAL DEFAULT 0.0,
                horas_domingos REAL DEFAULT 0.0,
                horas_extra_diurnas REAL DEFAULT 0.0,
                horas_extra_nocturnas REAL DEFAULT 0.0,
                observacion TEXT,
                FOREIGN KEY (empleado_id) REFERENCES empleados(id) ON DELETE CASCADE,
                FOREIGN KEY (periodo_id)  REFERENCES periodos_pago(id) ON DELETE CASCADE)""",
        ]:
            try:
                self.cursor.execute(ddl)
            except Exception:
                pass

        # Nuevas columnas de horas en planilla
        for col_def in [
            "ALTER TABLE horas_empleado ADD COLUMN horas_festivos        REAL DEFAULT 0.0",
            "ALTER TABLE horas_empleado ADD COLUMN horas_domingos        REAL DEFAULT 0.0",
            "ALTER TABLE horas_empleado ADD COLUMN horas_extra_diurnas   REAL DEFAULT 0.0",
            "ALTER TABLE horas_empleado ADD COLUMN horas_extra_nocturnas REAL DEFAULT 0.0",
        ]:
            try:
                self.cursor.execute(col_def)
            except Exception:
                pass

        # Siembra inicial: registrar precio actual de presentaciones sin historial
        self.cursor.execute("""
            INSERT INTO historial_precios_presentacion
                (presentacion_id, precio_compra, costo_unitario_calculado, fecha_registro, es_precio_actual)
            SELECT id, precio_compra, COALESCE(costo_unitario_calculado, 0.0), date('now'), 1
            FROM presentaciones_compra
            WHERE id NOT IN (
                SELECT DISTINCT presentacion_id FROM historial_precios_presentacion
            )
        """)

        # Catálogo de tipos de empaque (unidad interna de empaques compuestos)
        try:
            self.cursor.execute("""
                CREATE TABLE IF NOT EXISTS tipos_empaque (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    nombre TEXT NOT NULL UNIQUE
                )
            """)
        except Exception:
            pass

        # Seed de tipos por defecto (INSERT OR IGNORE respeta personalizaciones)
        for nombre in [
            "Saco", "Bolsa", "Paquete", "Caja", "Lata",
            "Botella", "Frasco", "Bandeja", "Blister", "Unidad",
        ]:
            try:
                self.cursor.execute(
                    "INSERT OR IGNORE INTO tipos_empaque (nombre) VALUES (?)",
                    (nombre,),
                )
            except Exception:
                pass

        # Backfill: incorporar al catálogo los valores escritos a mano en composiciones
        try:
            self.cursor.execute("""
                INSERT OR IGNORE INTO tipos_empaque (nombre)
                SELECT DISTINCT TRIM(nombre_empaque_interno)
                FROM composicion_empaque
                WHERE nombre_empaque_interno IS NOT NULL
                  AND TRIM(nombre_empaque_interno) <> ''
            """)
        except Exception:
            pass

        # Códigos de barras / QR (inventario escaneable) — instalaciones existentes
        try:
            self.cursor.execute("""
                CREATE TABLE IF NOT EXISTS codigos_barras (
                    id              INTEGER PRIMARY KEY AUTOINCREMENT,
                    codigo          TEXT NOT NULL UNIQUE,
                    insumo_id       INTEGER NOT NULL,
                    presentacion_id INTEGER,
                    tipo            TEXT DEFAULT 'INTERNO',
                    descripcion     TEXT,
                    fecha_registro  DATETIME DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (insumo_id)       REFERENCES insumos(id) ON DELETE CASCADE,
                    FOREIGN KEY (presentacion_id) REFERENCES presentaciones_compra(id) ON DELETE SET NULL
                )
            """)
        except Exception:
            pass

        # Backfill de costo por unidad base (valoración de inventario):
        # los insumos con costo 0 se inicializan con el promedio del costo unitario
        # calculado de sus presentaciones. Idempotente: solo toca los que están en 0,
        # así no sobrescribe el promedio ponderado (WAC) que se mantiene al recibir.
        try:
            self.cursor.execute("""
                UPDATE insumos
                SET costo_unitario = (
                    SELECT AVG(pc.costo_unitario_calculado)
                    FROM presentaciones_compra pc
                    WHERE pc.insumo_id = insumos.id
                      AND pc.costo_unitario_calculado > 0
                )
                WHERE COALESCE(costo_unitario, 0) = 0
                  AND EXISTS (
                    SELECT 1 FROM presentaciones_compra pc
                    WHERE pc.insumo_id = insumos.id
                      AND pc.costo_unitario_calculado > 0
                  )
            """)
        except Exception:
            pass

        # ---------------------------------------------------------------
        # Nómina completa (Panamá): tipo de contrato, provisiones e ISR
        # ---------------------------------------------------------------
        # Nuevas columnas de empleado (instalaciones existentes)
        for col_def in [
            "ALTER TABLE empleados ADD COLUMN cedula        TEXT",
            "ALTER TABLE empleados ADD COLUMN tipo_contrato TEXT DEFAULT 'INDEFINIDO'",
            "ALTER TABLE empleados ADD COLUMN fecha_baja    DATE",
        ]:
            try:
                self.cursor.execute(col_def)
            except Exception:
                pass

        # Tablas de provisiones e ISR (instalaciones existentes)
        for ddl in [
            """CREATE TABLE IF NOT EXISTS planilla_isr_tramos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                desde REAL NOT NULL DEFAULT 0.0, hasta REAL,
                tasa REAL NOT NULL DEFAULT 0.0, cuota_fija REAL NOT NULL DEFAULT 0.0,
                orden INTEGER NOT NULL DEFAULT 0)""",
            """CREATE TABLE IF NOT EXISTS provisiones_laborales (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                empleado_id INTEGER NOT NULL, periodo_id INTEGER,
                tipo TEXT NOT NULL, monto REAL NOT NULL DEFAULT 0.0, fecha DATE,
                FOREIGN KEY (empleado_id) REFERENCES empleados(id) ON DELETE CASCADE,
                FOREIGN KEY (periodo_id)  REFERENCES periodos_pago(id) ON DELETE CASCADE)""",
            """CREATE TABLE IF NOT EXISTS pagos_provisiones (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                empleado_id INTEGER NOT NULL, tipo TEXT NOT NULL,
                fecha DATE NOT NULL, monto REAL NOT NULL DEFAULT 0.0,
                descripcion TEXT, periodo_id INTEGER,
                FOREIGN KEY (empleado_id) REFERENCES empleados(id) ON DELETE CASCADE,
                FOREIGN KEY (periodo_id)  REFERENCES periodos_pago(id) ON DELETE SET NULL)""",
        ]:
            try:
                self.cursor.execute(ddl)
            except Exception:
                pass

        # Seed de aportes patronales y provisiones (Panamá). Configurables desde
        # la pestaña Configuración de Planilla. INSERT OR IGNORE respeta cambios.
        # aplica_a: 'empleador' = carga patronal sobre el bruto;
        #           'provision' = provisión laboral acumulable (pasivo).
        for concepto, nombre, pct, aplica_a in [
            ("riesgos_profesionales_empleador", "Riesgos Profesionales (Empleador)", 2.10, "empleador"),
            ("provision_decimo",               "Provisión Décimo Tercer Mes (XIII)", 8.33, "provision"),
            ("provision_vacaciones",           "Provisión Vacaciones",               8.33, "provision"),
            ("provision_prima_antiguedad",     "Provisión Prima de Antigüedad",      1.92, "provision"),
        ]:
            try:
                self.cursor.execute(
                    "INSERT OR IGNORE INTO planilla_config_deducciones (concepto, nombre_display, porcentaje, aplica_a) VALUES (?,?,?,?)",
                    (concepto, nombre, pct, aplica_a),
                )
            except Exception:
                pass

        # Seed de tramos ISR (tabla progresiva DGI personas naturales).
        # Solo si la tabla está vacía, para respetar personalizaciones.
        try:
            vacia = self.cursor.execute(
                "SELECT COUNT(*) FROM planilla_isr_tramos"
            ).fetchone()[0]
            if not vacia:
                for desde, hasta, tasa, cuota, orden in [
                    (0.0,      11000.0,  0.00,     0.00, 1),
                    (11000.0,  50000.0,  0.15,     0.00, 2),
                    (50000.0,  None,     0.25,  5850.00, 3),
                ]:
                    self.cursor.execute(
                        "INSERT INTO planilla_isr_tramos (desde, hasta, tasa, cuota_fija, orden) VALUES (?,?,?,?,?)",
                        (desde, hasta, tasa, cuota, orden),
                    )
        except Exception:
            pass

        self._migrate_costeo_platos()

        # Presupuesto: la planilla del presupuesto usa el costo laboral completo (con provisiones).
        try:
            self.cursor.execute(
                "ALTER TABLE detalle_presupuesto_planilla ADD COLUMN provisiones REAL DEFAULT 0.0"
            )
        except Exception:
            pass  # la columna ya existe

        # Abastecimiento interno: los traslados se anulan (no se borran) y quedan con su fecha de anulación.
        try:
            self.cursor.execute("ALTER TABLE abastecimiento_interno ADD COLUMN anulado_en DATETIME")
        except Exception:
            pass  # la columna ya existe

        # Presentación preferida por insumo (la que usan Costo de Platos y Presupuestos).
        try:
            self.cursor.execute("ALTER TABLE presentaciones_compra ADD COLUMN es_preferida INTEGER DEFAULT 0")
        except Exception:
            pass  # la columna ya existe

        self.conn.commit()

    def _migrate_costeo_platos(self):
        """Esquema del módulo Costo de platos (idempotente).

        rendimiento NULL en menu_items => la receta es por porción (comportamiento
        histórico). Con rendimiento => cantidad_necesaria es por tanda.
        """
        for ddl in [
            "ALTER TABLE menu_items ADD COLUMN categoria_costeo TEXT",
            "ALTER TABLE menu_items ADD COLUMN es_componente INTEGER DEFAULT 0",
            "ALTER TABLE menu_items ADD COLUMN rendimiento REAL",
            "ALTER TABLE menu_items ADD COLUMN unidad_rendimiento_id INTEGER REFERENCES unidades_medida(id)",
            "ALTER TABLE menu_items ADD COLUMN porcion_servida REAL",
            "ALTER TABLE menu_items ADD COLUMN unidad_porcion_id INTEGER REFERENCES unidades_medida(id)",
            "ALTER TABLE recetas ADD COLUMN unidad_id INTEGER REFERENCES unidades_medida(id)",
            """CREATE TABLE IF NOT EXISTS receta_componentes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                menu_item_id INTEGER NOT NULL,
                componente_id INTEGER NOT NULL,
                cantidad REAL NOT NULL DEFAULT 0.0,
                unidad_id INTEGER,
                FOREIGN KEY (menu_item_id)  REFERENCES menu_items(id) ON DELETE CASCADE,
                FOREIGN KEY (componente_id) REFERENCES menu_items(id),
                FOREIGN KEY (unidad_id)     REFERENCES unidades_medida(id),
                UNIQUE (menu_item_id, componente_id))""",
            """CREATE TABLE IF NOT EXISTS plato_extras (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                menu_item_id INTEGER NOT NULL,
                componente_id INTEGER NOT NULL,
                cantidad_porciones REAL NOT NULL DEFAULT 1.0,
                tipo TEXT NOT NULL DEFAULT 'ACOMPANAMIENTO'
                    CHECK (tipo IN ('ACOMPANAMIENTO','BEBIDA','EMPAQUE')),
                canal TEXT NOT NULL DEFAULT 'AMBOS'
                    CHECK (canal IN ('LOCAL','LLEVAR','AMBOS')),
                FOREIGN KEY (menu_item_id)  REFERENCES menu_items(id) ON DELETE CASCADE,
                FOREIGN KEY (componente_id) REFERENCES menu_items(id))""",
            """CREATE TABLE IF NOT EXISTS costeo_config (
                clave TEXT PRIMARY KEY,
                valor TEXT NOT NULL)""",
            # Identidad del restaurante de esta base (nombre, logo, RUC...): viaja con el archivo .db
            """CREATE TABLE IF NOT EXISTS restaurante_config (
                clave TEXT PRIMARY KEY,
                valor TEXT,
                blob  BLOB)""",
        ]:
            try:
                self.cursor.execute(ddl)
            except Exception:
                pass  # columna/tabla ya existe

        for clave, valor in [
            ("dias_mes", "30"),
            ("platos_dia_default", "198"),
            ("pct_ganancia_local", "30"),
            ("pct_ganancia_pedidosya", "50"),
            ("base_indirectos", "REAL"),          # REAL | PRESUPUESTO
            ("fuente_costo_insumo", "VIGENTE"),   # VIGENTE | PROMEDIO
            ("pct_platos_llevar", "0"),            # % de platos para llevar: descuenta/presupuesta empaques
            ("incluir_bebida", "1"),               # la bebida del plato entra en su costo (opcional)
            ("incluir_empaque", "1"),              # el empaque (canal Llevar) entra en el costo (opcional)
        ]:
            try:
                self.cursor.execute(
                    "INSERT OR IGNORE INTO costeo_config (clave, valor) VALUES (?,?)",
                    (clave, valor),
                )
            except Exception:
                pass

        try:
            self._crear_vista_recetas_explotadas()
        except Exception:
            pass

        # Conversiones estándar entre unidades que ya existan (por abreviatura).
        # factor: cantidad_origen * factor = cantidad_destino
        try:
            ids = {}
            for uid, abrev in self.cursor.execute(
                "SELECT id, abreviatura FROM unidades_medida"
            ).fetchall():
                ids.setdefault(str(abrev).strip().lower(), uid)
            pares = [
                ("kg", "g", 1000.0), ("lb", "g", 453.592), ("oz", "g", 28.3495),
                ("lb", "kg", 0.453592),
                ("l", "ml", 1000.0), ("lt", "ml", 1000.0), ("gal", "ml", 3785.41),
                ("gal", "l", 3.78541),
            ]
            for o, d, f in pares:
                if o in ids and d in ids:
                    for a, b, fac in ((ids[o], ids[d], f), (ids[d], ids[o], 1.0 / f)):
                        existe = self.cursor.execute(
                            "SELECT 1 FROM conversiones_unidades WHERE unidad_origen_id=? AND unidad_destino_id=?",
                            (a, b),
                        ).fetchone()
                        if not existe:
                            self.cursor.execute(
                                "INSERT INTO conversiones_unidades (unidad_origen_id, unidad_destino_id, factor_conversion) VALUES (?,?,?)",
                                (a, b, fac),
                            )
        except Exception:
            pass

    def _crear_vista_recetas_explotadas(self):
        from app.database.costeo_sql import NOMBRE_VISTA_RECETAS, SQL_VISTA_RECETAS_EXPLOTADAS
        self.cursor.execute(f"DROP VIEW IF EXISTS {NOMBRE_VISTA_RECETAS}")
        self.cursor.execute(SQL_VISTA_RECETAS_EXPLOTADAS)

    def create_default_admin(self):
        try:
            check = self.cursor.execute(
                "SELECT * FROM usuarios WHERE username='admin'"
            ).fetchone()
            if not check:
                pwd_hash = hash_password("admin123")
                self.cursor.execute(
                    "INSERT INTO usuarios (username, password_hash, rol) VALUES (?,?,?)",
                    ("admin", pwd_hash, "admin"),
                )
                self.conn.commit()
        except sqlite3.OperationalError:
            pass

    def execute_query(self, query, params=()):
        self.cursor.execute(query, params)
        if not getattr(self, "_transacciones", 0):
            self.conn.commit()
        return self.cursor

    @contextlib.contextmanager
    def transaccion(self):
        """Agrupa muchas escrituras en UNA confirmación (y las revierte todas si algo falla).

        Dentro del bloque, execute_query no confirma en cada llamada. Cada commit sincroniza el archivo en disco:
        con cientos de filas (p. ej. una toma de inventario) y la base en un disco externo, confirmar fila por fila
        tardaba tanto que macOS marcaba la app como «no responde». Admite bloques anidados."""
        self._transacciones = getattr(self, "_transacciones", 0) + 1
        try:
            yield self.cursor
        except Exception:
            self._transacciones -= 1
            if not self._transacciones:
                self.conn.rollback()
            raise
        self._transacciones -= 1
        if not self._transacciones:
            self.conn.commit()

    def fetch_all(self, query, params=()):
        self.cursor.execute(query, params)
        return self.cursor.fetchall()

    def fetch_one(self, query, params=()):
        self.cursor.execute(query, params)
        return self.cursor.fetchone()

    def guardar_reporte_mensual(self, metadata, records):
        try:
            fecha_inicio = metadata.get("desde", "")
            fecha_fin = metadata.get("hasta", "")
            pct_sugerido = metadata.get("pct_sugerido", 0.0)
            total_global = sum(r["total_venta"] for r in records)

            query_header = """
                INSERT INTO reportes_ventas 
                (fecha_inicio_periodo, fecha_fin_periodo, total_venta_reportada, porcentaje_sugerido, observaciones)
                VALUES (?, ?, ?, ?, ?)
            """
            self.cursor.execute(
                query_header,
                (
                    fecha_inicio,
                    fecha_fin,
                    total_global,
                    pct_sugerido,
                    "Carga desde CSV",
                ),
            )
            reporte_id = self.cursor.lastrowid

            query_detail = """
                INSERT INTO detalle_reportes_ventas 
                (reporte_id, codigo_producto, nombre_producto, dia_semana, cantidad, promedio_medida, total_venta, total_costo, total_utilidad)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """

            data_tuples = []
            for r in records:
                data_tuples.append(
                    (
                        reporte_id,
                        r["code"],
                        r["desc"],
                        r["day"],
                        r["qty"],
                        r.get("prom", 0.0),
                        r["total_venta"],
                        r.get("total_costo", 0.0),
                        r.get("total_utilidad", 0.0),
                    )
                )

            self.cursor.executemany(query_detail, data_tuples)
            self.conn.commit()
            return (
                True,
                f"Reporte guardado con éxito. ID: {reporte_id}. {len(records)} registros.",
            )

        except Exception as e:
            self.conn.rollback()
            return False, f"Error al guardar reporte: {str(e)}"

    def obtener_reportes_registrados(self):
        query = """
            SELECT id, fecha_inicio_periodo, fecha_fin_periodo, total_venta_reportada, porcentaje_sugerido, fecha_registro 
            FROM reportes_ventas ORDER BY id DESC
        """
        return self.fetch_all(query)

    def obtener_detalle_reporte(self, reporte_id):
        query = """
            SELECT codigo_producto, nombre_producto, dia_semana, cantidad, promedio_medida, total_venta, total_costo, total_utilidad
            FROM detalle_reportes_ventas WHERE reporte_id = ?
        """
        return self.fetch_all(query, (reporte_id,))

    def eliminar_reporte(self, reporte_id):
        try:
            self.execute_query(
                "DELETE FROM reportes_ventas WHERE id = ?", (reporte_id,)
            )
            return True, "Reporte eliminado."
        except Exception as e:
            return False, str(e)

    def obtener_todos_codigos_menu(self):
        query = "SELECT codigo FROM menu_items"
        resultados = self.fetch_all(query)
        return [r[0] for r in resultados]
