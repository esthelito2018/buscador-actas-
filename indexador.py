import os
import re
import unicodedata
from datetime import datetime

from pypdf import PdfReader

from db import conectar


def limpiar(texto):
    """Une los saltos de línea y espacios sobrantes. Es el texto que se muestra."""
    return " ".join(texto.split())


def normalizar(texto):
    """Minúsculas, sin acentos y sin espacios de más. Es el texto que se compara."""
    texto = texto.lower()
    texto = unicodedata.normalize("NFD", texto)
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    texto = re.sub(r"\s+", " ", texto)
    return texto.strip()


def crear_tablas_indice(con):
    """Crea las tablas del índice (si no existen)."""
    con.execute("""
        CREATE TABLE IF NOT EXISTS fragmentos (
            id                 INTEGER PRIMARY KEY AUTOINCREMENT,
            documento_id       INTEGER NOT NULL REFERENCES documentos(id),
            pagina             INTEGER NOT NULL,
            texto_original     TEXT NOT NULL,
            texto_normalizado  TEXT NOT NULL,
            UNIQUE (documento_id, pagina)
        )
    """)
    con.execute("""
        CREATE TABLE IF NOT EXISTS indexacion (
            documento_id  INTEGER PRIMARY KEY REFERENCES documentos(id),
            estado        TEXT NOT NULL,   -- ok / sin_texto / error
            paginas       INTEGER,
            mensaje       TEXT,
            fecha         TEXT
        )
    """)
    con.commit()


def documentos_pendientes(con):
    """Documentos ya descargados que todavía no se han indexado."""
    return con.execute("""
        SELECT d.*
        FROM documentos d
        LEFT JOIN indexacion i ON i.documento_id = d.id
        WHERE d.estado = 'descargado' AND i.documento_id IS NULL
    """).fetchall()


def indexar_documento(con, doc):
    """Extrae el texto de un PDF y guarda un fragmento por página.
    Regresa el estado: ok, sin_texto o error."""
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    paginas = None
    try:
        lector = PdfReader(doc["ruta_local"])
        paginas = len(lector.pages)
        guardados = 0
        for numero, pagina in enumerate(lector.pages, start=1):
            texto = limpiar(pagina.extract_text() or "")
            if not texto:
                continue
            con.execute(
                "INSERT OR IGNORE INTO fragmentos "
                "(documento_id, pagina, texto_original, texto_normalizado) "
                "VALUES (?, ?, ?, ?)",
                (doc["id"], numero, texto, normalizar(texto)),
            )
            guardados += 1
        if guardados == 0:
            estado, mensaje = "sin_texto", "No se pudo extraer texto (posible escaneo)"
        else:
            estado, mensaje = "ok", None
    except Exception as error:
        estado, mensaje = "error", str(error)

    con.execute(
        "INSERT OR REPLACE INTO indexacion "
        "(documento_id, estado, paginas, mensaje, fecha) VALUES (?, ?, ?, ?, ?)",
        (doc["id"], estado, paginas, mensaje, ahora),
    )
    con.commit()
    return estado


def indexar_pendientes(con, limite=None):
    """Indexa los documentos pendientes. 'limite' sirve para probar con pocos."""
    pendientes = documentos_pendientes(con)
    if limite:
        pendientes = pendientes[:limite]
    resumen = {"ok": 0, "sin_texto": 0, "error": 0}
    for i, doc in enumerate(pendientes, start=1):
        estado = indexar_documento(con, doc)
        resumen[estado] += 1
        print(f"[{i}/{len(pendientes)}] {doc['nombre']}: {estado}")
    return resumen


if __name__ == "__main__":
    con = conectar()
    crear_tablas_indice(con)
    print("Documentos pendientes de indexar:", len(documentos_pendientes(con)))
    resumen = indexar_pendientes(con)
    print("Resumen:", resumen)