# Buscador de actas — Facultad Interdisciplinaria de Ingeniería (Unison)

Sistema en Python que **recopila** las actas en PDF publicadas en el sitio de la Facultad Interdisciplinaria de Ingeniería de la Universidad de Sonora, **indexa** su texto y permite **consultarlas** desde un buscador web hecho con Flask. El buscador tolera pequeños errores de escritura gracias a la biblioteca Levenshtein.

```
URLs (urls.json) → descarga de PDFs → indexación → búsqueda web
   scraper.py        descargas.py      indexador.py   buscador.py + app.py
```

## Integrantes

- **Luis Francisco Quijada Morales** — GitHub: [iamlfco](https://github.com/iamlfco)
- **Jesús Esteban Uriarte Valenzuela** — GitHub: [esthelito2018](https://github.com/esthelito2018)

---

## Contenido del repositorio

| Archivo / carpeta | Función |
|---|---|
| `scraper.py` | Recorre las páginas de actas, junta los enlaces a PDFs y es el programa principal de la recopilación (comandos `--agregar`, `--estado`, etc.). |
| `descargas.py` | Descarga los PDFs, evita duplicados y sobrescrituras, y guarda el registro de cada documento. |
| `db.py` | Crea y abre la base de datos SQLite (`data/actas.db`) con la tabla `documentos`. |
| `config.py` | Rutas, URL inicial, pausa entre peticiones y tiempo de espera, en un solo lugar. |
| `urls.json` | Lista de URLs a escanear. Se edita sin tocar el código. |
| `indexador.py` | Extrae el texto de cada PDF por página y lo guarda en las tablas `fragmentos` e `indexacion`. |
| `buscador.py` | Búsqueda aproximada con Levenshtein sobre el índice. |
| `app.py` | Aplicación web Flask. |
| `templates/index.html` | Interfaz del buscador (Bootstrap). |
| `static/img/` | Imágenes de la interfaz. |
| `requirements.txt` | Dependencias. |

Las carpetas `pdfs/` y `data/` **no se suben al repositorio** (están en `.gitignore`): se generan al ejecutar el programa.

---

## Instalación

Requisitos: **Python 3.10 o superior** y conexión a internet para la recopilación.

```bash
git clone https://github.com/esthelito2018/buscador-actas-.git
cd buscador-actas-

# (opcional, recomendado) entorno virtual
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # Linux / macOS

pip install -r requirements.txt
```

---

## Uso rápido

```bash
python scraper.py      # 1. descarga las actas que falten
python indexador.py    # 2. indexa los PDFs nuevos
python app.py          # 3. abre el buscador en http://127.0.0.1:5000
```

---

## 1. Recopilación de documentos (scraping)

### Fuente inicial

La URL inicial es la página de actas de la facultad:

```
https://fi-ing.unison.mx/actas/
```

Desde ahí el programa llega a las dos secciones donde se publican las actas:

```
/actas/                                        nivel 0
 ├── Historial del H. Consejo Divisional        nivel 1
 │    └── ACTAS 2000 … ACTAS 2023               nivel 2  → PDFs
 └── Acuerdos de sesiones del H. Colegio        nivel 1
      └── 2023, 2024, 2025, 2026                nivel 2  → PDFs
```

### Comandos

| Comando | Qué hace |
|---|---|
| `python scraper.py` | Recorre todas las URLs de `urls.json` y descarga solo lo que falte. |
| `python scraper.py --limite 5` | Descarga como máximo 5 actas nuevas (útil para probar). |
| `python scraper.py --solo-listar` | Recorre y muestra las actas encontradas y cuántas hay por página, sin descargar. |
| `python scraper.py --estado` | Resumen del registro: descargados, archivos faltantes y errores. |
| `python scraper.py --agregar URL` | Agrega una URL a `urls.json`. |
| `python scraper.py --urls` | Muestra las URLs registradas. |

### Agregar nuevas URLs e incorporar nuevas actas

Sin modificar el código:

```bash
python scraper.py --agregar https://fi-ing.unison.mx/otra-pagina-de-actas/
python scraper.py        # descarga las actas nuevas de esa página
python indexador.py      # las agrega al índice
```

La URL queda guardada en `urls.json` para ejecuciones posteriores. También se puede editar ese archivo a mano:

```json
{
  "urls": [
    "https://fi-ing.unison.mx/actas/",
    "https://fi-ing.unison.mx/otra-pagina-de-actas/"
  ]
}
```

### Recorrido y límites

- **Búsqueda por niveles** a partir de cada URL inicial, con profundidad máxima de **2** (los PDFs no cuentan como nivel).
- **Máximo 100 páginas** visitadas por URL inicial.
- Se guarda un conjunto de **páginas ya visitadas** para no repetirlas ni caer en ciclos.
- Solo se siguen enlaces **del mismo dominio** cuyo texto o dirección contienen las palabras *acta(s)*, *acuerdo(s)* o *sesión(es)*. Así se evitan secciones ajenas (calendario, oferta educativa, convocatorias, etc.).
- Un PDF se considera acta si es del mismo sitio y su enlace o nombre de archivo contiene esas mismas palabras.
- Las palabras se buscan **completas** (por ejemplo, "contactar" no cuenta como "acta").
- Si una URL aparece en varios enlaces de la misma página (por ejemplo, un icono y un texto), se juntan sus textos para no perder el nombre.
- **Pausa de 1 segundo** entre peticiones y **tiempo máximo de espera de 30 segundos** por petición.

### Manejo de errores

Una página que no responde, un enlace roto (404) o un archivo que no es un PDF **no detienen el proceso**. El error se muestra en pantalla, se guarda en la base de datos y el programa sigue con el siguiente documento. Se pueden consultar con `python scraper.py --estado`.

---

## 2. Almacenamiento y control de archivos descargados

### Dónde se guarda cada cosa

| Qué | Dónde |
|---|---|
| PDFs | `pdfs/` |
| Registro de documentos e índice | `data/actas.db` (SQLite) |
| URLs a escanear | `urls.json` |

### Tabla `documentos`

| Columna | Contenido |
|---|---|
| `url` | URL original del PDF (**única**: no puede haber dos registros con la misma URL). |
| `nombre` | Texto del enlace con el que aparece publicado, por ejemplo `ACTA 446`. |
| `pagina_origen` | Página donde se encontró el enlace. |
| `ruta_local` | Ubicación del archivo, relativa al proyecto (por ejemplo `pdfs/ACTA_446.pdf`). |
| `sha256` | Huella del contenido del PDF. |
| `estado` | `descargado` o `error`. |
| `error` | Mensaje del error, si lo hubo. |
| `actualizado` | Fecha y hora del último intento. |

### Cómo se evitan duplicados y sobrescrituras

1. **No se descarga lo que ya existe.** Antes de descargar, se busca la URL en el registro. Si está como `descargado` **y** el archivo sigue en `pdfs/`, se omite.
2. **Se verifica que el archivo exista.** Si el registro dice que se descargó pero el archivo fue borrado, se vuelve a descargar (aparece como *recuperado*).
3. **No se sobrescriben archivos con el mismo nombre.** Si otro documento con contenido distinto ya usa ese nombre, el nuevo se guarda como `ACTA_1_2.pdf`, `ACTA_1_3.pdf`, etc.
4. **Mismo contenido, una sola copia.** Si dos URLs distintas entregan exactamente el mismo PDF (mismo `sha256`), se reutiliza el archivo existente.
5. **Descarga segura.** Cada PDF se descarga primero a un archivo temporal, se comprueba que realmente sea un PDF y luego se mueve a su lugar. Si la descarga se interrumpe, no queda un archivo incompleto con nombre de acta.
6. **El avance se guarda documento por documento.** Si el proceso se detiene (Ctrl+C, falla de internet), la siguiente ejecución continúa donde se quedó.

Al terminar, `scraper.py` muestra un resumen:

```
--- Resumen ---
Ya existían (no se descargaron): 398
Nuevas descargadas:              59
Recuperadas (faltaba archivo):   0
Con error:                       0
```

---

## 3. Extracción e indexación

```bash
python indexador.py
```

- Lee los documentos con estado `descargado` que todavía no están en el índice y extrae el texto de **cada página** con `pypdf`.
- Cada página se guarda como un **fragmento** en la tabla `fragmentos`, con:
  - `texto_original`: el texto tal cual (sin saltos de línea de más), que es el que se muestra en los resultados.
  - `texto_normalizado`: en minúsculas y sin acentos, preparado para comparar.
- La tabla `indexacion` guarda el resultado de cada documento: `ok`, `sin_texto` o `error`, con su número de páginas.
- **No duplica registros:** un documento ya indexado no se vuelve a procesar, y cada combinación documento + página es única.
- **Persistente:** el índice vive en `data/actas.db`. Al reiniciar el programa se puede buscar de inmediato, sin descargar ni indexar otra vez.
- **PDFs sin texto:** si de un PDF no se puede extraer texto (documentos escaneados), se marca como `sin_texto` y se reporta en el resumen final.

---

## 4. Búsqueda (Flask + Levenshtein)

```bash
python app.py
```

Abrir **http://127.0.0.1:5000**. El índice se carga una vez al iniciar la aplicación. Las búsquedas se hacen sobre el índice guardado y **nunca** vuelven a hacer scraping.

### Criterio de comparación

1. **Normalización.** La consulta y el texto se comparan en minúsculas, sin acentos y sin signos de puntuación. Así `Titulación,` y `titulacion` son iguales.
2. **Ventanas de palabras.** Cada página se divide en palabras, y la consulta se compara contra grupos de palabras seguidas del **mismo tamaño que la consulta**. Para una consulta de 2 palabras, se compara contra cada par de palabras consecutivas de la página. No se compara contra la página completa porque la diferencia de longitud haría que cualquier página obtuviera una similitud baja.
3. **Similitud.** Para cada ventana se calcula `Levenshtein.ratio(consulta, ventana)`, un valor entre 0 y 1 (1 = idéntico). La puntuación de la página es la de su **mejor ventana**.
4. **Filtro rápido.** Antes de llamar a Levenshtein se descartan las ventanas cuya longitud es tan distinta de la consulta que no podrían alcanzar el umbral (`ratio ≤ 2·min(a,b)/(a+b)`).

### Criterio de descarte

- Se descartan las coincidencias con similitud **menor a 0.85 (85%)**. Con ese valor se toleran 1 o 2 errores de escritura en palabras de longitud normal. Con 0.80 aparecían coincidencias sin sentido (por ejemplo, "presupuesto" contra "respuesta").
- Las consultas vacías muestran un aviso, y las de **menos de 3 letras** se rechazan porque generan demasiado ruido.

### Ordenamiento

1. Mayor similitud primero.
2. En caso de empate, la página donde la consulta aparece **más veces**.
3. Después, por nombre del acta.

Se muestran los **50** mejores resultados.

### Qué muestra cada resultado

- Nombre original del acta (texto del enlace de origen) y número de página.
- Fragmento con **30 palabras de contexto** antes y después, y la coincidencia resaltada.
- Porcentaje de similitud ("Coincidencia exacta" cuando es 100%).
- Botón **Ver PDF original**, que abre la URL original del PDF en la página donde está la coincidencia.

Cuando no hay coincidencias, el buscador lo indica claramente.

### Ejemplo

| Consulta | Resultado |
|---|---|
| `presupuesto` | ACTA 343, página 7 — 100% (coincidencia exacta) |
| `presupusto` (con error) | ACTA 343, página 7 — 95% |

---

## Actualizar el sistema

Para incorporar actas publicadas después de la última ejecución:

```bash
python scraper.py      # descarga solo las nuevas
python indexador.py    # indexa solo las nuevas
python app.py          # reiniciar el buscador para cargar el índice actualizado
```

---

## Validación de la recopilación

Para comprobar que no faltaran actas, revisamos la **secuencia de números** de las actas encontradas y el **conteo por página** (`python scraper.py --solo-listar`). Así detectamos y corregimos dos problemas:

- **2018 no aparecía:** su página usa una dirección sin la palabra "acta" (`?page_id=3083`) y el primer enlace hacia ella era un icono sin texto. Se corrigió juntando los textos de todos los enlaces a la misma URL.
- **Las actas de 2023 en adelante no aparecían:** están en otra sección ("Acuerdos de sesiones del H. Colegio"). Se corrigió usando `/actas/` como URL inicial y reconociendo también las palabras *acuerdo* y *sesión*.

Resultado final: **457 documentos** descargados (de 2000 a 2026), sin errores.

| Fuente | Documentos |
|---|---|
| Historial del H. Consejo Divisional 2000–2023 (incluye 25 de 2018) | 395 |
| Acuerdos de sesiones del H. Colegio 2023–2026 | 58 |
| Comisión Electoral y consulta (2023) | 4 |
| **Total** | **457** |

Indexación: **398** documentos con texto (**3,049** páginas) y **59** sin texto extraíble.

---

## Limitaciones conocidas

- **PDFs escaneados.** 59 documentos son imágenes escaneadas, sin texto, y no aparecen en las búsquedas. La mayoría son de 2024–2026. No se implementó OCR.
- **Actas no publicadas.** Algunos números de acta no aparecen en el sitio (por ejemplo, 70, 86–88, 159, 173, 189 y 233). El sistema solo puede recopilar lo que está publicado.
- **Dependencia de la estructura del sitio.** El recorrido identifica las actas por las palabras *acta*, *acuerdo* y *sesión* en los enlaces. Si la facultad publica actas con otros nombres o cambia la estructura del sitio, puede ser necesario ajustar el filtro.
- **Palabras muy cortas.** Con el umbral de 85%, un error en palabras de 3 o 4 letras ya no alcanza la similitud mínima.
- **Recarga del índice.** El buscador carga el índice al iniciar. Después de indexar actas nuevas hay que reiniciar `app.py`.
- **Tiempo de búsqueda.** Cada consulta recorre todas las páginas indexadas, así que tarda alrededor de un segundo. Con muchos más documentos convendría un índice invertido.
- **Tiempo de descarga.** Por la pausa entre peticiones, la descarga completa tarda entre 15 y 20 minutos la primera vez.

---

## Extras implementados

- **Interfaz con Bootstrap 5**, adaptable a celular, con estilo institucional de la Universidad de Sonora (azul y dorado), coincidencias resaltadas y mensajes claros.
- **Enlace directo a la página** del PDF donde está la coincidencia (`#page=N`).
- **Detección de PDFs repetidos por contenido** (`sha256`).
- **Comandos de apoyo:** `--estado`, `--solo-listar` (con conteo por página) y `--limite`.
- **Validación de la recopilación** revisando la secuencia de números de las actas.