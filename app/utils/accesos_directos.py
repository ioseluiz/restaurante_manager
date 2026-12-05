"""Windows: hace que los accesos directos de la app (escritorio, menú Inicio, barra de tareas anclada) usen el ícono del
restaurante, o vuelvan al de Italos.

El instalador crea los accesos directos con el ícono del ejecutable (Italos). Aquí se guarda el ícono propio como .ico
en la carpeta de datos del usuario y se cambia la propiedad «Icono» de cada acceso directo con WScript.Shell
(PowerShell). Los accesos directos de «todos los usuarios» pueden necesitar permisos de administrador: si no se puede,
se informa y no se cambia nada más.
"""
import glob
import os
import subprocess
import sys

NOMBRES = ("italos", "restaurante manager")


def carpetas_accesos():
    """Carpetas donde el instalador (o el usuario) deja accesos directos de la app."""
    ap, pd, up = os.environ.get("APPDATA", ""), os.environ.get("PROGRAMDATA", ""), os.environ.get("USERPROFILE", "")
    publico = os.environ.get("PUBLIC", "")
    return [c for c in (
        os.path.join(up, "Desktop"), os.path.join(publico, "Desktop"),
        os.path.join(ap, "Microsoft", "Windows", "Start Menu", "Programs"),
        os.path.join(pd, "Microsoft", "Windows", "Start Menu", "Programs"),
        os.path.join(ap, "Microsoft", "Internet Explorer", "Quick Launch", "User Pinned", "TaskBar"),
    ) if c and os.path.isdir(c)]


def buscar_accesos(carpetas=None):
    """Accesos directos (.lnk) de la app: los que tienen «Italos» o «Restaurante Manager» en el nombre."""
    encontrados = []
    for carpeta in carpetas if carpetas is not None else carpetas_accesos():
        for ruta in glob.glob(os.path.join(carpeta, "**", "*.lnk"), recursive=True):
            nombre = os.path.basename(ruta).lower()
            if any(n in nombre for n in NOMBRES) and "desinstalar" not in nombre and "uninstall" not in nombre:
                encontrados.append(ruta)
    return sorted(set(encontrados))


def guardar_ico(datos_png, carpeta=None):
    """Convierte el ícono (PNG) a .ico multi-tamaño en la carpeta de datos de la app. Devuelve la ruta."""
    from io import BytesIO

    from PIL import Image

    from app.database.config import APP_DIR

    carpeta = carpeta or APP_DIR
    os.makedirs(carpeta, exist_ok=True)
    ruta = os.path.join(carpeta, "icono_restaurante.ico")
    Image.open(BytesIO(datos_png)).convert("RGBA").save(
        ruta, format="ICO", sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])
    return ruta


def _ps_cadena(texto):
    return "'" + str(texto).replace("'", "''") + "'"


def aplicar_icono(ruta_ico=None, accesos=None, ejecutar=subprocess.run):
    """Cambia el ícono de los accesos directos. `ruta_ico` None = volver al ícono del programa (Italos).

    Devuelve (actualizados, errores)."""
    if sys.platform != "win32":
        return [], ["Los accesos directos solo se pueden actualizar en Windows."]
    accesos = buscar_accesos() if accesos is None else accesos
    if not accesos:
        return [], ["No se encontraron accesos directos de la app (escritorio / menú Inicio)."]
    actualizados, errores = [], []
    for lnk in accesos:
        icono = (f"{_ps_cadena(ruta_ico + ',0')}" if ruta_ico else "$s.TargetPath + ',0'")
        script = (f"$w = New-Object -ComObject WScript.Shell; $s = $w.CreateShortcut({_ps_cadena(lnk)}); "
                  f"$s.IconLocation = {icono}; $s.Save()")
        try:
            r = ejecutar(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                         capture_output=True, text=True, timeout=30)
            if r.returncode == 0:
                actualizados.append(lnk)
            else:
                errores.append(f"{os.path.basename(lnk)}: {(r.stderr or '').strip().splitlines()[-1:] or 'sin permiso'}")
        except Exception as e:
            errores.append(f"{os.path.basename(lnk)}: {e}")
    if actualizados:
        try:  # que el Explorador muestre el ícono nuevo sin reiniciar
            ejecutar(["ie4uinit.exe", "-show"], capture_output=True, timeout=15)
        except Exception:
            pass
    return actualizados, errores
