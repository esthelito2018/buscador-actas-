""" Recorrido de las páginas de actas y punto de entrada del scraper

Uso:
    python scraper.py                    recorre todas las URLs y descarga lo nuevo
    python scraper.py --agregar URL      agrega una URL a urls.json (sin tocar el código)
    python scraper.py --urls             muestra las URLs registradas
    python scraper.py --solo-listar      recorre y muestra las actas, sin descargar
    python scraper.py --limite 5         descarga como máximo 5 actas nuevas (pruebas)
    python scraper.py --estado           resumen del registro y archivos faltantes
"""
import argparse
import json
import os
import re
import time
from collections import Counter, deque
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from config import HEADERS, PAUSA, RUTA_URLS, TIMEOUT, URL_INICIAL
from db import conectar
from descargas import archivo_existe, descargar_actas

PROFUNDIDAD_MAX = 2  # inicio (0) -> páginas de año (1) -> una página más (2)
MAX_PAGINAS = 100    # tope de páginas HTML visitadas por cada URL inicial

# Palabras que indican documentos de sesiones: acta(s), acuerdo(s), sesión(es).
# Se buscan como palabra suelta para evitar falsos positivos como "contactar".
PATRON_ACTA = re.compile(r"(?<![a-z])(actas?|acuerdos?|sesi[oó]n(es)?)(?![a-z])")


# ---------------------------------------------------------------- URLs

def guardar_urls(urls):
    with open(RUTA_URLS, "w", encoding="utf-8") as f:
        json.dump({"urls": urls}, f, indent=2, ensure_ascii=False)


def cargar_urls():
    """Lee urls.json. Si no existe, lo crea con la URL inicial."""
    if not os.path.exists(RUTA_URLS):
        guardar_urls([URL_INICIAL])
    try:
        with open(RUTA_URLS, encoding="utf-8") as f:
            return json.load(f).get("urls", [])
    except (json.JSONDecodeError, OSError) as error:
        print(f"[ERROR] No se pudo leer {RUTA_URLS}: {error}")
        return []


def agregar_url(url):
    partes = urlparse(url)
    if partes.scheme not in ("http", "https") or not partes.netloc:
        print(f"[ERROR] URL no válida: {url}")
        return False
    urls = cargar_urls()
    if url in urls:
        print(f"La URL ya estaba registrada: {url}")
        return False
    urls.append(url)
    guardar_urls(urls)
    print(f"URL agregada: {url}")
    print("Corre 'python scraper.py' para descargar sus actas.")
    return True


# ---------------------------------------------------------------- recorrido

def get_page_content(url):
    """Descarga el HTML de una página. Regresa None si falla."""
    try:
        response = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
        response.raise_for_status()
        return response.text
    except requests.RequestException as error:
        print(f"[ERROR] No se pudo abrir {url}: {error}")
        return None
    finally:
        time.sleep(PAUSA)


def limpiar(texto):
    return " ".join(texto.split())  # quita saltos de línea y espacios raros


def get_links_from_page(html_content, base_url):
    """
    Regresa una lista de (url_absoluta, texto_del_enlace) sin repetidos.
    Si la misma URL aparece en varios enlaces (ej. un icono y luego el texto
    'ACTAS 2018'), se juntan sus textos para no perder el nombre.
    Si ningún enlace a esa URL tiene texto visible, se usa el alt de la
    imagen o el title del enlace.
    """
    soup = BeautifulSoup(html_content, "html.parser")
    visibles = {}   # url -> textos visibles (en orden de aparición)
    respaldo = {}   # url -> alt/title, por si no hay texto visible
    for a in soup.find_all("a", href=True):
        url = urljoin(base_url, a["href"]).split("#")[0]
        lista = visibles.setdefault(url, [])
        texto = limpiar(a.get_text(" "))
        if texto and texto not in lista:
            lista.append(texto)
        if not texto and url not in respaldo:
            img = a.find("img")
            alterno = limpiar((img.get("alt", "") if img else "") or a.get("title", ""))
            if alterno:
                respaldo[url] = alterno
    return [(url, " ".join(lista) or respaldo.get(url, ""))
            for url, lista in visibles.items()]


def es_pdf(url):
    """True si la ruta de la URL termina en .pdf (ignora ?parametros)."""
    return urlparse(url).path.lower().endswith(".pdf")


def mismo_sitio(url, url_base):
    """True si la URL está en el mismo dominio que la página de inicio."""
    return urlparse(url).netloc == urlparse(url_base).netloc


def menciona_acta(url, texto):
    """True si el texto del enlace o la ruta de la URL hablan de actas/acuerdos/sesiones."""
    ruta = urlparse(url).path.lower()
    return bool(PATRON_ACTA.search(texto.lower()) or PATRON_ACTA.search(ruta))


def es_acta(url, texto, url_base):
    """PDF del mismo sitio cuyo enlace o nombre de archivo dice 'acta'."""
    return es_pdf(url) and mismo_sitio(url, url_base) and menciona_acta(url, texto)


def es_pagina_de_actas(url, texto, url_base):
    """Página HTML del mismo sitio que vale la pena visitar (ej. ACTAS 2019)."""
    return (not es_pdf(url)
            and urlparse(url).scheme in ("http", "https")
            and mismo_sitio(url, url_base)
            and menciona_acta(url, texto))


def recorrer_sitio(url_inicial):
    """
    Recorre las páginas de actas a partir de url_inicial (búsqueda por niveles).
    Solo sigue páginas del mismo sitio que mencionan actas, sin repetir páginas
    y respetando PROFUNDIDAD_MAX y MAX_PAGINAS.
    Regresa una lista de diccionarios: {url, texto, pagina_origen}.
    """
    pendientes = deque([(url_inicial, 0)])
    visitadas = set()
    actas = {}  # url_pdf -> datos (un diccionario evita PDFs repetidos)

    while pendientes and len(visitadas) < MAX_PAGINAS:
        url, profundidad = pendientes.popleft()
        if url in visitadas:
            continue
        visitadas.add(url)
        print(f"[PÁGINA nivel {profundidad}] {url}")

        html = get_page_content(url)
        if html is None:
            continue  # error ya reportado; seguimos con las demás

        for link, texto in get_links_from_page(html, url):
            if es_acta(link, texto, url_inicial):
                if link not in actas:
                    actas[link] = {"url": link, "texto": texto,
                                   "pagina_origen": url}
            elif (profundidad < PROFUNDIDAD_MAX
                  and link not in visitadas
                  and es_pagina_de_actas(link, texto, url_inicial)):
                pendientes.append((link, profundidad + 1))

    return list(actas.values())


def recorrer_todas(urls):
    """Recorre cada URL registrada y junta las actas sin repetir."""
    todas = {}
    for url in urls:
        print(f"\n=== Recorriendo {url}")
        for acta in recorrer_sitio(url):
            todas.setdefault(acta["url"], acta)
    return list(todas.values())


# ---------------------------------------------------------------- reportes

def mostrar_estado(con):
    filas = con.execute("SELECT * FROM documentos").fetchall()
    descargados = [f for f in filas if f["estado"] == "descargado"]
    faltantes = [f for f in descargados if not archivo_existe(f["ruta_local"])]
    errores = [f for f in filas if f["estado"] == "error"]

    print(f"Documentos registrados: {len(filas)}")
    print(f"Descargados:            {len(descargados)}")
    print(f"Archivos faltantes:     {len(faltantes)}")
    print(f"Con error:              {len(errores)}")
    for f in faltantes:
        print(f"  [FALTA] {f['nombre']} -> {f['ruta_local']}")
    for f in errores:
        print(f"  [ERROR] {f['nombre']} -> {f['error']}")


def main():
    parser = argparse.ArgumentParser(description="Scraper de actas en PDF")
    parser.add_argument("--agregar", metavar="URL", help="agrega una URL a urls.json")
    parser.add_argument("--urls", action="store_true", help="muestra las URLs registradas")
    parser.add_argument("--solo-listar", action="store_true",
                        help="recorre y muestra las actas sin descargarlas")
    parser.add_argument("--limite", type=int, help="máximo de actas nuevas a descargar")
    parser.add_argument("--estado", action="store_true", help="resumen del registro")
    args = parser.parse_args()

    if args.agregar:
        agregar_url(args.agregar)
        return

    if args.urls:
        for url in cargar_urls():
            print(url)
        return

    if args.estado:
        with conectar() as con:
            mostrar_estado(con)
        return

    urls = cargar_urls()
    if not urls:
        print("No hay URLs registradas. Usa --agregar URL.")
        return

    actas = recorrer_todas(urls)
    print(f"\nSe encontraron {len(actas)} actas en total")

    if args.solo_listar:
        for acta in actas:
            print(f"- {acta['texto'] or '(sin texto)'} -> {acta['url']}")
        # Conteo por página de origen: sirve para revisar que no falte ningún año
        print("\n--- Actas por página ---")
        conteo = Counter(acta["pagina_origen"] for acta in actas)
        for pagina, cantidad in sorted(conteo.items()):
            print(f"{cantidad:4}  {pagina}")
        return

    print("Descargando las que falten...\n")
    con = conectar()
    try:
        resumen = descargar_actas(con, actas, limite=args.limite)
    finally:
        con.close()

    print("\n--- Resumen ---")
    print(f"Ya existían (no se descargaron): {resumen['existente']}")
    print(f"Nuevas descargadas:              {resumen['nuevo']}")
    print(f"Recuperadas (faltaba archivo):   {resumen['recuperado']}")
    print(f"Con error:                       {resumen['error']}")


if __name__ == "__main__":
    main()