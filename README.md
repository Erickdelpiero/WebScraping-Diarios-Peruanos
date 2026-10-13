# WebScraping-Diarios-Peruanos

Proyecto educativo del curso de **Procesamiento de Lenguaje Natural** de la
Maestría en Inteligencia Artificial. Documenta cómo extraer noticias de diarios
peruanos para construir un corpus de texto sobre el cual aplicar técnicas de NLP.

El enfoque es de **aprendizaje activo**: el repositorio recoge el proceso (qué se
probó, qué se descubrió y por qué se tomó cada decisión técnica), no solo el
resultado final.

## Diarios cubiertos

| Diario | Estado |
|---|---|
| El Comercio | Incluido |
| Diario Correo | No iniciado |
| La República | **Excluido deliberadamente** (ver abajo) |

### Por qué se excluyó La República

La República fue evaluada y descartada. Su `robots.txt` bloquea explícitamente
las rutas `/archivo/*` y `/pf/*` para todos los user-agents, incluidos
crawlers de IA nombrados explícitamente (ClaudeBot, GPTBot, Google-Extended,
entre otros). Esas rutas son justamente el archivo por fecha y el endpoint
interno de la plataforma, que son los mecanismos de extracción que usa este
proyecto. Se decidió respetar esa restricción.

La copia del `robots.txt` consultado (fecha de consulta: 2026-10-02) se conserva
como evidencia en [`evidencia_robots/`](evidencia_robots/), junto con las de los
otros dos diarios.

## Estrategia técnica

1. **Diagnosticar antes de scrapear.** [`diagnostico/diagnostico_scraping.py`](diagnostico/diagnostico_scraping.py)
   determina si un sitio es estático o dinámico comparando fragmentos de texto
   visibles en pantalla contra el HTML crudo que recibe `requests`.
2. **Preferir el endpoint interno de API cuando existe.** Muchos diarios cargan
   sus listados desde un endpoint JSON que se descubre en la pestaña *Network*
   de las DevTools del navegador. Consumirlo directamente es más eficiente
   (solo se descarga el JSON) y más estable (no depende de selectores CSS) que
   parsear HTML. El Comercio usa Arc Publishing / Fusion CMS y se trabaja por
   este camino.
3. **Fallback a HTML con BeautifulSoup** cuando un sitio no ofrezca un endpoint
   utilizable. Es parte de la estrategia, pero aún no hay código que lo use en
   este repositorio.

## Estructura del repositorio

```
├── README.md
├── LICENSE
├── requirements.txt
├── evidencia_robots/        # robots.txt consultados (2026-10-02), incluido el de La República
├── common/                  # reservada para utilidades compartidas entre diarios (vacía por ahora)
├── diagnostico/
│   └── diagnostico_scraping.py
├── scripts/
│   └── run_nb.py                 # ejecuta los notebooks sin Jupyter (p. ej. en segundo plano)
└── elcomercio/
    ├── exploracion_api.py        # primeras pruebas contra el endpoint
    ├── extraccion_contenido.py   # extracción validada del cuerpo completo de una noticia
    ├── pipeline_listado.ipynb    # paso 1: listado de noticias (título, fecha, URL, resumen)
    ├── pipeline_contenido.ipynb  # paso 2: contenido completo, reanudable
    └── unificar_anios.py         # paso 3: une los años consolidados en un solo corpus
```

## Ejecución por año

Los dos notebooks están parametrizados por año: `ELCOMERCIO_ANIO` y
`ELCOMERCIO_ETIQUETA` (sufijo de todos los archivos de salida; por defecto, el
año). Lo más simple es ejecutarlos con el runner, desde la raíz del repositorio:

```bash
python3 scripts/run_nb.py listado 2025     # paso 1 -> elcomercio_noticias_2025.csv
setsid nohup python3 scripts/run_nb.py completo 2025 > ejecucion_contenido_2025.log 2>&1 < /dev/null & disown
                                           # paso 2 -> elcomercio_contenido_2025.jsonl
python3 elcomercio/unificar_anios.py 2025 2026   # paso 3 (tras la Parte 4 de cada año)
```

El notebook de listado se niega a ejecutarse si el CSV final de esa etiqueta ya
existe, para no sobrescribir un listado terminado.

**Frontera entre años (UTC vs. Perú).** El parámetro `date` del endpoint filtra
por **día calendario de Perú** (UTC-5), mientras que `display_date` viene en UTC.
Un año A cubre por tanto, en UTC, `[A-01-01T05:00Z, (A+1)-01-01T05:00Z)`, y dos
años consecutivos quedan contiguos, sin hueco ni solapamiento. El corpus
unificado conserva `fecha` en UTC y agrega `fecha_peru`.

## Hallazgos: contenido completo de El Comercio

Hallazgos de la fase de pruebas de contenido (`elcomercio/extraccion_contenido.py`),
validados con `requests` sobre 5 artículos de secciones distintas (opinión,
mundo, respuestas, lima y economía):

- **El cuerpo del artículo se extrae con `#contenedor p.sc__font-paragraph`.**
  La clase lleva **doble guion bajo** (`sc__`, convención BEM). Escribirla con un
  solo guion bajo (`sc_font-paragraph`) es un error fácil de cometer y **falla en
  silencio**: no lanza error, solo devuelve una lista vacía.
- **El contenido llega completo en el HTML crudo** (`requests`, sin ejecutar
  JavaScript), incluso en artículos marcados internamente con las clases
  `sc__nota-premium paywall`. El paywall de El Comercio es una capa visual del
  lado del cliente, no un bloqueo del servidor; se confirmó empíricamente contra
  un artículo que en el navegador mostraba el bloqueo de login.
- **Método de respaldo: JSON-LD.** Cada artículo incluye un bloque
  `<script type="application/ld+json">` con el campo `articleBody` (texto
  completo en una sola cadena, sin saltos de párrafo). Sirve cuando el selector
  CSS principal no aplique, por ejemplo si el sitio cambia sus clases.

## Instalación

Requiere Python 3.10. Las dependencias están en
[`requirements.txt`](requirements.txt), que lista solo lo que usa este proyecto
(`requests`, `beautifulsoup4`, `pandas`, `tqdm`, `ipywidgets`) con su versión exacta.

Con pip, en un entorno virtual:

```bash
python -m venv .venv
source .venv/bin/activate        # en Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Para abrir los notebooks de forma interactiva se necesita Jupyter, que no está en
`requirements.txt` (se usa solo como entorno de ejecución): `pip install notebook`.
`scripts/run_nb.py` los ejecuta sin Jupyter con `nbclient`/`nbformat`, que sí están
incluidos.

## Estado actual

- **El Comercio, pipeline de listado: completo y validado.** El notebook
  `elcomercio/pipeline_listado.ipynb` extrae título, fecha, URL y resumen de
  cada noticia, día por día, y fue validado con una corrida completa:
  61,386 noticias únicas, 268 días consultados, 0 días fallidos.
- **El Comercio, pipeline de contenido: completo y validado.**
  `elcomercio/pipeline_contenido.ipynb` obtuvo el texto completo de cada
  noticia del listado, con avance guardado por artículo para poder detenerlo y
  reanudarlo. De las 61,386 noticias del listado, 58,992 quedaron con texto
  (96.1%) y 2,384 sin cuerpo de artículo (videos, blogs en vivo, páginas sin
  texto extraíble — ver la política de reintentos documentada en el propio
  notebook). El detalle por noticia vive en el JSONL de salida, que no se
  incluye en el repositorio por ser datos, no código.
- **El Comercio 2025: en curso.** Mismo pipeline, parametrizado por año
  (ver "Ejecución por año").
- **Diario Correo: no iniciado.** Todavía no hay código en el repositorio.

## Uso responsable

Antes de extraer datos de un diario se consultó y respetó su `robots.txt`
(ver [`evidencia_robots/`](evidencia_robots/)); es la razón por la que La
República fue excluida. Las peticiones al servidor se hacen con pausas
aleatorias entre ellas para no sobrecargarlo ni comportarse como un bot
agresivo. Los datasets extraídos (`.csv` y `.jsonl`) **no se incluyen** en el
repositorio (están excluidos en `.gitignore`): contienen contenido
periodístico de terceros. Solo se publica el código para generarlos.

## Licencia

[MIT](LICENSE) © 2026 Erick Del Piero Gonzales Requejo
