#!/usr/bin/env python3
"""
generar_platforms.py

Genera la página platforms.html: una ficha por emulador, agrupadas por la
plataforma (placa) en la que corre, dentro del marco del sitio (cabecera,
menú, pie, style.css y components.css).

El campo "platform" lo rellena wordpress_export.py a partir de la etiqueta del
post que coincide con un nombre de boards.txt.

Uso:
    python generar_platforms.py entradas.json [docs/platforms.html] [boards.txt]

Las plataformas de cada emulador salen de dos sitios, que se unen: el campo
"platform" del JSON y las etiquetas ("tags") del post que coinciden con un
nombre de boards.txt. Así, un emulador con dos placas aparece en las dos aunque
"platform" solo recoja una. Si no se indica boards.txt se busca en la carpeta
actual; si no existe, solo se usa el campo "platform".

Si no se indica salida, se usa "docs/platforms.html". La página enlaza style.css y
components.css con rutas relativas, así que debe quedar en docs/, junto a los recursos del sitio.

Se incluyen todas las entradas que tengan "platform", sea cual sea su
categoría o su fabricante; las que no tienen plataforma se dejan fuera de la
página y se listan por consola (categoría, año y URL del post) para poder
añadirles la etiqueta.
Cada plataforma es un bloque, ordenadas alfabéticamente; dentro de cada una,
las fichas van por año y modelo. El filtro de la parte superior permite ver
una sola plataforma.
"""

import sys
import json
import html
from pathlib import Path
from collections import defaultdict

from plantilla_sitio import render_page
from generar_fichas import build_card_html, build_stats_html, find_entries

# Datos de la página (editar aquí el texto introductorio y el color)
PAGE_INFO = {
    "filename": "platforms.html",
    "page_title": "Platforms",
    "accent": "#00796b",
    "lead": ("The development boards that bring the museum to life: "
             "every emulator grouped by the platform it runs on."),
}


# Nombres de boards.txt: clave en minúsculas -> nombre tal cual está en el fichero.
BOARDS = {}


def load_boards(path):
    """Lee boards.txt (un nombre por línea) y rellena BOARDS. Devuelve cuántos hay."""
    BOARDS.clear()
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        name = line.strip()
        if name:
            BOARDS[name.casefold()] = name
    return len(BOARDS)


def platforms_of(entry):
    """Plataformas del emulador, sin espacios sobrantes ni repetidas ([] si no hay).

    Un emulador puede correr en más de una plataforma. Se unen:
      - el campo "platform": un texto con un nombre, un texto con varios separados
        por coma, punto y coma o barra vertical, o una lista de textos;
      - las etiquetas del post ("tags") que coinciden con un nombre de boards.txt.
    """
    raw = entry.get("platform")
    if raw is None:
        names = []
    elif isinstance(raw, (list, tuple, set)):
        names = [str(x) for x in raw]
    else:
        names = str(raw).replace(";", ",").replace("|", ",").split(",")
    names += [str(t) for t in (entry.get("tags") or []) if str(t).strip().casefold() in BOARDS]

    result = []
    for name in names:
        name = name.strip()
        name = BOARDS.get(name.casefold(), name)   # nombre canónico si es una placa conocida
        if name and name not in result:
            result.append(name)
    return result


def year_of(entry):
    try:
        return int(str(entry.get("year")).strip()[:4])
    except (TypeError, ValueError):
        return 9999  # entradas sin año válido van al final


def entry_name(entry):
    """Título del post (o el modelo si no hay título)."""
    return str(entry.get("title") or entry.get("model") or "Sin título").strip()


def sin_plataforma_sort_key(entry):
    """Orden del listado: categoría, año y nombre."""
    return (str(entry.get("category") or ""), year_of(entry), entry_name(entry).lower())


def describe_entry(entry):
    """Una línea por entrada: título [categoría, año] URL."""
    year = year_of(entry)
    parts = [str(entry.get("category") or "sin categoría"),
             str(year) if year != 9999 else "sin año"]
    line = f"{entry_name(entry)}  [{', '.join(parts)}]"
    if entry.get("url"):
        line += f"  {entry['url']}"
    return line


def build_page_body(entries):
    # Agrupar por plataforma. Un emulador con varias plataformas aparece en
    # cada una de ellas (la ficha se repite), pero cuenta una sola vez en el total.
    by_platform = defaultdict(list)
    for entry in entries:
        for platform in platforms_of(entry):
            by_platform[platform].append(entry)

    platforms_sorted = sorted(by_platform.keys(), key=lambda s: s.lower())

    blocks = []
    for platform in platforms_sorted:
        ordered = sorted(
            by_platform[platform],
            key=lambda e: (year_of(e), str(e.get("model") or "").lower()),
        )
        cards = "\n".join(build_card_html(e) for e in ordered)
        platform_esc = html.escape(platform)
        blocks.append(f"""      <div class="platform-block" data-platform-block="{platform_esc}">
        <div class="platform-label">{platform_esc}</div>
        <div class="fichas-grid">
{cards}
        </div>
      </div>""")

    body_html = "\n\n".join(blocks)

    buttons = ['<button class="filter-btn active" data-value="all" onclick="setPlatform(this)">All platforms</button>']
    for platform in platforms_sorted:
        platform_esc = html.escape(platform)
        buttons.append(
            f'<button class="filter-btn" data-value="{platform_esc}" onclick="setPlatform(this)">{platform_esc}</button>'
        )
    buttons_html = "\n          ".join(buttons)

    return body_html, buttons_html, len(platforms_sorted)


def count_emulators(entries):
    """Emuladores distintos con al menos una plataforma (cada uno cuenta 1,
    aunque esté en varias plataformas y su ficha se repita en cada una)."""
    return sum(1 for e in entries if platforms_of(e))


PLATFORMS_JS = """  function setPlatform(button) {
    document.querySelectorAll('.filter-btn').forEach(btn => btn.classList.remove('active'));
    button.classList.add('active');
    const platform = button.getAttribute('data-value');

    document.querySelectorAll('.platform-block').forEach(block => {
      const matches = (platform === 'all' || block.getAttribute('data-platform-block') === platform);
      block.style.display = matches ? 'block' : 'none';

      if (platform !== 'all' && matches) {
        block.scrollIntoView({ behavior: 'smooth', block: 'start' });
      }
    });
  }"""


def build_page(body_html, buttons_html, n_platforms, n_emulators=0):
    if n_platforms == 0:
        body = """    <p class="placeholder">No platform data yet.</p>"""
        script = ""
    else:
        body = f"""    <div class="fichas" style="--page-accent: {PAGE_INFO['accent']}">
      <div class="filter-container wide">
        <div class="filter-row">
          <span class="filter-label">Platform</span>
          {buttons_html}
        </div>
      </div>

{body_html}

{build_stats_html([("Total emulators", n_emulators), ("Platforms", n_platforms)])}
    </div>"""
        script = PLATFORMS_JS

    return render_page(
        current=PAGE_INFO["filename"],
        title=f"Minibots - {PAGE_INFO['page_title']}",
        description=PAGE_INFO["page_title"],
        heading=PAGE_INFO["page_title"],
        lead=PAGE_INFO["lead"],
        body=body,
        script=script,
    )


def main():
    if len(sys.argv) < 2:
        print("Uso: python generar_platforms.py entradas.json [docs/platforms.html]")
        sys.exit(1)

    input_path = Path(sys.argv[1])
    output_path = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("docs") / PAGE_INFO["filename"]
    output_path.parent.mkdir(parents=True, exist_ok=True)

    boards_path = Path(sys.argv[3]) if len(sys.argv) > 3 else Path("boards.txt")
    if boards_path.exists():
        print(f"boards.txt: {load_boards(boards_path)} placas ({boards_path})")
    else:
        print(f"Aviso: no se encuentra {boards_path}; las plataformas se toman solo del campo 'platform'.")

    with input_path.open("r", encoding="utf-8") as f:
        data = json.load(f)

    entries = find_entries(data)
    con_plataforma = [e for e in entries if platforms_of(e)]

    if entries and not any("platform" in e for e in entries):
        print("Aviso: ninguna entrada tiene el campo 'platform'. "
              "¿Has regenerado posts.json con la versión actual de wordpress_export.py?")

    body_html, buttons_html, n_platforms = build_page_body(con_plataforma)

    output_path.write_text(
        build_page(body_html, buttons_html, n_platforms, count_emulators(con_plataforma)),
        encoding="utf-8",
    )
    sin_plataforma = [e for e in entries if not platforms_of(e)]

    print(f"Generado: {output_path}  ({count_emulators(con_plataforma)} emuladores en {n_platforms} plataformas; "
          f"{len(sin_plataforma)} entradas sin plataforma)")

    # Listado de las entradas sin plataforma (solo si el JSON ya trae el campo;
    # si no, el aviso de arriba ya lo explica y la lista sería todo el JSON)
    if sin_plataforma and any("platform" in e for e in entries):
        print()
        print(f"Entradas sin plataforma ({len(sin_plataforma)}), a las que falta la etiqueta de boards.txt:")
        for entry in sorted(sin_plataforma, key=sin_plataforma_sort_key):
            print("  - " + describe_entry(entry))


if __name__ == "__main__":
    main()
