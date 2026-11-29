""" Búsqueda aproximada sobre el índice de actas usando Levenshtein

Criterio (resumen para el README):
- La consulta y el texto se comparan ya normalizados: minúsculas, sin acentos
  y sin signos de puntuación.
- Cada página indexada se parte en palabras. Se compara la consulta contra
  "ventanas" con el mismo número de palabras que la consulta
  (ej. consulta de 2 palabras -> se compara contra cada par de palabras seguidas).
- La similitud de cada ventana es Levenshtein.ratio(consulta, ventana), un valor
  de 0 a 1 (1 = idéntico). La puntuación de la página es la de su MEJOR ventana.
- Se descartan las coincidencias con similitud menor a UMBRAL.
- Orden: mayor similitud primero; en empate, la página donde la consulta aparece
  más veces; después, por nombre del acta.
"""
import re
import unicodedata

import Levenshtein

from db import conectar

UMBRAL = 0.85            # similitud mínima para considerar útil una coincidencia
MIN_CARACTERES = 3       # consultas más cortas generan demasiado ruido
MAX_RESULTADOS = 50      # resultados que se muestran como máximo
PALABRAS_CONTEXTO = 30   # palabras que se muestran antes y después de la coincidencia

_NO_ALFANUMERICO = re.compile(r"[^0-9a-z]+")


def normalizar_palabra(palabra):
    """Minúsculas, sin acentos y sin signos: 'Acuerdó,' -> 'acuerdo'."""
    palabra = unicodedata.normalize("NFD", palabra.lower())
    palabra = "".join(c for c in palabra if unicodedata.category(c) != "Mn")
    return _NO_ALFANUMERICO.sub("", palabra)


def normalizar_consulta(texto):
    palabras = [normalizar_palabra(p) for p in texto.split()]
    return " ".join(p for p in palabras if p)


class Indice:
    """
    Carga una sola vez los fragmentos de la base de datos y los deja en memoria,
    ya partidos en palabras. Así cada búsqueda no vuelve a leer ni a procesar
    los PDFs (ni a hacer scraping).
    """

    def __init__(self):
        self.fragmentos = []
        self.total_documentos = 0
        self.cargar()

    def cargar(self):
        con = conectar()
        try:
            filas = con.execute("""
                SELECT f.id, f.pagina, f.texto_original,
                       d.nombre, d.url
                FROM fragmentos f
                JOIN documentos d ON d.id = f.documento_id
            """).fetchall()
        finally:
            con.close()

        self.fragmentos = []
        documentos = set()
        for fila in filas:
            originales = fila["texto_original"].split()
            # Lista de (palabra_normalizada, posición en el texto original)
            palabras = []
            for i, palabra in enumerate(originales):
                limpia = normalizar_palabra(palabra)
                if limpia:
                    palabras.append((limpia, i))
            self.fragmentos.append({
                "pagina": fila["pagina"],
                "nombre": fila["nombre"],
                "url": fila["url"],
                "originales": originales,
                "palabras": palabras,
            })
            documentos.add(fila["url"])
        self.total_documentos = len(documentos)

    # ------------------------------------------------------------ búsqueda

    @staticmethod
    def mejor_ventana(consulta, n_palabras, palabras):
        """
        Compara la consulta contra cada ventana de n_palabras seguidas.
        Regresa (mejor_puntuación, posición_inicio, veces_que_supera_el_umbral).
        """
        mejor, inicio, veces = 0.0, None, 0
        largo_consulta = len(consulta)
        textos = [p for p, _ in palabras]
        largos = [len(p) for p in textos]

        for i in range(len(textos) - n_palabras + 1):
            # Filtro rápido: si los largos son muy distintos, el ratio no
            # puede alcanzar el umbral (ratio <= 2*min(a,b)/(a+b)).
            a = largo_consulta
            b = sum(largos[i:i + n_palabras]) + n_palabras - 1
            if 2 * min(a, b) / (a + b) < UMBRAL:
                continue
            ventana = " ".join(textos[i:i + n_palabras])
            puntuacion = Levenshtein.ratio(consulta, ventana, score_cutoff=UMBRAL)
            if puntuacion >= UMBRAL:
                veces += 1
                if puntuacion > mejor:
                    mejor, inicio = puntuacion, i
        return mejor, inicio, veces

    def contexto(self, fragmento, inicio, n_palabras):
        """Texto original alrededor de la coincidencia: (antes, coincidencia, después)."""
        palabras = fragmento["palabras"]
        originales = fragmento["originales"]
        desde = palabras[inicio][1]
        hasta = palabras[inicio + n_palabras - 1][1] + 1
        ini = max(0, desde - PALABRAS_CONTEXTO)
        fin = min(len(originales), hasta + PALABRAS_CONTEXTO)
        antes = ("… " if ini > 0 else "") + " ".join(originales[ini:desde])
        despues = " ".join(originales[hasta:fin]) + (" …" if fin < len(originales) else "")
        return antes, " ".join(originales[desde:hasta]), despues

    def buscar(self, texto_consulta):
        """
        Regresa (resultados, total_encontrados).
        Cada resultado: nombre, url, pagina, puntuacion, veces, antes, coincidencia, despues.
        """
        consulta = normalizar_consulta(texto_consulta)
        n_palabras = len(consulta.split())
        if not consulta:
            return [], 0

        encontrados = []
        for fragmento in self.fragmentos:
            puntuacion, inicio, veces = self.mejor_ventana(
                consulta, n_palabras, fragmento["palabras"])
            if inicio is None:
                continue
            antes, coincidencia, despues = self.contexto(fragmento, inicio, n_palabras)
            encontrados.append({
                "nombre": fragmento["nombre"] or "(sin nombre)",
                "url": fragmento["url"],
                "pagina": fragmento["pagina"],
                "puntuacion": puntuacion,
                "veces": veces,
                "antes": antes,
                "coincidencia": coincidencia,
                "despues": despues,
            })

        encontrados.sort(key=lambda r: (-r["puntuacion"], -r["veces"], r["nombre"]))
        return encontrados[:MAX_RESULTADOS], len(encontrados)
