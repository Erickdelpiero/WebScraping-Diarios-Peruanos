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
| Diario Correo | Incluido |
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
└── elcomercio/
    ├── exploracion_api.py   # primeras pruebas contra el endpoint
    └── pipeline_listado.ipynb
```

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

Para ejecutar el notebook se necesita Jupyter, que no está en `requirements.txt`
(se usa solo como entorno de ejecución): `pip install notebook`.

## Estado actual

- **El Comercio, listado de noticias: funcional.** El notebook
  `elcomercio/pipeline_listado.ipynb` extrae título, fecha, URL y resumen de
  cada noticia, día por día, y fue validado con una corrida completa:
  61,386 noticias únicas, 268 días consultados, 0 días fallidos.
- **El Comercio, contenido completo de cada noticia: en progreso.**
- **Diario Correo: en progreso.** Todavía no hay código en el repositorio.

## Sobre los datos

Los datasets extraídos (archivos `.csv`) **no se incluyen** en el repositorio
(están excluidos en `.gitignore`): contienen contenido periodístico de terceros.
Solo se publica el código para generarlos.

## Licencia

[MIT](LICENSE) © 2026 Erick Del Piero Gonzales Requejo
