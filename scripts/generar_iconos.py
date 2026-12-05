"""Genera los íconos de la aplicación a partir del logo de Italos (assets/imgs/restaurant.png).

    python scripts/generar_iconos.py

Produce assets/icons/app.ico (Windows: ejecutable, instalador, accesos directos y ventana) y assets/icons/app.icns
(macOS). Usa Pillow, así que funciona en Windows y macOS. Los íconos se versionan en el repositorio: solo hace falta
volver a generarlos si cambia el logo. El ícono propio de cada restaurante (Datos del restaurante) se aplica en
tiempo de ejecución y no reemplaza a estos.
"""

import os
import sys

from PIL import Image

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
LOGO = os.path.join(RAIZ, "assets", "imgs", "restaurant.png")
ICO = os.path.join(RAIZ, "assets", "icons", "app.ico")
ICNS = os.path.join(RAIZ, "assets", "icons", "app.icns")


def cuadrado(img, lado):
    """Centra la imagen en un lienzo cuadrado transparente y la escala a lado×lado."""
    img = img.convert("RGBA")
    m = max(img.size)
    lienzo = Image.new("RGBA", (m, m), (0, 0, 0, 0))
    lienzo.paste(img, ((m - img.width) // 2, (m - img.height) // 2), img)
    return lienzo.resize((lado, lado), Image.LANCZOS)


def main():
    logo = Image.open(LOGO)
    base = cuadrado(logo, 1024)
    base.save(ICO, format="ICO", sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])
    base.save(ICNS, format="ICNS",
              append_images=[base.resize((s, s), Image.LANCZOS) for s in (16, 32, 64, 128, 256, 512)])
    print(f"Íconos generados desde {os.path.basename(LOGO)}:\n  {os.path.abspath(ICO)}\n  {os.path.abspath(ICNS)}")


if __name__ == "__main__":
    sys.exit(main())
