""" Conexión y tablas de la base de datos SQLite """
import os
import sqlite3

from config import CARPETA_DATOS, RUTA_DB


def conectar():
    """Abre (o crea) la base de datos y se asegura de que existan las tablas."""
    os.makedirs(CARPETA_DATOS, exist_ok=True)
    con = sqlite3.connect(RUTA_DB)
    con.row_factory = sqlite3.Row  # permite usar fila["columna"]
    crear_tablas(con)
    return con


def crear_tablas(con):
    # Un registro por cada PDF encontrado. La URL es única: así no hay duplicados.
    # ruta_local se guarda relativa a la carpeta del proyecto (ej. pdfs/ACTA_446.pdf)
    con.execute("""
        CREATE TABLE IF NOT EXISTS documentos (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            url            TEXT NOT NULL UNIQUE,
            nombre         TEXT,          -- texto del enlace, ej. "ACTA 446"
            pagina_origen  TEXT,          -- página donde apareció el enlace
            ruta_local     TEXT,          -- dónde quedó el archivo
            sha256         TEXT,          -- huella del contenido del PDF
            estado         TEXT NOT NULL DEFAULT 'pendiente',  -- descargado / error
            error          TEXT,          -- mensaje si la descarga falló
            actualizado    TEXT           -- fecha y hora del último intento
        )
    """)
    con.commit()