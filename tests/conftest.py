import pytest


@pytest.fixture(autouse=True)
def _config_aislada(tmp_path, monkeypatch):
    """Ninguna prueba toca el config.json real del usuario (ruta de la BD y restaurantes recientes)."""
    from app.database import config

    monkeypatch.setattr(config, "CONFIG_FILE", str(tmp_path / "config_pruebas.json"))


@pytest.fixture(autouse=True)
def _tema_por_defecto():
    """El tema de colores es estado global de la app: cada prueba termina con el rojo Italos."""
    yield
    from app.utils import tema

    if not tema.es_defecto():
        tema.establecer()
        try:
            from PyQt5.QtWidgets import QApplication

            app = QApplication.instance()
            if app is not None:
                tema.aplicar(app)
        except ImportError:
            pass
