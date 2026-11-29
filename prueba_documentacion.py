import os

from db import conectar
from indexador import documentos_pendientes

con = conectar()
docs = documentos_pendientes(con)
print("Pendientes:", len(docs))

for d in docs[:3]:
    print(d["id"], d["nombre"], d["ruta_local"], os.path.exists(d["ruta_local"]))