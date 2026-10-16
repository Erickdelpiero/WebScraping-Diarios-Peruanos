"""
unificar_anios.py

Une los CSV consolidados de varios años (salida de la Parte 4 de
`pipeline_contenido.ipynb`, uno por etiqueta) en un único corpus.

Uso (desde cualquier carpeta):

    python3 elcomercio/unificar_anios.py                 # 2025 + 2026
    python3 elcomercio/unificar_anios.py 2025 2026 --sobrescribir

Entrada (solo lectura):  ../elcomercio_noticias_{ETIQUETA}_completo.csv
Salida:                  ../elcomercio_corpus_{primera}_{ultima}.csv

Qué hace
--------
1. Lee cada consolidado (todo como texto: los ids no son números) y le agrega
   `anio_corrida` (la etiqueta de origen). Aborta si algún consolidado tiene ids
   vacíos o repetidos, o fechas que no parsean.
2. Agrega `fecha_peru` = `fecha` (UTC, tal como la entrega el endpoint) - 5 h.
   `fecha` no se modifica.
3. Revisa la frontera entre años consecutivos. El endpoint filtra `date` por día
   calendario de Perú, así que el año A cubre en UTC [A-01-01 05:00Z,
   (A+1)-01-01 05:00Z). Se comprueba que no haya hueco ni solapamiento y se
   informan los ids repetidos entre años.
4. Deduplica por `id`. Si un id aparece en dos años, gana el registro con
   `estado_contenido == "ok"` y, si empatan, el del año más reciente.
5. Escribe primero un .tmp y luego lo renombra con os.replace (atómico), igual
   que la Parte 4.

Los consolidados de entrada ya traen el ÚLTIMO registro del JSONL por id (lo
garantiza `consolidar()` en la Parte 4), así que aquí no se relee el JSONL.
"""

import argparse
import os
import sys
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent   # los datos viven en la raíz del repo
COLUMNAS = ["titulo", "fecha", "url", "resumen", "id",
            "texto", "estado_contenido", "metodo_extraccion"]
DESFASE_PERU = pd.Timedelta(hours=5)   # Perú = UTC-5, sin horario de verano


def ruta_consolidado(etiqueta: str) -> Path:
    return RAIZ / f"elcomercio_noticias_{etiqueta}_completo.csv"


def validar(df: pd.DataFrame, nombre: str) -> None:
    """
    Aborta si un consolidado no es una tabla limpia: ids vacíos o repetidos dentro
    del mismo año, o fechas que no parsean (síntomas de una fila partida en dos).
    Los ids repetidos ENTRE años no se tratan aquí: los resuelve la deduplicación.
    """
    problemas = []
    vacios = (df["id"].str.strip() == "").sum()
    if vacios:
        problemas.append(f"{vacios} filas con id vacío")
    repetidos = df.loc[df["id"].duplicated(keep=False) & (df["id"] != ""), "id"].unique()
    if len(repetidos):
        problemas.append(f"{len(repetidos)} ids repetidos (p. ej. {list(repetidos[:5])})")
    malas = df.loc[df["_fecha_utc"].isna(), "id"]
    if len(malas):
        problemas.append(f"{len(malas)} fechas que no parsean (ids: {list(malas[:5])})")
    if problemas:
        sys.exit(f"{nombre} no es válido, no se unifica: " + "; ".join(problemas))


def cargar(etiqueta: str) -> pd.DataFrame:
    ruta = ruta_consolidado(etiqueta)
    if not ruta.exists():
        sys.exit(f"No existe {ruta}. Ejecuta antes la Parte 4 de pipeline_contenido "
                 f"con ELCOMERCIO_ETIQUETA={etiqueta}.")
    df = pd.read_csv(ruta, dtype=str, keep_default_na=False)
    faltan = set(COLUMNAS) - set(df.columns)
    if faltan:
        sys.exit(f"{ruta.name}: faltan columnas {sorted(faltan)}")
    df = df[COLUMNAS].copy()
    df["anio_corrida"] = etiqueta
    # display_date mezcla formatos ("...:01.606Z" y "...:00Z"): ISO8601 acepta ambos.
    df["_fecha_utc"] = pd.to_datetime(df["fecha"], utc=True, format="ISO8601", errors="coerce")
    validar(df, ruta.name)
    df["fecha_peru"] = (df["_fecha_utc"] - DESFASE_PERU).dt.strftime("%Y-%m-%dT%H:%M:%S")
    return df


def resumir(df: pd.DataFrame) -> None:
    dias = df["fecha_peru"].str[:10]
    print(f"  {df['anio_corrida'].iat[0]}: {len(df):,} filas | {df['id'].nunique():,} ids | "
          f"días Perú {dias.min()} a {dias.max()} ({dias.nunique()} distintos) | "
          f"fecha UTC {df['_fecha_utc'].min()} a {df['_fecha_utc'].max()}")
    print("    estados:", df["estado_contenido"].value_counts().to_dict())


def revisar_frontera(anterior: pd.DataFrame, siguiente: pd.DataFrame) -> bool:
    """True si la frontera entre dos años consecutivos está bien (sin hueco ni solape)."""
    anio = int(anterior["anio_corrida"].iat[0][:4])
    limite = pd.Timestamp(f"{anio + 1}-01-01T05:00:00Z")
    max_ant, min_sig = anterior["_fecha_utc"].max(), siguiente["_fecha_utc"].min()
    comunes = set(anterior["id"]) & set(siguiente["id"])
    print(f"\nFrontera {anio}/{anio + 1} (límite UTC {limite}):")
    print(f"  max fecha {anio}: {max_ant}  (< límite: {max_ant < limite})")
    print(f"  min fecha {anio + 1}: {min_sig}  (>= límite: {min_sig >= limite})")
    print(f"  ids en ambos años: {len(comunes)}")

    # Conteo por día Perú en la semana alrededor de la frontera (ni ceros ni picos dobles).
    ventana = pd.concat([anterior, siguiente])
    dias = ventana["fecha_peru"].str[:10]
    cerca = dias[(dias >= f"{anio}-12-28") & (dias <= f"{anio + 1}-01-04")]
    print("  noticias por día Perú:", cerca.value_counts().sort_index().to_dict())
    return max_ant < limite <= min_sig


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("etiquetas", nargs="*", default=["2025", "2026"],
                        help="etiquetas a unir, en orden cronológico (por defecto: 2025 2026)")
    parser.add_argument("--sobrescribir", action="store_true",
                        help="reemplazar el corpus de salida si ya existe")
    args = parser.parse_args()

    etiquetas = sorted(args.etiquetas)
    salida = RAIZ / f"elcomercio_corpus_{etiquetas[0]}_{etiquetas[-1]}.csv"
    if salida.exists() and not args.sobrescribir:
        sys.exit(f"{salida} ya existe. Usa --sobrescribir para reemplazarlo.")

    print("Entradas:")
    marcos = [cargar(e) for e in etiquetas]
    for df in marcos:
        resumir(df)

    frontera_ok = all(revisar_frontera(a, s) for a, s in zip(marcos, marcos[1:])
                      if int(s["anio_corrida"].iat[0][:4]) == int(a["anio_corrida"].iat[0][:4]) + 1)

    corpus = pd.concat(marcos, ignore_index=True)
    total_bruto = len(corpus)
    # Prioridad ante ids repetidos: primero "ok", luego el año más reciente.
    corpus["_es_ok"] = corpus["estado_contenido"].eq("ok")
    corpus = (corpus.sort_values(["_es_ok", "anio_corrida"], ascending=False)
                    .drop_duplicates("id", keep="first")
                    .sort_values("_fecha_utc")
                    .drop(columns=["_es_ok", "_fecha_utc"])
                    .reset_index(drop=True))

    print(f"\nCorpus: {total_bruto:,} filas de entrada -> {len(corpus):,} tras deduplicar por id "
          f"({total_bruto - len(corpus):,} duplicados)")
    print("  estados:", corpus["estado_contenido"].value_counts().to_dict())
    assert corpus["id"].is_unique
    sin_procesar = (corpus["estado_contenido"] == "sin_procesar").sum()
    if sin_procesar:
        print(f"  AVISO: {sin_procesar:,} noticias sin procesar (¿corrida de contenido incompleta?)")
    if not frontera_ok:
        print("  AVISO: la frontera entre años no es contigua: revisar antes de usar el corpus.")

    temporal = str(salida) + ".tmp"
    corpus.to_csv(temporal, index=False, encoding="utf-8-sig")
    os.replace(temporal, salida)   # atómico: o queda el corpus nuevo o el anterior
    print(f"\nCorpus guardado en: {salida}")


if __name__ == "__main__":
    main()
