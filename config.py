""" Configuración compartida del proyecto """
import os

# Carpeta raíz del proyecto (donde está este archivo)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

CARPETA_PDFS = os.path.join(BASE_DIR, "pdfs")       # PDFs descargados
CARPETA_DATOS = os.path.join(BASE_DIR, "data")
RUTA_DB = os.path.join(CARPETA_DATOS, "actas.db")   # registro + índice (SQLite)
RUTA_URLS = os.path.join(BASE_DIR, "urls.json")     # URLs a escanear (editable)

# Página de actas de la facultad: de aquí salen el historial (2000-2023)
# y los acuerdos de sesiones del H. Colegio (2023 en adelante)
URL_INICIAL = "https://fi-ing.unison.mx/actas/"

HEADERS = {"User-Agent": "Mozilla/5.0 (proyecto escolar buscador-actas)"}
PAUSA = 1            # segundos entre peticiones al sitio
TIMEOUT = 30         # segundos máximos de espera por petición