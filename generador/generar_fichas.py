#!/usr/bin/env python3
"""
generar_fichas.py

A partir del mismo JSON de entradas, genera TRES páginas HTML, una por
categoría, dentro del marco del sitio (cabecera, menú, pie, style.css):

    computers.html               -> category == "Retroinformática"
    video-game-consoles.html     -> category == "Videojuegos"
    arcades.html                 -> category == "Arcades"

Cada página muestra una ficha por modelo (no agrupadas), con imagen en
miniatura, título y año, organizadas por fabricante en formato rejilla.

Uso:
    python generar_fichas.py entradas.json [carpeta_salida]

Si no se indica carpeta de salida, se usa "docs". Esa carpeta debe
contener style.css y components.css al publicar, porque las páginas los
enlazan mediante rutas relativas.
"""

import sys
import json
import html
import base64
from pathlib import Path
from collections import defaultdict

from plantilla_sitio import render_page

# ----------------------------------------------------------------------
# Mapeo de la categoría del JSON -> clase interna (misma que en el timeline)
# ----------------------------------------------------------------------
CATEGORY_MAP = {
    "Retroinformática": "ordenador",
    "Arcades":           "arcade",
    "Videojuegos":       "consola",
}
DEFAULT_CATEGORY_CLASS = "xxx"

# Datos de cada página de salida
PAGES = {
    "ordenador": {
        "filename": "computers.html",
        "page_title": "Computers",
        "stat_label": "computers",
        "accent": "var(--c-ordenador)",
        "lead": ("They are part of the history of computing. Some were pioneers; others followed "
                 "in their footsteps. During the 1970s and 1980s, they left their mark on more than "
                 "one generation of enthusiasts and professionals, and their influence continues to this day."),
    },
    "consola": {
        "filename": "video-game-consoles.html",
        "page_title": "Video Game Consoles",
        "stat_label": "consoles",
        "accent": "var(--c-consola)",
        "lead": ("Since the dawn of home computing, video game consoles have served as a showcase for "
                 "the graphical capabilities of computers. Many of the video game consoles of the 1970s "
                 "and 1980s shared the same processor as the most popular home computers of the time."),
    },
    "arcade": {
        "filename": "arcades.html",
        "page_title": "Arcades",
        "stat_label": "arcades",
        "accent": "var(--c-arcade)",
        "accent_text": "var(--c-arcade-text)",   # el verde claro lleva texto oscuro
        "lead": ("From a technical perspective, the most interesting aspect of classic arcades is their "
                 "architecture. This ranges from specialized hardware to the deployment of multiple "
                 "processors to distribute computing power at a time when it was a fraction of what it is today."),
    },
}

# Marcador de posición embebido (no depende de ningún servicio externo)
_PLACEHOLDER_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="300" height="200">'
    '<rect width="100%" height="100%" fill="#888" fill-opacity="0.25"/></svg>'
)
PLACEHOLDER_IMG = "data:image/svg+xml;base64," + base64.b64encode(_PLACEHOLDER_SVG.encode("utf-8")).decode("ascii")


def find_entries(data):
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for value in data.values():
            if isinstance(value, list) and value and isinstance(value[0], dict):
                return value
    raise ValueError("No se ha encontrado una lista de entradas en el JSON.")


def get_css_class(entry):
    return CATEGORY_MAP.get(entry.get("category", ""), DEFAULT_CATEGORY_CLASS)


def build_card_html(entry):
    title = html.escape(entry.get("model") or "Sin título")
    manufacturer = entry.get("manufacturer")
    manufacturer_attr = html.escape(str(manufacturer)) if manufacturer else ""
    year = entry.get("year")
    year_html = html.escape(str(year)) if year else ""
    url = entry.get("url")
    thumb = entry.get("thumbnail_url") or PLACEHOLDER_IMG

    card_inner = f"""          <img src="{html.escape(thumb)}" alt="{title}" loading="lazy"
               onerror="this.onerror=null;this.src='{PLACEHOLDER_IMG}';">
          <div class="ficha-info">
            <div class="ficha-title">{title}</div>
            <div class="ficha-year">{year_html}</div>
          </div>"""

    if url:
        return f"""        <a class="ficha" data-manufacturer="{manufacturer_attr}" href="{html.escape(url)}" target="_blank" rel="noopener">
{card_inner}
        </a>"""
    else:
        return f"""        <div class="ficha" data-manufacturer="{manufacturer_attr}">
{card_inner}
        </div>"""


def build_page_body(entries_categoria):
    # Agrupar por fabricante
    by_manufacturer = defaultdict(list)
    for entry in entries_categoria:
        manufacturer = str(entry.get("manufacturer"))
        by_manufacturer[manufacturer].append(entry)

    def year_of(entry):
        year_raw = entry.get("year")
        try:
            return int(str(year_raw).strip()[:4])
        except (TypeError, ValueError):
            return 9999  # entradas sin año válido van al final

    fabricantes_ordenados = sorted(by_manufacturer.keys(), key=lambda s: s.lower())

    manufacturer_blocks = []
    for fabricante in fabricantes_ordenados:
        entradas_ordenadas = sorted(
            by_manufacturer[fabricante],
            key=lambda e: (year_of(e), str(e.get("model") or "").lower())
        )
        cards = "\n".join(build_card_html(e) for e in entradas_ordenadas)
        fabricante_esc = html.escape(fabricante)
        manufacturer_blocks.append(f"""      <div class="manufacturer-block" data-manufacturer-block="{fabricante_esc}">
        <div class="manufacturer-label">{fabricante_esc}</div>
        <div class="fichas-grid">
{cards}
        </div>
      </div>""")

    body_html = "\n\n".join(manufacturer_blocks)

    manufacturer_buttons = ['<button class="filter-btn active" data-value="all" onclick="setManufacturer(this)">All manufacturers</button>']
    for fabricante in fabricantes_ordenados:
        fabricante_esc = html.escape(fabricante)
        manufacturer_buttons.append(
            f'<button class="filter-btn" data-value="{fabricante_esc}" onclick="setManufacturer(this)">{fabricante_esc}</button>'
        )
    manufacturer_buttons_html = "\n          ".join(manufacturer_buttons)

    return body_html, manufacturer_buttons_html, len(fabricantes_ordenados)


def build_stats_html(rows):
    """Sección "Stats" al final de la página. rows: lista de (etiqueta, valor)."""
    lines = "\n".join(
        f"      <p>{html.escape(label)}: <strong>{value}</strong></p>" for label, value in rows
    )
    return f"""      <section class="stats">
        <h2>Stats</h2>
{lines}
      </section>"""


FICHAS_JS = """  function setManufacturer(button) {
    document.querySelectorAll('.filter-btn').forEach(btn => btn.classList.remove('active'));
    button.classList.add('active');
    const fabricante = button.getAttribute('data-value');

    document.querySelectorAll('.manufacturer-block').forEach(block => {
      const blockManufacturer = block.getAttribute('data-manufacturer-block');
      const matches = (fabricante === 'all' || blockManufacturer === fabricante);
      block.style.display = matches ? 'block' : 'none';

      if (fabricante !== 'all' && blockManufacturer === fabricante) {
        block.scrollIntoView({ behavior: 'smooth', block: 'start' });
      }
    });
  }"""


def build_page(page_info, body_html, manufacturer_buttons_html, stats_html=""):
    accent_style = f"--page-accent: {page_info['accent']}"
    if page_info.get("accent_text"):
        accent_style += f"; --page-accent-text: {page_info['accent_text']}"

    body = f"""    <div class="fichas" style="{accent_style}">
      <div class="filter-container wide">
        <div class="filter-row">
          <span class="filter-label">Manufacturer</span>
          {manufacturer_buttons_html}
        </div>
      </div>

{body_html}

{stats_html}
    </div>"""

    return render_page(
        current=page_info["filename"],
        title=f"Minibots - {page_info['page_title']}",
        description=page_info["page_title"],
        heading=page_info["page_title"],
        lead=page_info["lead"],
        body=body,
        script=FICHAS_JS,
    )


def main():
    if len(sys.argv) < 2:
        print("Uso: python generar_fichas.py entradas.json [carpeta_salida] (por defecto: docs/)")
        sys.exit(1)

    input_path = Path(sys.argv[1])
    output_dir = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("docs")
    output_dir.mkdir(parents=True, exist_ok=True)

    with input_path.open("r", encoding="utf-8") as f:
        data = json.load(f)

    entries = find_entries(data)

    # Excluir entradas sin fabricante (igual que en el timeline)
    entries = [
        e for e in entries
        if e.get("manufacturer") not in (None,) and str(e.get("manufacturer")).strip().lower() != "null"
    ]

    for css_class, page_info in PAGES.items():
        entradas_categoria = [e for e in entries if get_css_class(e) == css_class]
        body_html, manufacturer_buttons_html, n_manufacturers = build_page_body(entradas_categoria)
        stats_html = build_stats_html([
            (f"Total {page_info['stat_label']}", len(entradas_categoria)),
            ("Manufacturers", n_manufacturers),
        ])

        out_path = output_dir / page_info["filename"]
        out_path.write_text(build_page(page_info, body_html, manufacturer_buttons_html, stats_html), encoding="utf-8")
        print(f"Generado: {out_path}  ({len(entradas_categoria)} fichas)")


if __name__ == "__main__":
    main()
