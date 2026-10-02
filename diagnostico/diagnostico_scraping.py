"""
diagnostico_scraping.py

Herramienta reutilizable para determinar, ANTES de escribir cualquier scraper,
si un sitio es ESTÁTICO (requests + BeautifulSoup basta) o DINÁMICO
(el contenido lo genera JavaScript en el navegador, por lo que habría que usar
Selenium/Playwright o, mejor, buscar si existe una API interna).

Por qué importa: escribir un scraper de HTML para un sitio dinámico es trabajo
perdido, porque el HTML que devuelve `requests` ni siquiera contiene las
noticias. Este diagnóstico toma segundos y evita ese error.

Método: se descarga el HTML crudo (sin ejecutar JavaScript, que es exactamente
lo que vería BeautifulSoup) y se comprueba si ciertos textos que SÍ vemos en
pantalla aparecen en él. En vez de confiar en una sola frase (que podría ser
justo la parte dinámica), se comparan VARIOS fragmentos: si la mayoría aparece
en el HTML crudo, el sitio es estático; si ninguno aparece, es dinámico; si es
una mezcla, hay contenido parcialmente dinámico.

Uso básico (desde esta misma carpeta, `diagnostico/`):
    from diagnostico_scraping import diagnosticar_sitio

    resultado = diagnosticar_sitio(
        url="https://elcomercio.pe/alguna-noticia/",
        fragmentos_esperados=[
            "un pedazo EXACTO del título, tal como aparece en pantalla",
            "un pedazo exacto de un párrafo del cuerpo",
            "la fecha visible en la página",
        ],
        umbral_estatico=0.7,  # 70% de los fragmentos deben aparecer para considerarlo estático
    )
    print(resultado.resumen())

También se puede correr directamente: `python diagnostico_scraping.py`
usando el bloque de ejemplo al final del archivo (reemplaza las URLs y
fragmentos de ejemplo por datos reales de artículos que tengas abiertos).
"""

import requests
from dataclasses import dataclass, field
from typing import List, Optional


# Headers "robustos": por defecto `requests` se identifica como
# "python-requests/x.y". Muchos sitios (y sus capas anti-bot) responden con
# error o con una versión recortada de la página a ese User-Agent. Estos
# headers imitan un Chrome real en Windows para que el diagnóstico vea la
# misma página que ve un navegador, y no una respuesta degradada que nos
# haga concluir erróneamente que el sitio es "dinámico".
HEADERS_ROBUSTOS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Accept-Language": "es-PE,es;q=0.9,en;q=0.8",
    "Accept-Encoding": "gzip, deflate, br",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
}


@dataclass
class ResultadoDiagnostico:
    """Resultado de diagnosticar una URL.

    Se usa un dataclass (en vez de imprimir directamente) para poder reutilizar
    el resultado programáticamente, por ejemplo para comparar varios sitios o
    guardarlo, y dejar el formato de texto en `resumen()`.
    """
    url: str
    status_code: Optional[int]
    tamano_html: int
    fragmentos_encontrados: List[str] = field(default_factory=list)
    fragmentos_faltantes: List[str] = field(default_factory=list)
    porcentaje_encontrado: float = 0.0
    veredicto: str = ""

    def resumen(self) -> str:
        total = len(self.fragmentos_encontrados) + len(self.fragmentos_faltantes)
        lineas = [
            f"URL: {self.url}",
            f"Status code: {self.status_code}",
            f"Tamaño HTML recibido: {self.tamano_html:,} caracteres",
            f"Fragmentos encontrados: {len(self.fragmentos_encontrados)}/{total} "
            f"({self.porcentaje_encontrado:.0%})",
        ]
        if self.fragmentos_faltantes:
            lineas.append("  Faltantes:")
            for f in self.fragmentos_faltantes:
                preview = f if len(f) <= 60 else f[:60] + "..."
                lineas.append(f"    - {preview}")
        lineas.append(f"VEREDICTO: {self.veredicto}")
        return "\n".join(lineas)


def diagnosticar_sitio(
    url: str,
    fragmentos_esperados: List[str],
    umbral_estatico: float = 0.7,
    timeout: int = 10,
) -> ResultadoDiagnostico:
    """
    Hace un GET simple sobre `url` (sin ejecutar JS, igual que vería BeautifulSoup)
    y verifica cuántos de los `fragmentos_esperados` están presentes en ese HTML crudo.

    Parámetros:
        url:                 página a diagnosticar (idealmente un artículo o listado real).
        fragmentos_esperados: textos copiados LITERALMENTE de lo que se ve en pantalla
                             (mismas mayúsculas y tildes). La comparación es una
                             búsqueda exacta de subcadena, por eso un fragmento
                             con una diferencia mínima se contará como "faltante".
        umbral_estatico:     proporción mínima de fragmentos encontrados para
                             considerar el sitio estático. Se usa 0.7 por defecto
                             en vez de 1.0 para tolerar fragmentos mal copiados
                             o con entidades HTML (por ejemplo `&amp;`).
        timeout:             segundos máximos de espera, para que un sitio caído
                             o lento no deje colgado el diagnóstico.

    Interpretación del veredicto:
    - porcentaje >= umbral_estatico          -> probablemente ESTATICO
    - porcentaje == 0.0                      -> probablemente DINAMICO
    - 0 < porcentaje < umbral_estatico        -> MIXTO/INCIERTO (revisar manualmente)
    - status_code != 200 o HTML muy corto     -> posible BLOQUEO (antibot), no es
                                                  lo mismo que "dinámico"
    """
    if not fragmentos_esperados:
        raise ValueError("Debes pasar al menos un fragmento esperado para comparar.")

    # Un error de red (DNS, timeout, conexión rechazada) no se propaga como
    # excepción: se devuelve como resultado con veredicto de error, para que
    # `diagnosticar_multiples` pueda seguir con los demás sitios en vez de abortar.
    try:
        respuesta = requests.get(url, headers=HEADERS_ROBUSTOS, timeout=timeout)
    except requests.RequestException as e:
        return ResultadoDiagnostico(
            url=url,
            status_code=None,
            tamano_html=0,
            fragmentos_faltantes=list(fragmentos_esperados),
            porcentaje_encontrado=0.0,
            veredicto=f"[ERROR DE CONEXION] {e}",
        )

    html = respuesta.text
    # Búsqueda de subcadena exacta sobre el HTML crudo: es deliberadamente simple.
    # No se parsea el HTML porque lo que se quiere saber es si el texto está
    # presente en la respuesta del servidor, sin importar en qué etiqueta.
    encontrados = []
    faltantes = []
    for f in fragmentos_esperados:
        if f in html:
            encontrados.append(f)
        else:
            faltantes.append(f)
    porcentaje = len(encontrados) / len(fragmentos_esperados)

    # El chequeo de bloqueo va PRIMERO y aparte: un antibot no es lo mismo
    # que "el sitio es dinámico", aunque el síntoma (fragmentos ausentes) se parezca.
    # Si no se separaran, una página de verificación anti-bot se diagnosticaría
    # como "dinámica" y se tomaría una decisión técnica equivocada.
    if respuesta.status_code != 200:
        veredicto = f"[POSIBLE BLOQUEO] status code {respuesta.status_code} - revisar antibot"
    elif len(html) < 2000:
        # Umbral heurístico (no un valor oficial): una página real de noticias
        # pesa decenas de miles de caracteres; una de apenas unos miles suele
        # ser un captcha o un mensaje de "acceso denegado" con status 200.
        veredicto = "[HTML SOSPECHOSAMENTE CORTO] posible bloqueo o página de verificación"
    elif porcentaje >= umbral_estatico:
        veredicto = f"[ESTATICO] BeautifulSoup + requests debería bastar ({porcentaje:.0%} de fragmentos presentes)"
    elif porcentaje == 0.0:
        veredicto = "[DINAMICO] ningún fragmento presente - el contenido lo genera JS. Usa Selenium/Playwright o busca la API interna"
    else:
        veredicto = (
            f"[MIXTO/INCIERTO] solo {porcentaje:.0%} de fragmentos presentes. "
            "Podría ser parcialmente dinámico - revisa manualmente cuáles fragmentos faltaron"
        )

    return ResultadoDiagnostico(
        url=url,
        status_code=respuesta.status_code,
        tamano_html=len(html),
        fragmentos_encontrados=encontrados,
        fragmentos_faltantes=faltantes,
        porcentaje_encontrado=porcentaje,
        veredicto=veredicto,
    )


def diagnosticar_multiples(sitios: dict) -> None:
    """
    sitios: diccionario en la forma
        {
            "Nombre del sitio": {
                "url": "https://...",
                "fragmentos": ["frase 1", "frase 2", ...],
                "umbral_estatico": 0.7,   # opcional, default 0.7
            },
            ...
        }
    Imprime un diagnóstico por cada sitio, uno tras otro, para poder comparar
    de un vistazo varios diarios con los mismos criterios.
    """
    print("=" * 70)
    for nombre, datos in sitios.items():
        print(f"\n### {nombre} ###")
        resultado = diagnosticar_sitio(
            url=datos["url"],
            fragmentos_esperados=datos["fragmentos"],
            umbral_estatico=datos.get("umbral_estatico", 0.7),
        )
        print(resultado.resumen())
        print("-" * 70)


if __name__ == "__main__":
    # EJEMPLO DE USO: los fragmentos de abajo son titulares reales de un día
    # concreto y dejarán de existir cuando el sitio los rote. Para volver a
    # ejecutar el diagnóstico, reemplaza cada URL por una página real del diario
    # y cada fragmento por texto copiado LITERALMENTE (mismas mayúsculas/tildes)
    # de lo que ves en pantalla.
    sitios_a_probar = {
        "El Comercio": {
            "url": "https://elcomercio.pe/lima/ositran-verifica-culminacion-de-obras-de-la-fase-1b-del-nuevo-terminal-del-jorge-chavez-ultimas-noticia/",
            "fragmentos": [
                "El Organismo Supervisor de la Inversión en Infraestructura de Transporte de Uso Público (Ositrán) informó que culminó la supervisión de las obras",
                "La Fase 1B incorporó 63,000 metros cuadrados adicionales a los 209,000 ya operativos en la Fase 1A",
                "La supervisión también verificó la incorporación de dos nuevos sistemas de recogida de equipajes",
            ],
        },
        "Diario Correo": {
            "url": "https://diariocorreo.pe/espectaculos/robbie-williams-regresa-a-lima-concierto-sera-el-12-de-diciembre-en-san-marcos-noticia/",
            "fragmentos": [
                "Robbie Williams confirmó su regreso a Lima para ofrecer el gran cierre de su gira",
                "se presentará el sábado 12 de diciembre en el Estadio de San Marcos",
                "Las entradas adquiridas para el concierto del 24 de setiembre serán válidas para la nueva fecha del 12 de diciembre",
            ],
        },
    }

    diagnosticar_multiples(sitios_a_probar)
