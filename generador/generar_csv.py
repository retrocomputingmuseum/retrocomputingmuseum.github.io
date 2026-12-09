#!/usr/bin/env python3
"""
generar_platforms_csv.py

Variante de generar_platforms.py: en lugar de la página HTML, genera un CSV
con las columnas manufacturer, model, year, platform (una fila por entrada).

Uso:
    python generar_platforms_csv.py entradas.json [platforms.csv] [--solo-con-plataforma] [--sep ;]

Opciones:
    --solo-con-plataforma   omite las entradas que no tienen "platform"
                            (por defecto se incluyen, con la columna vacía)
    --sep X                 separador de columnas (por defecto ","; usa ";"
                            si vas a abrirlo con Excel en configuración española)

Salida por defecto: "platforms.csv". Se escribe en UTF-8 con BOM para que
Excel respete los acentos. Orden: plataforma, año y modelo.
"""

import sys
import csv
import json
from pathlib import Path

from generar_fichas import find_entries

COLUMNS = ["manufacturer", "model", "year", "platform"]


def text_of(entry, *keys):
    """Primer valor no vacío entre las claves indicadas, sin espacios sobrantes."""
    for key in keys:
        value = str(entry.get(key) or "").strip()
        if value:
            return value
    return ""


def year_of(entry):
    """Año como entero, o None si no es válido."""
    try:
        return int(str(entry.get("year")).strip()[:4])
    except (TypeError, ValueError):
        return None


def sort_key(entry):
    year = year_of(entry)
    return (
        text_of(entry, "platform").lower() or "\uffff",   # sin plataforma al final
        year if year is not None else 9999,
        text_of(entry, "model").lower(),
    )


def to_row(entry):
    year = year_of(entry)
    return {
        "manufacturer": text_of(entry, "manufacturer"),
        "model": text_of(entry, "model", "title"),
        "year": year if year is not None else "",
        "platform": text_of(entry, "platform"),
    }


def parse_args(argv):
    args = argv[1:]
    only_platform = "--solo-con-plataforma" in args
    args = [a for a in args if a != "--solo-con-plataforma"]

    sep = ","
    if "--sep" in args:
        i = args.index("--sep")
        try:
            sep = args[i + 1]
        except IndexError:
            print("Falta el valor de --sep")
            sys.exit(1)
        del args[i:i + 2]

    if not args:
        print("Uso: python generar_platforms_csv.py entradas.json [platforms.csv] "
              "[--solo-con-plataforma] [--sep ;]")
        sys.exit(1)

    input_path = Path(args[0])
    output_path = Path(args[1]) if len(args) > 1 else Path("platforms.csv")
    return input_path, output_path, only_platform, sep


def main():
    input_path, output_path, only_platform, sep = parse_args(sys.argv)

    with input_path.open("r", encoding="utf-8") as f:
        data = json.load(f)

    entries = find_entries(data)

    if entries and not any("platform" in e for e in entries):
        print("Aviso: ninguna entrada tiene el campo 'platform'. "
              "¿Has regenerado posts.json con la versión actual de wordpress_export.py?")

    if only_platform:
        entries = [e for e in entries if text_of(e, "platform")]

    rows = [to_row(e) for e in sorted(entries, key=sort_key)]

    with output_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS, delimiter=sep)
        writer.writeheader()
        writer.writerows(rows)

    sin_plataforma = sum(1 for r in rows if not r["platform"])
    print(f"Generado: {output_path}  ({len(rows)} filas; {sin_plataforma} sin plataforma)")


if __name__ == "__main__":
    main()
