"""
pruebas_contenido.py

Script de DIAGNÓSTICO (no es el pipeline final) para validar una hipótesis
antes de automatizar la extracción de contenido a escala.

Hipótesis a validar
-------------------
El Comercio usa un paywall "medido" (Piano/Tinypass). En el navegador, cuando
hay suficiente historial de lectura guardado en cookies/localStorage, aparece
un popup de login que tapa el artículo. La hipótesis es que ese paywall es una
capa del LADO DEL CLIENTE (JavaScript que oculta contenido que YA viene en el
HTML) y no un bloqueo del lado del servidor.

Evidencia previa que la respalda: el diagnóstico estático/dinámico encontró el
100% del contenido en el HTML crudo (sin ejecutar JS), y en el popup se ve el
artículo "detrás" sin poder hacer scroll.

Qué comprueba este script
-------------------------
Un `requests` puro, sin cookies de navegador ni JavaScript, es un lector "sin
historial". Si la hipótesis es cierta, debería recibir el artículo completo.
Para cada URL de prueba se reporta cuántos caracteres de texto llegaron, si
aparece algún mensaje de suscripción y las primeras 100 palabras, para que la
decisión de si el contenido llegó completo o cortado la tome una persona leyendo
el resultado, artículo por artículo.

Este script NO guarda datos, NO pagina y NO está pensado para recorrer miles de
URLs: solo hace unas pocas peticiones de muestra.

Uso:
    python pruebas_contenido.py
"""

import json
import time
import random

import requests
from bs4 import BeautifulSoup


# --- Headers copiados de exploracion_api.py (no se reinventan) ---
# Se mantiene el mismo User-Agent de Chrome en Windows usado en el resto del
# proyecto para que los resultados sean comparables con los de las otras pruebas.
HEADERS_ROBUSTOS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
}

# Una Session reutiliza la conexión entre peticiones y conserva los headers.
# OJO: la Session guarda cookies que el servidor envíe durante la corrida. Eso
# es lo normal en `requests` y no equivale al historial de lectura de un
# navegador, pero hay que tenerlo presente al interpretar los resultados.
sesion = requests.Session()
sesion.headers.update(HEADERS_ROBUSTOS)


# --- Dónde vive el cuerpo del artículo en el HTML CRUDO (verificado con requests) ---
# Investigado sobre 5 URLs de secciones distintas (opinión, mundo, respuestas,
# lima, economía): TODAS tienen la misma estructura, y el texto completo viene en
# el HTML del servidor, sin necesidad de ejecutar JavaScript. Hay dos fuentes:
#
#   Método A (principal): <div id="contenedor" class="sc__content sc__nota-premium
#       paywall no_copy ..."> con los párrafos reales en <p class="sc__font-paragraph">.
#       OJO: la clase lleva DOBLE guion bajo ("sc__font-paragraph"). Con un solo
#       guion bajo ("sc_font-paragraph", como se leyó a ojo en DevTools) el selector
#       devuelve 0 resultados aunque el contenido exista. El problema no era
#       "HTML crudo vs. DOM renderizado": era un error de tipeo en la clase.
#
#   Método B (respaldo): bloque <script type="application/ld+json"> con un objeto
#       schema.org de artículo (ReportageNewsArticle, BackgroundNewsArticle...) que
#       trae el campo "articleBody" con el texto completo en una sola cadena (sin
#       saltos de párrafo). Se usa si el Método A no encuentra párrafos, por ejemplo
#       si el sitio cambia el nombre de las clases CSS. El JSON-LD es un formato
#       pensado para buscadores, por lo que suele ser más estable que las clases.
SELECTOR_CUERPO = "#contenedor"
SELECTOR_PARRAFOS = "p.sc__font-paragraph"

# Frases que indicarían un mensaje de suscripción/paywall en el texto extraído.
# Lista inicial tomada de lo observado en el popup; ampliar si aparecen otras.
# Se compara en minúsculas para no depender de mayúsculas/tildes exactas del
# sitio (se incluyen variantes con y sin tilde).
FRASES_SUSCRIPCION = [
    "suscríbete",
    "suscribete",
    "inicia sesión",
    "inicia sesion",
    "club el comercio",
]

TIMEOUT_SEGUNDOS = 15


# TODO (completar a mano): pegar aquí 5-6 URLs tomadas de
# elcomercio_noticias_2026.csv. Deben ser VARIADAS: distintas secciones y
# distintas fechas, e incluir DELIBERADAMENTE la URL que generó el popup de
# login en el navegador (es el caso clave para validar la hipótesis).
# Formato: URLs absolutas, como están en la columna `url` del CSV.
URLS_DE_PRUEBA = [
    "https://elcomercio.pe/opinion/efemerides/1926-centenario-del-colegio-san-luis-gonzaga-noticia/",
    "https://elcomercio.pe/mundo/eeuu/miguel-diaz-canel-estados-unidos-sanciona-al-presidente-de-cuba-y-a-miembros-de-la-familia-castro-noticia/",
    "https://elcomercio.pe/respuestas/cuando/junio-trae-una-buena-noticia-descubre-aqui-si-habra-fines-de-semana-largos-este-mes-tdpe-noticia/",
    "https://elcomercio.pe/lima/ositran-verifica-culminacion-de-obras-de-la-fase-1b-del-nuevo-terminal-del-jorge-chavez-ultimas-noticia/",
    "https://elcomercio.pe/economia/negocios/sbs-autoriza-la-organizacion-de-lima-del-sol-del-grupo-lemon-como-empresa-emisora-de-dinero-electronico-noticia/"
]


def _texto_de_parrafo(parrafo) -> str:
    """
    Texto de un <p> con los espacios normalizados.

    Se usa get_text() SIN strip=True a propósito: con strip=True BeautifulSoup
    recorta cada fragmento interno y pega palabras cuando hay etiquetas en línea
    como "<b> Ositrán</b>" (resultaría "...acciones,Ositrán..."). Primero se
    extrae el texto tal cual y luego se colapsan los espacios sobrantes.
    """
    return " ".join(parrafo.get_text().split())


def _cuerpo_desde_json_ld(soup: BeautifulSoup) -> str:
    """
    Método B: busca en los bloques JSON-LD el campo "articleBody".

    Devuelve "" si no hay ninguno o si el JSON no se puede leer. Se tolera
    cualquier bloque inválido (strict=False admite saltos de línea dentro de
    cadenas) porque la página tiene varios bloques JSON-LD (organización,
    migas de pan, lista de notas) y solo uno corresponde al artículo.
    """
    for etiqueta in soup.find_all("script", type="application/ld+json"):
        try:
            datos = json.loads(etiqueta.string or "", strict=False)
        except json.JSONDecodeError:
            continue
        for objeto in (datos if isinstance(datos, list) else [datos]):
            if isinstance(objeto, dict) and objeto.get("articleBody"):
                return " ".join(objeto["articleBody"].split())
    return ""


def extraer_contenido(url: str) -> dict:
    """
    Descarga UNA URL con un GET simple (sin JS ni cookies de navegador) y
    extrae el cuerpo del artículo desde el HTML crudo.

    Devuelve un dict con:
        url                            : la URL consultada.
        metodo                         : cómo se obtuvo el texto (ver abajo).
        longitud_texto_caracteres      : largo del texto extraído.
        contiene_mensaje_suscripcion   : True si aparece alguna frase de
                                         FRASES_SUSCRIPCION en el texto DEL CUERPO
                                         (no en toda la página, para no dar falsos
                                         positivos por menús o botones).
        primeras_100_palabras          : vista previa del inicio.
        ultimas_50_palabras            : vista previa del final (para comprobar
                                         que el artículo no se corta a mitad).
        texto_completo                 : todo el texto extraído.

    Valores de `metodo`:
        "CSS: <selector>"   Método A (principal).
        "JSON embebido"     Método B (respaldo): JSON-LD con "articleBody".
        "SIN EXTRACCION"    ningún método funcionó: revisar esta URL a mano. No se
                            devuelve texto de toda la página como último recurso
                            porque mezclaría menús y anuncios con el artículo.

    Los errores de red/HTTP se propagan como excepción a propósito: en una
    prueba puntual queremos verlos tal cual (ver el bloque principal).
    """
    respuesta = sesion.get(url, timeout=TIMEOUT_SEGUNDOS)
    respuesta.raise_for_status()

    # Se parsea el HTML crudo tal como lo entrega el servidor: justamente lo que
    # se quiere comprobar es si el contenido ya viene ahí sin ejecutar JS.
    soup = BeautifulSoup(respuesta.text, "html.parser")

    texto = ""
    metodo = "SIN EXTRACCION"

    # Método A: párrafos reales dentro del contenedor del cuerpo. Se seleccionan
    # solo los <p class="sc__font-paragraph"> y se descartan los vacíos, porque
    # el contenedor también puede incluir <div>/<p> reservados para anuncios.
    contenedor = soup.select_one(SELECTOR_CUERPO)
    if contenedor is not None:
        parrafos = [_texto_de_parrafo(p) for p in contenedor.select(SELECTOR_PARRAFOS)]
        texto = "\n".join(p for p in parrafos if p)
        if texto:
            metodo = f"CSS: {SELECTOR_CUERPO} {SELECTOR_PARRAFOS}"

    # Método B: si el A no produjo texto (contenedor ausente o clases cambiadas),
    # se intenta el JSON-LD embebido.
    if not texto:
        texto = _cuerpo_desde_json_ld(soup)
        if texto:
            metodo = "JSON embebido"

    # La detección se hace sobre el texto YA extraído del cuerpo, no sobre toda la
    # página: el menú y el pie de página contienen "Suscríbete" en cualquier nota.
    texto_minusculas = texto.lower()
    contiene_mensaje = any(frase in texto_minusculas for frase in FRASES_SUSCRIPCION)

    palabras = texto.split()
    return {
        "url": url,
        "metodo": metodo,
        "longitud_texto_caracteres": len(texto),
        "contiene_mensaje_suscripcion": contiene_mensaje,
        "primeras_100_palabras": " ".join(palabras[:100]),
        "ultimas_50_palabras": " ".join(palabras[-50:]),
        "texto_completo": texto,
    }


if __name__ == "__main__":
    # Bloque principal: recorre las URLs de muestra y muestra un resumen
    # comparativo por consola para revisarlas una por una.
    if not URLS_DE_PRUEBA:
        raise SystemExit(
            "URLS_DE_PRUEBA está vacía: completa la lista con URLs del CSV "
            "(ver el comentario sobre la lista) y vuelve a ejecutar."
        )

    print("=" * 70)
    for i, url in enumerate(URLS_DE_PRUEBA, start=1):
        print(f"\n### Prueba {i}/{len(URLS_DE_PRUEBA)} ###")
        try:
            resultado = extraer_contenido(url)
        except requests.RequestException as error:
            # Una URL que falla no impide revisar las demás.
            print(f"URL: {url}")
            print(f"ERROR de red/HTTP: {error}")
            print("-" * 70)
            continue

        print(f"URL: {resultado['url']}")
        print(f"Método de extracción: {resultado['metodo']}")
        print(f"Longitud de texto: {resultado['longitud_texto_caracteres']:,} caracteres")
        print(f"Mensaje de suscripción detectado: {resultado['contiene_mensaje_suscripcion']}")
        print("Primeras 100 palabras:")
        print(f"  {resultado['primeras_100_palabras']}")
        print("Últimas 50 palabras:")
        print(f"  {resultado['ultimas_50_palabras']}")
        print("-" * 70)

        # Pausa corta entre URLs: son pocas peticiones, pero se mantiene la
        # misma cortesía con el servidor que en el pipeline de listado.
        time.sleep(random.uniform(0.5, 1.0))
