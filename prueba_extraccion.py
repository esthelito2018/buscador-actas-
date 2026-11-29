from pypdf import PdfReader

ruta = "data/pdfs/prueba1.pdf"
lector = PdfReader(ruta)
print("Páginas:", len(lector.pages))

for i, pagina in enumerate(lector.pages, start=1):
    texto = pagina.extract_text() or ""
    print(f"--- Página {i} ({len(texto)} caracteres) ---")
    print(texto[:500])