""" Descarga de PDFs y registro de documentos en SQLite """
import hashlib
import os
import re
import time
from datetime import datetime
from urllib.parse import unquote, urlparse

import requests

from config import BASE_DIR, CARPETA_PDFS, HEADERS, PAUSA, TIMEOUT

RUTA_TEMPORAL = os.path.join(CARPETA_PDFS, ".descarga.tmp")


# ---------------------------------------------------------------- utilidades

def a_relativa(ruta_absoluta):
    """pdfs/archivo.pdf en vez de C:/Users/.../pdfs/archivo.pdf"""
    return os.path.relpath(ruta_absoluta, BASE_DIR)


def a_absoluta(ruta_relativa):
    return os.path.join(BASE_DIR, ruta_relativa)


def archivo_existe(ruta_relativa):
    return bool(ruta_relativa) and os.path.isfile(a_absoluta(ruta_relativa))


def nombre_seguro(url):
    """Nombre de archivo a partir de la URL, sin caracteres problemáticos."""
    nombre = unquote(os.path.basename(urlparse(url).path)) or "documento.pdf"
    nombre = re.sub(r"[^\w.\-]", "_", nombre)
    if not nombre.lower().endswith(".pdf"):
        nombre += ".pdf"
    return nombre


def calcular_sha256(ruta):
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for bloque in iter(lambda: f.read(65536), b""):
            h.update(bloque)
    return h.hexdigest()


def ruta_disponible(con, nombre, url, sha):
    """
    Regresa una ruta relativa libre para guardar el PDF.
    Si ese nombre ya lo usa OTRO documento con contenido distinto, agrega
    _2, _3, ... para no sobrescribirlo (ej. dos 'ACTA_1.pdf' de años distintos).
    """
    base, ext = os.path.splitext(nombre)
    n = 1
    candidato = nombre
    while True:
        ruta = a_relativa(os.path.join(CARPETA_PDFS, candidato))
        otros = con.execute(
            "SELECT sha256 FROM documentos WHERE ruta_local = ? AND url <> ?",
            (ruta, url)).fetchall()
        # Hay conflicto si otro documento con contenido DISTINTO usa ese nombre
        conflicto = any(fila["sha256"] != sha for fila in otros)
        if archivo_existe(ruta):
            # Un archivo que ya está en la carpeta solo se reemplaza si es nuestro
            propio = con.execute(
                "SELECT 1 FROM documentos WHERE ruta_local = ? AND url = ?",
                (ruta, url)).fetchone()
            libre = propio is not None and not conflicto
        else:
            libre = not conflicto
        if libre:
            return ruta
        n += 1
        candidato = f"{base}_{n}{ext}"


# ---------------------------------------------------------------- descarga

def descargar_a_archivo(url, ruta_destino):
    """Descarga la URL por partes a ruta_destino y verifica que sea un PDF."""
    with requests.get(url, headers=HEADERS, timeout=TIMEOUT, stream=True) as r:
        r.raise_for_status()
        with open(ruta_destino, "wb") as f:
            for bloque in r.iter_content(65536):
                f.write(bloque)
    with open(ruta_destino, "rb") as f:
        if b"%PDF" not in f.read(1024):
            raise ValueError("el archivo descargado no es un PDF")


def guardar_registro(con, acta, ruta, sha, estado, error):
    """Inserta o actualiza el registro del documento (uno por URL)."""
    con.execute("""
        INSERT INTO documentos
            (url, nombre, pagina_origen, ruta_local, sha256, estado, error, actualizado)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(url) DO UPDATE SET
            nombre = excluded.nombre,
            pagina_origen = excluded.pagina_origen,
            ruta_local = excluded.ruta_local,
            sha256 = excluded.sha256,
            estado = excluded.estado,
            error = excluded.error,
            actualizado = excluded.actualizado
    """, (acta["url"], acta["texto"], acta["pagina_origen"], ruta, sha,
          estado, error, datetime.now().isoformat(timespec="seconds")))
    con.commit()  # se guarda cada documento: si se interrumpe, no se pierde lo avanzado


def procesar_acta(con, acta):
    """
    Descarga un acta solo si hace falta.
    Regresa: 'existente', 'nuevo', 'recuperado' (faltaba el archivo) o 'error'.
    """
    url = acta["url"]
    fila = con.execute("SELECT * FROM documentos WHERE url = ?", (url,)).fetchone()

    # 1) Ya descargado y el archivo sigue en la carpeta -> no se vuelve a bajar
    if fila and fila["estado"] == "descargado" and archivo_existe(fila["ruta_local"]):
        return "existente"

    # 2) Estaba registrado como descargado pero alguien borró el archivo
    faltaba = fila is not None and fila["estado"] == "descargado"

    try:
        descargar_a_archivo(url, RUTA_TEMPORAL)
        sha = calcular_sha256(RUTA_TEMPORAL)

        # Mismo contenido que otro documento ya guardado (otra URL)? Reutilizamos su archivo
        igual = con.execute(
            "SELECT ruta_local FROM documentos "
            "WHERE sha256 = ? AND estado = 'descargado' AND url <> ?",
            (sha, url)).fetchone()
        if igual and archivo_existe(igual["ruta_local"]):
            os.remove(RUTA_TEMPORAL)
            ruta = igual["ruta_local"]
        else:
            ruta = ruta_disponible(con, nombre_seguro(url), url, sha)
            os.replace(RUTA_TEMPORAL, a_absoluta(ruta))

        guardar_registro(con, acta, ruta, sha, "descargado", None)
        return "recuperado" if faltaba else "nuevo"

    except (requests.RequestException, OSError, ValueError) as error:
        if os.path.exists(RUTA_TEMPORAL):
            os.remove(RUTA_TEMPORAL)
        guardar_registro(con, acta, None, None, "error", str(error))
        print(f"    [ERROR] {acta['texto'] or url}: {error}")
        return "error"

    finally:
        time.sleep(PAUSA)


def descargar_actas(con, actas, limite=None):
    """Recorre la lista de actas y descarga las que falten. Regresa un resumen."""
    os.makedirs(CARPETA_PDFS, exist_ok=True)
    resumen = {"existente": 0, "nuevo": 0, "recuperado": 0, "error": 0}
    descargas = 0
    total = len(actas)

    for i, acta in enumerate(actas, start=1):
        # Con --limite solo cuenta lo que realmente se intenta bajar
        if limite is not None and descargas >= limite:
            fila = con.execute("SELECT estado, ruta_local FROM documentos WHERE url = ?",
                               (acta["url"],)).fetchone()
            if not (fila and fila["estado"] == "descargado"
                    and archivo_existe(fila["ruta_local"])):
                continue

        resultado = procesar_acta(con, acta)
        resumen[resultado] += 1
        if resultado != "existente":
            descargas += 1
            print(f"[{i}/{total}] {resultado.upper():10} {acta['texto'] or acta['url']}")

    return resumen