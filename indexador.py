import re
import unicodedata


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


if __name__ == "__main__":
    ejemplo = "Acuerdos de Acta de Sesión Ordinaria\nde\nH. Consejo Divisional"
    print(limpiar(ejemplo))
    print(normalizar(ejemplo))