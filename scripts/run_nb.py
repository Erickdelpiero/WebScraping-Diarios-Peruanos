"""
run_nb.py

Ejecuta los notebooks de El Comercio sin abrir Jupyter (por ejemplo, en segundo
plano con nohup), pasándoles el año y la etiqueta de la corrida como variables
de entorno (ELCOMERCIO_ANIO y ELCOMERCIO_ETIQUETA). El kernel que lanza nbclient
hereda el entorno de este proceso.

Uso (desde cualquier carpeta):

    python3 scripts/run_nb.py <listado|piloto|completo> <ETIQUETA>

    listado   -> pipeline_listado.ipynb completo (todas sus celdas de código).
    piloto    -> pipeline_contenido.ipynb: Parte 1 + celda "FASE 0 - PILOTO".
    completo  -> pipeline_contenido.ipynb: Parte 1 + celda "CORRIDA COMPLETA".

ETIQUETA es obligatoria: "2025", o "2025_<sufijo>" para pruebas (el año son los
4 primeros dígitos). ELCOMERCIO_DESDE / ELCOMERCIO_HASTA, si están exportadas en
la terminal, llegan tal cual al notebook de listado.

El runner solo imprime al empezar y al terminar; el progreso del contenido se ve
contando las líneas del JSONL de avance. La Parte 4 (consolidación) no se
ejecuta aquí: se corre a mano al final.
"""

import os
import re
import sys
from datetime import datetime
from pathlib import Path

import nbformat
from nbclient import NotebookClient

RAIZ = Path(__file__).resolve().parent.parent   # raíz del repositorio
CARPETA_NB = RAIZ / "elcomercio"
NOTEBOOK = {
    "listado": CARPETA_NB / "pipeline_listado.ipynb",
    "piloto": CARPETA_NB / "pipeline_contenido.ipynb",
    "completo": CARPETA_NB / "pipeline_contenido.ipynb",
}


def ahora() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def rutas_de(modo: str, etiqueta: str) -> list:
    """Archivos que lee o escribe la corrida (mismos nombres que en los notebooks)."""
    if modo == "listado":
        nombres = [f"elcomercio_noticias_{etiqueta}.csv",
                   f"elcomercio_noticias_{etiqueta}_TEMP.csv",
                   f"elcomercio_dias_fallidos_{etiqueta}.csv"]
    else:
        nombres = [f"elcomercio_noticias_{etiqueta}.csv",
                   f"elcomercio_contenido_{etiqueta}.jsonl"]
    return [str(RAIZ / n) for n in nombres]


def celdas_a_ejecutar(nb, modo: str) -> list:
    """Celdas de código que se ejecutan según el modo (las markdown se omiten)."""
    celdas = nb.cells
    if modo == "listado":
        return [c for c in celdas if c.cell_type == "code"]

    def indice(texto):
        return next(i for i, c in enumerate(celdas) if c.cell_type == "code" and texto in c.source)

    i_piloto, i_completo = indice("FASE 0 - PILOTO"), indice("CORRIDA COMPLETA")
    seleccion = [c for i, c in enumerate(celdas) if c.cell_type == "code" and i < i_piloto]
    seleccion.append(celdas[i_piloto] if modo == "piloto" else celdas[i_completo])
    return seleccion


def main() -> None:
    if len(sys.argv) != 3 or sys.argv[1] not in NOTEBOOK:
        sys.exit("Uso: python3 scripts/run_nb.py <listado|piloto|completo> <ETIQUETA>")
    modo, etiqueta = sys.argv[1], sys.argv[2]
    if not re.fullmatch(r"\d{4}(_\w+)?", etiqueta):
        sys.exit(f"ETIQUETA invalida: {etiqueta!r}. Ejemplos: 2025, 2025_fase0")

    os.environ["ELCOMERCIO_ANIO"] = etiqueta[:4]
    os.environ["ELCOMERCIO_ETIQUETA"] = etiqueta

    rango = [f"{v}={os.environ[v]}" for v in ("ELCOMERCIO_DESDE", "ELCOMERCIO_HASTA")
             if os.environ.get(v)]
    print(" ".join(["INICIO", modo, etiqueta, *rutas_de(modo, etiqueta), *rango, ahora()]), flush=True)

    nb = nbformat.read(NOTEBOOK[modo], as_version=4)
    nb.cells = celdas_a_ejecutar(nb, modo)
    try:
        NotebookClient(nb, timeout=None, resources={"metadata": {"path": str(CARPETA_NB)}}).execute()
    finally:
        # El notebook ejecutado no se guarda: su salida de texto queda en el log.
        imprimir_salidas(nb)
    print(f"TERMINADO {modo} {etiqueta} {ahora()}", flush=True)


def imprimir_salidas(nb) -> None:
    """Vuelca al log la salida de texto de cada celda (omite barras de progreso/widgets)."""
    for celda in nb.cells:
        for salida in celda.get("outputs", []):
            if salida.output_type == "stream":
                print(salida.text, end="")
            elif salida.output_type == "execute_result":
                print(salida.get("data", {}).get("text/plain", ""))
            elif salida.output_type == "error":
                print(f"{salida.ename}: {salida.evalue}")
    sys.stdout.flush()


if __name__ == "__main__":
    main()
