"""
Puesta a punto de Control de formación en un servidor nuevo.

Requisitos previos (manuales):
  1. PostgreSQL 18 instalado y en marcha (con la contraseña del usuario postgres).
  2. Node.js (para compilar el frontend).
  3. El entorno conda creado y activado:
         conda env create -f backend/environment.yml
         conda activate control-formacion

Después, desde la raíz del repositorio y con el entorno activado:

    python desplegar.py                      # todo, con preguntas
    python desplegar.py --comprobar          # solo verifica requisitos, no cambia nada
    python desplegar.py --importar "database/CONTROL ACTIVIDADES FORMATIVAS.xlsx"

Pasos (se puede relanzar: salta lo que ya está hecho):
  1. Comprueba Python, paquetes, Node y psql.
  2. Crea el .env (clave secreta y contraseña de la BD generadas) si no existe.
  3. Crea el rol y la base de datos en PostgreSQL si no existen.
  4. Compila el frontend (npm ci + npm run build).
  5. Aplica las migraciones y recoge los estáticos.
  6. Crea el primer usuario administrador si no hay ninguno.
  7. (Opcional) Importa el Excel de actividades formativas.
  8. Muestra cómo arrancarlo como servicio de Windows (NSSM).
"""

import argparse
import getpass
import glob
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
BACKEND = RAIZ / "backend"
FRONTEND = RAIZ / "frontend"
ENV = RAIZ / ".env"
ENV_EJEMPLO = RAIZ / ".env.example"
PAQUETES = {
    "django": "Django", "rest_framework": "djangorestframework", "psycopg": "psycopg",
    "environ": "django-environ", "whitenoise": "whitenoise", "waitress": "waitress",
    "xlsxwriter": "XlsxWriter", "openpyxl": "openpyxl",
}


# --- Utilidades ---------------------------------------------------------------

def paso(n, titulo):
    print(f"\n=== {n}. {titulo} " + "=" * max(3, 60 - len(titulo)))


def ok(msg):
    print(f"  [OK] {msg}")


def aviso(msg):
    print(f"  [!]  {msg}")


def fallo(msg):
    print(f"\n  [ERROR] {msg}")
    sys.exit(1)


def preguntar(texto, defecto=None):
    sufijo = f" [{defecto}]" if defecto not in (None, "") else ""
    respuesta = input(f"  {texto}{sufijo}: ").strip()
    return respuesta or (defecto or "")


def confirmar(texto, defecto=True):
    respuesta = input(f"  {texto} [{'S/n' if defecto else 's/N'}]: ").strip().lower()
    return defecto if not respuesta else respuesta in ("s", "si", "sí", "y", "yes")


def ejecutar(cmd, cwd=None, entrada=None, entorno=None):
    """Ejecuta un comando mostrando su salida; aborta si falla."""
    print(f"  $ {' '.join(str(c) for c in cmd)}")
    try:
        subprocess.run([str(c) for c in cmd], cwd=cwd, check=True, input=entrada, text=bool(entrada),
                       env={**os.environ, **(entorno or {})})
    except FileNotFoundError:
        fallo(f"No se encuentra el programa: {cmd[0]}")
    except subprocess.CalledProcessError as exc:
        fallo(f"El comando falló (código {exc.returncode}). Corrige el problema y vuelve a lanzar desplegar.py.")


def buscar_psql():
    ruta = shutil.which("psql")
    if ruta:
        return ruta
    candidatos = sorted(glob.glob(r"C:\Program Files\PostgreSQL\*\bin\psql.exe")
                        + glob.glob(r"D:\Program Files\PostgreSQL\*\bin\psql.exe")
                        + glob.glob(r"D:\ProgramFiles\PostgreSQL\*\bin\psql.exe"), reverse=True)
    return candidatos[0] if candidatos else None


# --- 1. Requisitos ------------------------------------------------------------

def comprobar_requisitos(necesita_psql):
    paso(1, "Requisitos")
    if sys.version_info < (3, 12):
        fallo(f"Hace falta Python 3.12 o superior (esto es {sys.version.split()[0]}). "
              "Activa el entorno: conda activate control-formacion")
    ok(f"Python {sys.version.split()[0]} ({sys.executable})")

    faltan = []
    for modulo, paquete in PAQUETES.items():
        try:
            __import__(modulo)
        except ImportError:
            faltan.append(paquete)
    if faltan:
        fallo("Faltan paquetes de Python: " + ", ".join(faltan) + ".\n"
              "  Crea o actualiza el entorno conda:\n"
              "    conda env create -f backend/environment.yml     (o: conda env update -f backend/environment.yml)\n"
              "    conda activate control-formacion")
    ok("Paquetes de Python instalados")

    npm = shutil.which("npm")
    if not npm:
        fallo("No se encuentra npm. Instala Node.js (versión LTS) y vuelve a abrir la terminal.")
    version = subprocess.run([shutil.which("node") or "node", "--version"], capture_output=True, text=True).stdout.strip()
    ok(f"Node {version}")
    try:
        if int(version.lstrip("v").split(".")[0]) < 20:
            aviso("Node anterior a la 20: Vite puede no funcionar. Se recomienda la versión LTS actual.")
    except ValueError:
        pass

    psql = buscar_psql()
    if necesita_psql and not psql:
        fallo("No se encuentra psql (cliente de PostgreSQL). Añade la carpeta bin de PostgreSQL al PATH.")
    if psql:
        ok(f"psql: {psql}")
    return npm, psql


# --- 2. .env --------------------------------------------------------------------

def crear_env():
    paso(2, "Configuración (.env)")
    if ENV.is_file():
        ok(".env ya existe: no se toca.")
        return
    if not ENV_EJEMPLO.is_file():
        fallo("Falta .env.example en la raíz del repositorio.")

    print("  Se creará el .env. Pulsa Enter para aceptar el valor propuesto.\n")
    equipo = socket.gethostname()
    hosts = preguntar("Nombres/IP con los que se accederá a la app, separados por comas",
                      f"localhost,127.0.0.1,{equipo}")
    puerto = preguntar("Puerto de la aplicación", "8002")
    db_host = preguntar("Servidor de PostgreSQL", "localhost")
    db_puerto = preguntar("Puerto de PostgreSQL", "5432")
    clave_bd = preguntar("Contraseña para el rol de la base de datos (vacío = generar una)")
    if not clave_bd:
        clave_bd = secrets.token_urlsafe(24)
        print("  (contraseña de la BD generada; queda guardada en el .env)")

    valores = {
        "DJANGO_SECRET_KEY": secrets.token_urlsafe(50),
        "DJANGO_DEBUG": "False",
        "DJANGO_ALLOWED_HOSTS": hosts,
        "DJANGO_CSRF_TRUSTED_ORIGINS": "",  # solo hace falta en desarrollo (servidor de Vite)
        "APP_PORT": puerto,
        "DB_PASSWORD": clave_bd,
        "DB_HOST": db_host,
        "DB_PORT": db_puerto,
    }
    texto = ENV_EJEMPLO.read_text(encoding="utf-8")
    for clave, valor in valores.items():
        texto, n = re.subn(rf"^{clave}=.*$", lambda _m, c=clave, v=valor: f"{c}={v}", texto, flags=re.M)
        if n != 1:
            fallo(f"No encuentro {clave} en .env.example.")
    ENV.write_text(texto, encoding="utf-8")
    ok(f".env creado en {ENV}")
    aviso("El .env contiene secretos: no lo subas a ningún sitio (ya está en .gitignore).")


def leer_env():
    import environ
    env = environ.Env()
    environ.Env.read_env(ENV)
    return env


# --- 3. Base de datos --------------------------------------------------------------

def conexion_app_ok(env):
    import psycopg
    try:
        with psycopg.connect(dbname=env("DB_NAME"), user=env("DB_USER"), password=env("DB_PASSWORD"),
                             host=env("DB_HOST"), port=env("DB_PORT"), connect_timeout=5):
            return True
    except Exception:
        return False


def crear_base_de_datos(psql):
    paso(3, "Base de datos")
    env = leer_env()
    if conexion_app_ok(env):
        ok(f"La base «{env('DB_NAME')}» ya existe y el rol «{env('DB_USER')}» puede conectarse.")
        return
    print(f"  Se creará el rol y la base «{env('DB_NAME')}» con database/01_crear_bd.sql.")
    usuario_admin = preguntar("Usuario administrador de PostgreSQL", "postgres")
    clave_admin = getpass.getpass(f"  Contraseña de «{usuario_admin}» en PostgreSQL: ")
    # Ninguna contraseña va en la línea de comandos (se vería en la lista de procesos):
    # la del administrador, por variable de entorno; la del rol, por la entrada estándar.
    clave = env("DB_PASSWORD").replace("'", "''")
    sql = (RAIZ / "database" / "01_crear_bd.sql").read_text(encoding="utf-8")
    ejecutar([psql, "-U", usuario_admin, "-h", env("DB_HOST"), "-p", env("DB_PORT"), "-d", "postgres",
              "-v", "ON_ERROR_STOP=1", "-f", "-"],
             entrada=f"\\set password '{clave}'\n{sql}", entorno={"PGPASSWORD": clave_admin})
    if not conexion_app_ok(env):
        fallo("La base se creó pero el rol de la aplicación no puede conectarse. "
              "Revisa pg_hba.conf (debe permitir contraseña, método scram-sha-256) y los valores DB_* del .env.")
    ok("Rol y base de datos creados.")


# --- 4. Frontend -----------------------------------------------------------------------

def compilar_frontend(npm):
    paso(4, "Frontend (React)")
    ejecutar([npm, "ci"], cwd=FRONTEND)
    ejecutar([npm, "run", "build"], cwd=FRONTEND)
    if not (FRONTEND / "dist" / "index.html").is_file():
        fallo("El build terminó sin generar frontend/dist/index.html.")
    ok("frontend/dist generado.")


# --- 5. Django ----------------------------------------------------------------------------

def manage(*args):
    ejecutar([sys.executable, "manage.py", *args], cwd=BACKEND)


def preparar_django():
    paso(5, "Migraciones y estáticos")
    manage("check")
    manage("migrate")
    manage("collectstatic", "--noinput")
    ok("Base de datos migrada y estáticos recogidos.")


# --- 6. Usuario administrador ------------------------------------------------------------

def crear_administrador():
    paso(6, "Usuario administrador")
    sys.path.insert(0, str(BACKEND))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    import django
    django.setup()
    from django.contrib.auth.models import Group, User
    from django.contrib.auth.password_validation import validate_password
    from django.core.exceptions import ValidationError

    if User.objects.exists():
        ok("Ya hay usuarios: no se crea ninguno.")
        return
    print("  Se creará el primer usuario, con acceso total (aplicación y /admin).\n"
          "  Después podrás crear más usuarios en /admin y asignarles el grupo\n"
          "  «Administrador» (editan) o «Lector» (solo consultan).\n")
    usuario = preguntar("Nombre de usuario", "admin")
    while True:
        clave = getpass.getpass("  Contraseña: ")
        if clave != getpass.getpass("  Repite la contraseña: "):
            aviso("No coinciden. Inténtalo de nuevo.")
            continue
        try:
            validate_password(clave, User(username=usuario))
        except ValidationError as exc:
            aviso("Contraseña no válida: " + " ".join(exc.messages))
            continue
        break
    admin = User.objects.create_superuser(username=usuario, password=clave)
    grupo = Group.objects.filter(name="Administrador").first()
    if grupo:
        admin.groups.add(grupo)
    ok(f"Usuario «{usuario}» creado.")


# --- 7. Importación (opcional) -------------------------------------------------------------

def importar_excel(ruta):
    paso(7, "Importación del Excel")
    fichero = Path(ruta)
    if not fichero.is_absolute():
        fichero = RAIZ / fichero
    if not fichero.is_file():
        fallo(f"No existe el fichero: {fichero}")
    print("  Primero una SIMULACIÓN (no escribe nada):\n")
    manage("importar_excel", str(fichero))
    if confirmar("\n  ¿Importar de verdad?", defecto=False):
        manage("importar_excel", str(fichero), "--confirmar")
        ok("Importación realizada.")
    else:
        aviso("No se importó. Puedes hacerlo luego con:  python backend/manage.py importar_excel <fichero> --confirmar")


# --- 8. Resumen -----------------------------------------------------------------------------

def resumen():
    paso(8, "Siguiente paso: arrancarlo")
    env = leer_env()
    puerto = env.int("APP_PORT", default=8002)
    print(f"""
  Prueba manual (Ctrl+C para parar):
      python run.py
  y abre  http://localhost:{puerto}/

  Como servicio de Windows con NSSM (ejecuta esto en una terminal de administrador):
      nssm install ControlFormacion "{sys.executable}" "{RAIZ / 'run.py'}"
      nssm set ControlFormacion AppDirectory "{RAIZ}"
      nssm set ControlFormacion AppStdout "{RAIZ / 'logs' / 'servicio.log'}"
      nssm set ControlFormacion AppStderr "{RAIZ / 'logs' / 'servicio.log'}"
      nssm set ControlFormacion AppRotateFiles 1
      nssm set ControlFormacion Start SERVICE_AUTO_START
      nssm start ControlFormacion

  Para que otros equipos de la red entren, abre el puerto en el firewall:
      netsh advfirewall firewall add rule name="Control Formacion" dir=in action=allow protocol=TCP localport={puerto}

  Recuerda:
    - La conexión es HTTP sin cifrar: úsala solo en una red interna de confianza.
    - Programa copias de seguridad periódicas con pg_dump (contienen datos personales).
    - Tras cada actualización del código:  git pull, npm ci && npm run build,
      python backend/manage.py migrate, python backend/manage.py collectstatic --noinput,
      y reinicia el servicio.
""")


# --- Programa principal -----------------------------------------------------------------------

def main():
    p = argparse.ArgumentParser(description="Puesta a punto de Control de formación.")
    p.add_argument("--comprobar", action="store_true", help="Solo comprueba los requisitos; no cambia nada")
    p.add_argument("--sin-bd", action="store_true", help="No crea el rol ni la base de datos (ya existen)")
    p.add_argument("--sin-frontend", action="store_true", help="No compila el frontend")
    p.add_argument("--sin-usuario", action="store_true", help="No pregunta por el usuario administrador")
    p.add_argument("--importar", metavar="FICHERO", help="Tras preparar todo, importa este Excel")
    args = p.parse_args()

    npm, psql = comprobar_requisitos(necesita_psql=not args.sin_bd)
    if args.comprobar:
        print("\nTodo en orden. Lanza  python desplegar.py  para continuar.")
        return

    crear_env()
    if not args.sin_bd:
        crear_base_de_datos(psql)
    if not args.sin_frontend:
        compilar_frontend(npm)
    preparar_django()
    if not args.sin_usuario:
        crear_administrador()
    if args.importar:
        importar_excel(args.importar)
    resumen()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nCancelado.")
        sys.exit(130)
