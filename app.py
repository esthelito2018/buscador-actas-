""" Buscador web de actas (Flask)

Ejecutar:  python app.py   y abrir http://127.0.0.1:5000
Busca sobre el índice guardado en data/actas.db; no hace scraping ni indexa.
"""
import time

from flask import Flask, render_template, request

from buscador import MAX_RESULTADOS, MIN_CARACTERES, UMBRAL, Indice

app = Flask(__name__)

# El índice se carga UNA vez al iniciar la aplicación
print("Cargando índice...")
indice = Indice()
print(f"Índice listo: {len(indice.fragmentos)} fragmentos de "
      f"{indice.total_documentos} actas")


@app.route("/")
def inicio():
    consulta = request.args.get("q")      # None si se abrió la página sin buscar
    contexto = {
        "consulta": consulta or "",
        "resultados": [],
        "total": 0,
        "mensaje": None,
        "tipo_mensaje": "info",
        "segundos": None,
        "umbral": int(UMBRAL * 100),
        "max_resultados": MAX_RESULTADOS,
        "total_fragmentos": len(indice.fragmentos),
        "total_documentos": indice.total_documentos,
    }

    if consulta is None:
        return render_template("index.html", **contexto)

    consulta = consulta.strip()
    if not consulta:
        contexto["mensaje"] = "Escribe una palabra o frase para buscar."
        contexto["tipo_mensaje"] = "warning"
    elif len(consulta.replace(" ", "")) < MIN_CARACTERES:
        contexto["mensaje"] = (f"La búsqueda es muy corta. Escribe al menos "
                               f"{MIN_CARACTERES} letras.")
        contexto["tipo_mensaje"] = "warning"
    else:
        inicio_t = time.perf_counter()
        resultados, total = indice.buscar(consulta)
        contexto["segundos"] = round(time.perf_counter() - inicio_t, 2)
        contexto["resultados"] = resultados
        contexto["total"] = total
        if total == 0:
            contexto["mensaje"] = (f"No se encontraron coincidencias para "
                                   f"“{consulta}”. Revisa la escritura o prueba "
                                   f"con otras palabras.")
            contexto["tipo_mensaje"] = "secondary"

    return render_template("index.html", **contexto)


if __name__ == "__main__":
    app.run(debug=False)