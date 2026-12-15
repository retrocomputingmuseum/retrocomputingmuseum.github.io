#!/usr/bin/env python3
"""
genera_index.py

Genera la página de inicio estática del museo a partir de posts.json.

Incluye:
  - Presentación del museo.
  - Las tres entradas publicadas más recientemente.
  - Acceso a la timeline, con un resumen horizontal por décadas (una marca
    representativa de cada una).
  - Sección "Inside our museum".
  - Gráfico SVG estático con el número acumulado de emuladores disponibles por año.

La fecha de publicación se obtiene del permalink de WordPress, con formato
.../AAAA/MM/DD/ (posts.json no contiene un campo específico para esa fecha).

Uso desde la raíz del proyecto:
    python3 generador/genera_index.py [posts.json] [docs]
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path
from typing import Any

from plantilla_sitio import render_page


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_INPUT = PROJECT_ROOT / "posts.json"
DEFAULT_OUTPUT = PROJECT_ROOT / "docs"

# WordPress añade la fecha al permalink. Se admiten mes y día de uno o dos dígitos.
PERMALINK_DATE_RE = re.compile(r"/(20\d{2})/(\d{1,2})/(\d{1,2})(?:/|$)")

# Traducción de las categorías de posts.json al nombre de la sección del museo.
# Las categorías no reconocidas se conservan literalmente para no asignarles
# un tipo que no esté respaldado por la clasificación del proyecto.
CATEGORY_LABELS = {
    "Retroinformática": "Computers",
    "Videojuegos": "Video Game Consoles",
    "Arcades": "Arcades",
}


PLACEHOLDER_SVG = """<svg xmlns="http://www.w3.org/2000/svg" width="640" height="420" viewBox="0 0 640 420">
<rect width="640" height="420" fill="#888" fill-opacity=".16"/>
<path d="M210 270h220M250 230h140M280 190h80" stroke="#888" stroke-width="12" stroke-linecap="round" fill="none"/>
</svg>"""


def find_entries(data: Any) -> list[dict[str, Any]]:
    """Acepta el formato habitual (lista) y contenedores JSON con una lista."""
    if isinstance(data, list):
        entries = data
    elif isinstance(data, dict):
        entries = next(
            (value for value in data.values()
             if isinstance(value, list) and (not value or isinstance(value[0], dict))),
            None,
        )
        if entries is None:
            raise ValueError("No se ha encontrado una lista de entradas en el JSON.")
    else:
        raise ValueError("El JSON debe contener una lista de entradas.")

    return [entry for entry in entries if isinstance(entry, dict)]


def parse_publication_date(entry: dict[str, Any]) -> date | None:
    """Obtiene la fecha de publicación del permalink o de un campo de fecha."""
    url = str(entry.get("url") or "")
    match = PERMALINK_DATE_RE.search(url)
    if match:
        try:
            return date(*(int(part) for part in match.groups()))
        except ValueError:
            pass

    # Compatibilidad con futuras versiones de posts.json que incorporen la fecha.
    for key in ("date", "date_gmt", "post_date", "published"):
        raw = entry.get(key)
        if not raw:
            continue
        value = str(raw).strip()
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00")).date()
        except ValueError:
            for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y-%m-%d %H:%M:%S"):
                try:
                    return datetime.strptime(value, fmt).date()
                except ValueError:
                    continue
    return None


def entry_sort_key(item: tuple[int, dict[str, Any]]) -> tuple[date, int, int]:
    """Orden estable: fecha publicada, ID y posición original."""
    index, entry = item
    published = parse_publication_date(entry) or date.min
    try:
        post_id = int(entry.get("id") or 0)
    except (TypeError, ValueError):
        post_id = 0
    return published, post_id, index


def escape(value: Any) -> str:
    return html.escape(str(value), quote=True)


def make_latest_card(entry: dict[str, Any]) -> str:
    title = str(entry.get("model") or entry.get("title") or "Untitled")
    url = str(entry.get("url") or "")
    image_url = str(entry.get("thumbnail_url") or "")
    manufacturer = str(entry.get("manufacturer") or "").strip()
    platform = str(entry.get("platform") or "").strip()
    category = str(entry.get("category") or "").strip()
    card_type = CATEGORY_LABELS.get(category, category)

    if image_url:
        image_html = (
            f'<img src="{escape(image_url)}" alt="{escape(title)}" loading="lazy" '
            'onerror="this.onerror=null;this.style.display=\'none\';">'
        )
    else:
        image_html = (
            '<div class="latest-entry-placeholder" role="img" '
            f'aria-label="Image unavailable for {escape(title)}"></div>'
        )

    if url:
        image_html = (
            f'<a class="latest-entry-image" href="{escape(url)}" '
            f'target="_blank" rel="noopener">{image_html}</a>'
        )
        title_html = (
            f'<a href="{escape(url)}" target="_blank" rel="noopener">'
            f'{escape(title)}</a>'
        )
    else:
        title_html = escape(title)

    details = [value for value in (manufacturer, platform) if value]
    details_html = ""
    if details:
        details_html = f'<p class="latest-entry-details">{escape(" · ".join(details))}</p>'

    type_html = (
        f'<span class="latest-entry-type">{escape(card_type)}</span>' if card_type else ""
    )

    return f'''      <article class="card latest-entry-card">
        {image_html}
        <div class="body">
          <h3>{title_html}</h3>
          {details_html}
          {type_html}
        </div>
      </article>'''


def build_year_chart(entries: list[dict[str, Any]]) -> tuple[str, Counter[int]]:
    """Genera un gráfico de líneas SVG con el total acumulado por año."""
    annual_counts: Counter[int] = Counter()
    for entry in entries:
        published = parse_publication_date(entry)
        if published:
            annual_counts[published.year] += 1

    years = sorted(annual_counts)
    if not years:
        return '<p class="chart-empty">Publication dates are not available.</p>', Counter()

    # El valor de cada año incluye todas las entradas publicadas hasta ese año.
    counts: Counter[int] = Counter()
    running_total = 0
    for year in years:
        running_total += annual_counts[year]
        counts[year] = running_total

    # Dimensiones del área de dibujo SVG.
    width, height = 760, 330
    left, right, top, bottom = 64, 24, 28, 54
    plot_width = width - left - right
    plot_height = height - top - bottom
    max_value = max(counts.values())
    tick_step = max(1, (max_value + 3) // 4)
    axis_max = tick_step * 4

    svg_parts = [
        f'<svg class="year-chart-svg" viewBox="0 0 {width} {height}" '
        'role="img" aria-labelledby="year-chart-title year-chart-desc" '
        'xmlns="http://www.w3.org/2000/svg">',
        '<title id="year-chart-title">Emulators available by year (cumulative)</title>',
        '<desc id="year-chart-desc">' + escape(
            "; ".join(f"{year}: {counts[year]}" for year in years)
        ) + '</desc>',
    ]

    # Ejes y líneas horizontales de referencia.
    for tick in range(5):
        value = tick * tick_step
        y = top + plot_height - (value / axis_max) * plot_height
        svg_parts.append(
            f'<line class="chart-gridline" x1="{left}" y1="{y:.1f}" '
            f'x2="{width - right}" y2="{y:.1f}" />'
        )
        svg_parts.append(
            f'<text class="chart-axis-label" x="{left - 12}" y="{y + 5:.1f}" '
            f'text-anchor="end">{value}</text>'
        )

    # Un punto por año, conectado en orden cronológico.
    slot_width = plot_width / max(1, len(years) - 1)
    points: list[tuple[float, float, int, int]] = []
    for index, year in enumerate(years):
        value = counts[year]
        x = left + (index * slot_width if len(years) > 1 else plot_width / 2)
        y = top + plot_height - (value / axis_max) * plot_height
        points.append((x, y, year, value))

    polyline_points = " ".join(f"{x:.1f},{y:.1f}" for x, y, _, _ in points)
    svg_parts.append(
        f'<polyline class="chart-line" points="{polyline_points}" />'
    )

    for x, y, year, value in points:
        svg_parts.append(
            f'<circle class="chart-point" cx="{x:.1f}" cy="{y:.1f}" r="5.5" />'
        )
        svg_parts.append(
            f'<text class="chart-value" x="{x:.1f}" '
            f'y="{max(top + 14, y - 12):.1f}" text-anchor="middle">{value}</text>'
        )
        svg_parts.append(
            f'<text class="chart-year" x="{x:.1f}" '
            f'y="{height - 20}" text-anchor="middle">{year}</text>'
        )

    svg_parts.append("</svg>")
    chart_html = (
        '<figure class="year-chart">\n'
        + "\n".join(svg_parts)
        + '\n<figcaption>Cumulative number of emulator projects available by year.</figcaption>\n'
        + '</figure>'
    )
    return chart_html, counts


# Elige en el navegador la marca de cada década, evitando repetir la última vista.
DECADE_BRAND_SCRIPT = """      <script>
        document.querySelectorAll('.decade-brand').forEach(function (tag) {
          var brands = JSON.parse(tag.dataset.brands);
          var key = 'decade-brand-' + tag.dataset.decade;
          var last = null;
          try { last = localStorage.getItem(key); } catch (e) {}
          var options = brands.filter(function (b) { return b !== last; });
          if (!options.length) options = brands;
          var pick = options[Math.floor(Math.random() * options.length)];
          tag.textContent = pick;
          try { localStorage.setItem(key, pick); } catch (e) {}
        });
      </script>"""


# Categorías que se muestran en timeline.html (las mismas que CATEGORY_MAP de
# generar_timeline.py). Las demás (por ejemplo "Retro") solo aparecen en
# Platforms: se excluyen de las últimas entradas y de la tira de décadas de la
# portada. El gráfico de acumulados, en cambio, cuenta TODOS los emuladores.
TIMELINE_CATEGORIES = {"Retroinformática", "Arcades", "Videojuegos"}


def build_decade_timeline(entries: list[dict[str, Any]]) -> str:
    """Genera la línea de tiempo horizontal por décadas.

    La década se obtiene del campo "year" (año del equipo, no de publicación).
    De cada década se muestra una sola marca, que cambia en cada visita: un
    script elige al azar entre las de esa década, sin repetir la anterior. Sin
    JavaScript se ve la que tiene más fichas. Se excluyen las
    entradas sin fabricante, sin año o con una categoría que no se pinta en la
    línea de tiempo (por ejemplo "Retro"), igual que en generar_timeline.py.
    """
    by_decade: defaultdict[int, Counter[str]] = defaultdict(Counter)
    for entry in entries:
        if str(entry.get("category") or "").strip() not in TIMELINE_CATEGORIES:
            continue
        manufacturer = str(entry.get("manufacturer") or "").strip()
        if not manufacturer or manufacturer.lower() == "null":
            continue
        try:
            year = int(str(entry.get("year")).strip()[:4])
        except ValueError:
            continue
        by_decade[(year // 10) * 10][manufacturer] += 1

    if not by_decade:
        return ""

    items = []
    for decade in sorted(by_decade):
        brand, _ = min(
            by_decade[decade].items(), key=lambda item: (-item[1], item[0].lower())
        )
        brands = escape(json.dumps(sorted(by_decade[decade], key=str.lower)))
        items.append(
            f'''        <li class="decade-item">
          <span class="decade-label"><a href="timeline.html#{decade}">{decade}'s</a></span>
          <span class="decade-brand" data-decade="{decade}" data-brands="{brands}">{escape(brand)}</span>
        </li>'''
        )

    items_html = "\n".join(items)
    return f'''      <ol class="decade-timeline" aria-label="Timeline by decade">
{items_html}
      </ol>
{DECADE_BRAND_SCRIPT}'''


# <head> propio de la portada: metadatos Open Graph y estilos de sus componentes
INDEX_HEAD = """  <meta property="og:title" content="Minibots">
  <meta property="og:description" content="Minibots' Retrocomputing Museum">
  <meta property="og:type" content="website">
  <style>
    .latest-entries { margin: 2.5rem 0; }
    .latest-entry-card .latest-entry-image { display: block; }
    .latest-entry-card h3 { margin-top: .2rem; }
    .latest-entry-card .latest-entry-details { margin: .45rem 0 0; font-size: .92rem; opacity: .85; }
    .latest-entry-type { display: inline-block; margin-top: .55rem; font-size: .8rem; font-weight: 600; opacity: .82; }
    .year-chart { max-width: 900px; margin: 1.5rem auto 2rem; }
    .year-chart-svg { display: block; width: 100%; height: auto; overflow: visible; }
    .chart-gridline { stroke: currentColor; stroke-width: 1; opacity: .16; }
    .chart-axis-label, .chart-year, .chart-value { fill: currentColor; font: 13px "Open Sans", system-ui, sans-serif; }
    .chart-value { font-weight: 700; }
    .chart-line { fill: none; stroke: #057a6e; stroke-width: 3.5; stroke-linecap: round; stroke-linejoin: round; }
    .chart-point { fill: #057a6e; stroke: Canvas; stroke-width: 2; }
    .year-chart figcaption { margin-top: .4rem; text-align: center; font-size: .9rem; opacity: .75; }
    .chart-empty, .latest-empty { opacity: .75; }
    .decade-timeline { display: flex; margin: 1.75rem 0 0; padding: 0 0 .5rem; list-style: none; overflow-x: auto; }
    .decade-item { position: relative; flex: 1 0 7.5rem; display: flex; flex-direction: column; align-items: center; padding: 0 .35rem; text-align: center; }
    .decade-label { font-weight: 700; font-size: 1.15rem; line-height: 1.5rem; }
    .decade-label a { color: var(--accent); }
    /* Punto sobre el eje */
    .decade-label::after { content: ""; display: block; position: relative; z-index: 1; width: 14px; height: 14px; margin: .6rem auto 0; border-radius: 50%; background: var(--accent); box-shadow: 0 0 0 3px var(--bg); }
    /* Eje horizontal: cada década dibuja su tramo; los extremos empiezan y acaban en el punto */
    .decade-item::before { content: ""; position: absolute; top: calc(2.1rem + 5px); left: 0; right: 0; height: 3px; background: var(--border-dashed); }
    .decade-item:first-child::before { left: 50%; }
    .decade-item:last-child::before { right: 50%; }
    .decade-item:only-child::before { display: none; }
    /* Etiqueta de marca, unida al punto */
    .decade-brand { position: relative; margin-top: 1.1rem; padding: .35rem .75rem; background: var(--panel); border: 1px solid var(--border); border-top: 3px solid var(--accent); border-radius: 8px; font-size: .9rem; font-weight: 600; max-width: 100%; overflow-wrap: anywhere; }
    .decade-brand::before { content: ""; position: absolute; bottom: calc(100% + 3px); left: 50%; width: 2px; height: .85rem; margin-left: -1px; background: var(--accent); opacity: .5; }
    @media (max-width: 560px) {
      .chart-axis-label, .chart-year, .chart-value { font-size: 15px; }
    }
  </style>"""


def is_visible(entry: dict[str, Any]) -> bool:
    """True si la entrada se muestra en las últimas entradas y en la tira de décadas."""
    return str(entry.get("category") or "").strip() in TIMELINE_CATEGORIES


def build_index(entries: list[dict[str, Any]]) -> tuple[str, Counter[int]]:
    """entries: todas las entradas del JSON. Las no visibles (p. ej. "Retro") solo
    cuentan en el gráfico de acumulados."""
    visible = [entry for entry in entries if is_visible(entry)]
    ordered = sorted(enumerate(visible), key=entry_sort_key, reverse=True)
    latest_entries = [entry for _, entry in ordered[:3]]
    latest_html = "\n".join(make_latest_card(entry) for entry in latest_entries)
    chart_html, counts = build_year_chart(entries)          # todos los emuladores
    decade_timeline_html = build_decade_timeline(visible)
    if not decade_timeline_html:
        # Sin datos para la línea temporal se mantiene el botón, para no dejar la sección vacía.
        print(
            "Aviso: no hay línea temporal porque ninguna entrada tiene a la vez "
            "\'manufacturer\' y \'year\'.",
            file=sys.stderr,
        )
        decade_timeline_html = '      <a class="button" href="timeline.html">Follow the Timeline...</a>'

    if not latest_html:
        latest_html = '      <p class="latest-empty">No entries are available yet.</p>'

    body = f'''
    <section class="latest-entries" aria-labelledby="latest-entries-heading">
      <h2 id="latest-entries-heading">Latest entries</h2>
      <div class="cards latest-cards">
{latest_html}
      </div>
    </section>

    <section class="follow-timeline" aria-labelledby="timeline-heading">
      <h2 id="timeline-heading">Follow the timeline</h2>
{decade_timeline_html}
    </section>

    <section class="inside-museum" aria-labelledby="inside-museum-heading">
      <h2 id="inside-museum-heading">Inside our museum</h2>
      <img class="hero-img" src="img/museum.jpg" alt="Inside our museum" onerror="this.style.display='none'">

      <div class="cards">
        <article class="card">
          <img src="img/computers.jpg" alt="" onerror="this.style.display='none'">
          <div class="body">
            <h3><a href="computers.html">Computers</a></h3>
            <p>Preserving the golden era of home computers, from 8-bit trailblazers to 16/32-bit graphical giants.</p>
          </div>
        </article>
        <article class="card">
          <img src="img/consoles.jpg" alt="" onerror="this.style.display='none'">
          <div class="body">
            <h3><a href="video-game-consoles.html">Video Game Consoles</a></h3>
            <p>Recreating original console architectures, linking vintage systems to modern display paradigms.</p>
          </div>
        </article>
        <article class="card">
          <img src="img/arcades.jpg" alt="" onerror="this.style.display='none'">
          <div class="body">
            <h3><a href="arcades.html">Arcades</a></h3>
            <p>Bringing back real cabinet hardware logic, keeping coin-op history.</p>
          </div>
        </article>
      </div>
    </section>

    <section class="emulators-by-year" aria-labelledby="emulators-by-year-heading">
      <h2 id="emulators-by-year-heading">Finding and deploying new emulators</h2>
      <p>Emulators available by year:</p>
      {chart_html}
    </section>
'''
    page = render_page(
        current="index.html",
        title="Minibots",
        description="Minibots' Retrocomputing Museum",
        heading="Minibots' Retrocomputing Museum",
        lead=(
            "An alternative project for preserving computer systems from past decades "
            "through the use of development boards: from Arduino to FPGA, including "
            "ESP32 and Teensy."
        ),
        body=body.strip("\n"),
        extra_head=INDEX_HEAD,
        components=False,
    )
    return page, counts


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Genera docs/index.html con las últimas entradas y el gráfico anual."
    )
    parser.add_argument(
        "posts_json", nargs="?", type=Path, default=DEFAULT_INPUT,
        help=f"JSON de entradas (por defecto: {DEFAULT_INPUT})",
    )
    parser.add_argument(
        "output_dir", nargs="?", type=Path, default=DEFAULT_OUTPUT,
        help=f"Directorio de salida (por defecto: {DEFAULT_OUTPUT})",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    input_path = args.posts_json.expanduser()
    output_dir = args.output_dir.expanduser()

    if not input_path.is_file():
        print(f"Error: no se encuentra el archivo de entrada: {input_path}", file=sys.stderr)
        return 1

    try:
        with input_path.open("r", encoding="utf-8") as source:
            entries = find_entries(json.load(source))
        omitted = Counter(str(e.get("category")) for e in entries if not is_visible(e))
        page, counts = build_index(entries)
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / "index.html"
        output_path.write_text(page, encoding="utf-8")
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"Error al generar el índice: {exc}", file=sys.stderr)
        return 1

    print(f"Generado: {output_path.resolve()}")
    print(f"Entradas procesadas: {len(entries)}")
    if omitted:
        detail = ", ".join(f"{cat} ({n})" for cat, n in omitted.most_common())
        print(f"Fuera de las últimas entradas y de la tira de décadas: {detail} (sí cuentan en el gráfico)")
    print("Últimas entradas:")
    visible_entries = [e for e in entries if is_visible(e)]
    for _, entry in sorted(enumerate(visible_entries), key=entry_sort_key, reverse=True)[:3]:
        category = str(entry.get("category") or "").strip()
        card_type = CATEGORY_LABELS.get(category, category)
        print(f"  - {entry.get('model') or entry.get('title') or 'Untitled'} ({card_type or 'Unclassified'})")
    print("Emuladores disponibles por año (acumulado):")
    for year in sorted(counts):
        print(f"  - {year}: {counts[year]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
