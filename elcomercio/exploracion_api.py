"""
exploracion_api.py

Script exploratorio inicial: primeras pruebas contra el endpoint interno de
El Comercio (Arc Publishing / Fusion CMS) para entender la ESTRUCTURA del JSON
antes de construir el pipeline completo, que vive en `pipeline_listado.ipynb`.

Se pide una muestra pequeña (5 noticias) y se imprime la respuesta nivel por
nivel, para descubrir qué campos existen y cómo están anidados. El resultado
de esa inspección está resumido en el bloque de texto al final del archivo.

Este script es solo de aprendizaje/documentación: no guarda datos ni pagina.
"""

import requests
import json

HEADERS_ROBUSTOS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
}

def obtener_noticias_el_comercio(fecha: str, tamano: int = 20, desde: int = 0) -> dict:
    """Hace UNA petición al endpoint para un día (`fecha`, "YYYY-MM-DD") y devuelve el JSON."""
    # Los criterios no van como parámetros sueltos: el endpoint espera un único
    # parámetro `query` con un objeto JSON serializado (ver `json.dumps` abajo).
    query = {
        "section": "/",
        "date": fecha,
        "size": tamano,
        "from": desde,
        # Pide solo los campos necesarios (notación de punto para campos anidados).
        "includedFields": "headlines.basic,websites.elcomercio.website_url,display_date,subheadlines.basic",
    }

    url = "https://elcomercio.pe/pf/api/v3/content/fetch/story-feed-by-section-and-date-v2"
    params = {
        # json.dumps: el endpoint espera `query` como texto JSON, no como dict.
        "query": json.dumps(query),
        "_website": "elcomercio",
    }

    respuesta = requests.get(url, params=params, headers=HEADERS_ROBUSTOS, timeout=10)
    # Convierte un error HTTP (400, 403, 500...) en excepción, para verlo de inmediato.
    respuesta.raise_for_status()
    return respuesta.json()


# Muestra pequeña de un día ya cerrado; se recorre la estructura nivel por nivel.
data = obtener_noticias_el_comercio("2026-09-30", tamano=5)
print("Claves de nivel 1: ", list(data.keys()))

primera_noticia = data["content_elements"][0]
print("=" * 50)
print("Claves de nivel 2: ", list(primera_noticia.keys()))
print("=" * 50)
print("Claves de nivel 3: headlines")
print(primera_noticia["headlines"])
print("=" * 50)
print("Claves de nivel 4: basic")
print(primera_noticia["headlines"]["basic"])
print("=" * 50)
print("Claves de nivel 3: websites")
print(primera_noticia["websites"])
print("=" * 50)
print("Claves de nivel 3: display_date")
print(primera_noticia["display_date"])

'''
Estructura anidada

data->                  ['type', 'version', 'content_elements', 'additional_properties', 'count', 'next']
    content_elements->  ['display_date', 'subheadlines', 'headlines', 'websites', '_id']
        headlines->     {'basic': 'Cómo pedir comida a domicilio por DoorDash con SNAP y tarjeta EBT: quiénes pueden usar el servicio'}
            basic->     Cómo pedir comida a domicilio por DoorDash con SNAP y tarjeta EBT: quiénes pueden usar el servicio
        websites->      {'elcomercio': {'website_url': '/mag/usa/local-us/como-pedir-comida-a-domicilio-en-doordash-usando-snap-y-tu-tarjeta-ebt-y-quienes-pueden-acceder-al-beneficio-nnda-nnlt-noticia/'}}
'''