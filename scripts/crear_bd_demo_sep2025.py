"""Base de demostración: SEPTIEMBRE 2025 completo con datos reales del cliente (ver docs/demo_septiembre_2025.md).

    python scripts/crear_bd_demo_sep2025.py                    # -> C:/temp/italos_demo_sep2025.db
    python scripts/crear_bd_demo_sep2025.py C:/ruta/demo.db

Ventas por plato del POS, compras recibidas, inventario con conteos de apertura y cierre, planilla de dos quincenas,
gastos del mes por canal, presupuesto y diario de caja. Usuarios: admin/admin123, gerente/gerente123,
empleado/empleado123. No toca la configuración de la app: ábrala desde el inicio de sesión con
«Restaurante → Abrir otra base de datos…».
"""
import os
import sys

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, RAIZ)
sys.path.insert(0, os.path.join(RAIZ, "tests", "e2e"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def main(destino):
    from PyQt5.QtWidgets import QApplication, QMessageBox

    from app.controllers.auth_controller import hash_password
    from app.database.connection import DatabaseManager
    import escenario_sep2025 as S

    destino = os.path.abspath(destino)
    if os.path.exists(destino):
        sys.exit(f"Ya existe {destino}; bórrelo o indique otra ruta.")
    app = QApplication.instance() or QApplication(sys.argv)  # noqa: F841 (el presupuesto usa el diálogo real)
    for nombre in ("information", "warning", "critical"):
        setattr(QMessageBox, nombre, staticmethod(lambda *a, **k: QMessageBox.Ok))
    QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)

    db = DatabaseManager(destino)
    e = S.construir(db)
    S.preparar_presupuesto(db, e)
    for usuario, clave, rol in (("gerente", "gerente123", "gerente"), ("empleado", "empleado123", "empleado")):
        db.execute_query("INSERT INTO usuarios (username, password_hash, rol) VALUES (?,?,?)",
                         (usuario, hash_password(clave), rol))
    db.conn.close()
    print(f"Base demo creada: {destino}")
    print(f"  {len(e.plan.platos)} platos · ventas por plato {e.plan.total_platos:,.2f} · "
          f"compras {sum(e.plan.compras.values()):,.2f} · planilla bruta 4,912.39")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "C:/temp/italos_demo_sep2025.db")
