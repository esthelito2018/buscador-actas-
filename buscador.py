import Levenshtein

from db import conectar
from indexador import normalizar

UMBRAL = 0.75          # similitud mínima para aceptar una coincidencia
CONTEXTO = 15          # palabras de contexto a cada lado de la coincidencia
MAX_RESULTADOS = 20


def mejor_ventana(consulta_norm, palabras, n, umbral):
    """Desliza una ventana de n palabras sobre el texto y regresa
    (mejor_similitud, indice_de_la_palabra_donde_empieza)."""
    mejor, indice = 0.0, 0
    for i in range(max(1, len(palabras) - n + 1)):
        ventana = " ".join(palabras[i:i + n])
        puntos = Levenshtein.ratio(consulta_norm, ventana, score_cutoff=umbral)
        if puntos > mejor:
            mejor, indice = puntos, i
    return mejor, indice


def buscar(con, consulta, umbral=UMBRAL, limite=MAX_RESULTADOS):
    """Busca en el índice. Regresa una lista de resultados ordenada por similitud."""
    consulta_norm = normalizar(consulta)
    if not consulta_norm:
        return []
    n = len(consulta_norm.split())

    filas = con.execute("""
        SELECT f.pagina, f.texto_original, f.texto_normalizado, d.nombre, d.url
        FROM fragmentos f
        JOIN documentos d ON d.id = f.documento_id
    """).fetchall()

    resultados = []
    for fila in filas:
        norm = fila["texto_normalizado"]
        pos = norm.find(consulta_norm)
        if pos != -1:                      # coincidencia exacta
            puntos, inicio = 1.0, norm[:pos].count(" ")
        else:                              # coincidencia aproximada
            puntos, inicio = mejor_ventana(consulta_norm, norm.split(), n, umbral)
            if puntos < umbral:
                continue

        originales = fila["texto_original"].split()
        desde = max(0, inicio - CONTEXTO)
        fragmento = " ".join(originales[desde:inicio + n + CONTEXTO])
        resultados.append({
            "nombre": fila["nombre"],
            "pagina": fila["pagina"],
            "puntos": puntos,
            "fragmento": fragmento,
            "url": fila["url"],
        })

    resultados.sort(key=lambda r: r["puntos"], reverse=True)
    return resultados[:limite]


if __name__ == "__main__":
    con = conectar()
    while True:
        consulta = input("\nBuscar (Enter vacío para salir): ")
        if not consulta.strip():
            break
        encontrados = buscar(con, consulta)
        if not encontrados:
            print("Sin coincidencias.")
            continue
        for r in encontrados[:5]:
            print(f"{r['puntos']:.2f} | {r['nombre']} (pág. {r['pagina']})")
            print(f"   {r['fragmento']}")
            print(f"   {r['url']}")