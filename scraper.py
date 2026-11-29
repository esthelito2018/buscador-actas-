""" Funciones para hacer scraping de las páginas de actas """
import re
import time
from collections import deque
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

HEADERS = {"User-Agent": "Mozilla/5.0 (proyecto escolar buscador-actas)"}
PAUSA = 1            # segundos entre peticiones al sitio
PROFUNDIDAD_MAX = 2  # inicio (0) -> páginas de año (1) -> una página más (2)
MAX_PAGINAS = 60     # tope de páginas HTML visitadas por recorrido

URL_INICIAL = ("https://fi-ing.unison.mx/historial-de-acuerdos-de-sesiones-"
               "del-h-consejo-divisional-de-ingenieria-2018-2023/")

# "acta" o "actas" como palabra suelta: evita falsos positivos como "contactar"
PATRON_ACTA = re.compile(r"(?<![a-z])actas?(?![a-z])")


def get_page_content(url):
    """Descarga el HTML de una página. Regresa None si falla."""
    try:
        response = requests.get(url, headers=HEADERS, timeout=15)
        response.raise_for_status()
        return response.text
    except requests.RequestException as error:
        print(f"[ERROR] No se pudo abrir {url}: {error}")
        return None
    finally:
        time.sleep(PAUSA)


def get_links_from_page(html_content, base_url):
    """Regresa una lista de (url_absoluta, texto_del_enlace) sin repetidos."""
    soup = BeautifulSoup(html_content, "html.parser")
    links = []
    vistos = set()
    for a in soup.find_all("a", href=True):
        url = urljoin(base_url, a["href"]).split("#")[0]
        texto = " ".join(a.get_text(" ").split())
        if url not in vistos:
            vistos.add(url)
            links.append((url, texto))
    return links


def es_pdf(url):
    """True si la ruta de la URL termina en .pdf (ignora ?parametros)."""
    return urlparse(url).path.lower().endswith(".pdf")


def mismo_sitio(url, url_base):
    """True si la URL está en el mismo dominio que la página de inicio."""
    return urlparse(url).netloc == urlparse(url_base).netloc


def menciona_acta(url, texto):
    """True si el texto del enlace o la ruta de la URL hablan de actas."""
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


def main(url):
    actas = recorrer_sitio(url)
    print(f"\nSe encontraron {len(actas)} actas en total")
    for acta in actas:
        print(f"- {acta['texto'] or '(sin texto)'} -> {acta['url']}")


if __name__ == "__main__":
    main(URL_INICIAL)