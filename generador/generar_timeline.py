#!/usr/bin/env python3
"""
generar_timeline.py

Genera la página timeline.html (línea de tiempo filtrable por categoría, década
y fabricante) dentro del marco del sitio (cabecera, menú, pie, style.css), a
partir de un JSON con entradas del tipo:

{
    "id": 5515,
    "title": "Emulador de Tangerine Oric Atmos con Lilygo TTgo VGA32",
    "slug": "...",
    "url": "https://...",
    "category": "Retroinformática",   # o "Arcades" o "Videojuegos"
    "tags": [...],
    "manufacturer": "Tangerine",
    "model": "Tangerine Oric Atmos",
    "year": "1984",
    "thumbnail_id": 5516,
    "thumbnail_url": "https://..."
}

Uso:
    python generar_timeline.py entradas.json docs/timeline.html
    python generar_timeline.py entradas.json            # usa docs/timeline.html por defecto

La página resultante enlaza style.css y components.css con rutas relativas;
por tanto, se guarda por defecto en docs/, junto a los recursos del sitio.

Filtros: Category, Era (década) y Main Manufacturers (multiselección). Los tres se combinan. El filtro
de fabricante solo ofrece las marcas con MIN_ITEMS_FABRICANTE o más ítems en la
línea de tiempo (sumando todas las categorías); el resto de marcas siguen
apareciendo en la línea de tiempo cuando el filtro está en "All manufacturers".

El JSON de entrada puede ser:
    - una lista de objetos: [ {...}, {...}, ... ]
    - un objeto con una clave que contenga la lista (se autodetecta la primera
      lista de objetos que se encuentre en el JSON)
"""

import sys
import json
import html
from pathlib import Path
from collections import Counter, defaultdict

from plantilla_sitio import render_page

# ----------------------------------------------------------------------
# Mapeo de la categoría del JSON -> (clase CSS, etiqueta del badge)
# ----------------------------------------------------------------------
CATEGORY_MAP = {
    "Retroinformática": ("ordenador", "Computer"),
    "Arcades":           ("arcade",     "Arcade"),
    "Videojuegos":       ("consola",    "Video Game Console"),
}

# Las entradas con una categoría que no está en CATEGORY_MAP (por ejemplo "Retro")
# no se pintan en la línea de tiempo.

# Orden en que se agrupan las categorías dentro de cada año
CATEGORY_ORDER = ["ordenador", "consola", "arcade"]

# Lado de la línea de tiempo en el que se coloca cada categoría.
# Las categorías no contempladas van a la derecha.
SIDE_MAP = {
    "consola": "left",
    "arcade": "left",
    "ordenador": "right",
}

# Número mínimo de fabricantes que debe ofrecer el submenú Manufacturer.
TARGET_MANUFACTURERS = 10


def find_entries(data):
    """Devuelve la lista de entradas, venga el JSON como lista directa
    o como objeto que contenga la lista en alguna clave."""
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for value in data.values():
            if isinstance(value, list) and value and isinstance(value[0], dict):
                return value
    raise ValueError("No se ha encontrado una lista de entradas en el JSON.")


def manufacturer_name(entry):
    """Nombre del fabricante sin espacios sobrantes ('' si no hay)."""
    return str(entry.get("manufacturer") or "").strip()


def select_manufacturers(conteo, target=TARGET_MANUFACTURERS):
    """Selecciona fabricantes usando el umbral M más alto que mantenga al
    menos `target` fabricantes con M o más productos.

    Si hay menos de `target` fabricantes en total, se muestran todos los que
    tengan al menos un producto. Los empates pueden hacer que aparezcan más
    de `target` fabricantes.

    Devuelve (M, fabricantes), con la lista ordenada alfabéticamente.
    """
    validos = {m: n for m, n in conteo.items() if m and n > 0}
    if not validos:
        return 1, []

    # Buscar desde el mayor número de productos hacia abajo. El primer umbral
    # que deja al menos `target` fabricantes es el M más selectivo posible.
    max_items = max(validos.values())
    for min_items in range(max_items, 0, -1):
        fabricantes = [m for m, n in validos.items() if n >= min_items]
        if len(fabricantes) >= target:
            return min_items, sorted(fabricantes, key=str.lower)

    # Hay menos de `target` fabricantes en total: se incluyen todos.
    return 1, sorted(validos, key=str.lower)


def build_group_card_html(css_class, badge_label, entradas):
    """Genera una única ficha que agrupa todos los modelos de una misma
    categoría dentro de un año, ordenados alfabéticamente.
    Cada modelo lleva su fabricante en data-manufacturer para poder filtrar."""
    titles_html = []
    for entry in sorted(entradas, key=lambda e: str(e.get("model") or "").lower()):
        title = html.escape(str(entry.get("model") or "Sin título"))
        fabricante = html.escape(manufacturer_name(entry))
        url = entry.get("url")
        if url:
            titles_html.append(f'          <div class="tl-title" data-manufacturer="{fabricante}"><a href="{html.escape(url)}" target="_blank" rel="noopener">{title}</a></div>')
        else:
            titles_html.append(f'          <div class="tl-title" data-manufacturer="{fabricante}">{title}</div>')

    titles_block = "\n".join(titles_html)

    return f"""        <div class="timeline-card {css_class}">
          <span class="badge badge-{css_class}">{badge_label}</span>
{titles_block}
        </div>"""


def build_timeline_html(entries):
    # Agrupar por año
    by_year = defaultdict(list)
    omitidas = Counter()
    for entry in entries:
        if entry.get("category", "") not in CATEGORY_MAP:
            omitidas[str(entry.get("category"))] += 1
            continue  # categoría no contemplada: fuera de la línea de tiempo

        manufacturer = entry.get("manufacturer")
        if manufacturer is None or str(manufacturer).strip().lower() == "null":
            continue  # se excluyen las entradas sin fabricante

        year_raw = entry.get("year")
        if year_raw is None:
            continue
        try:
            year = int(str(year_raw).strip()[:4])
        except ValueError:
            continue
        by_year[year].append(entry)

    if omitidas:
        detalle = ", ".join(f"{cat} ({n})" for cat, n in omitidas.most_common())
        print(f"Omitidas de la línea de tiempo por categoría no contemplada: {detalle}")

    years_sorted = sorted(by_year.keys())
    decades_presentes = sorted({(y // 10) * 10 for y in years_sorted})

    # --- Fabricantes: umbral M dinámico para mostrar al menos 10 ---
    conteo = Counter(
        manufacturer_name(e) for entradas_anyo in by_year.values() for e in entradas_anyo
    )
    min_items_fabricante, fabricantes_filtro = select_manufacturers(conteo)
    print(
        f"Filtro Manufacturer: {len(fabricantes_filtro)} fabricantes "
        f"con {min_items_fabricante}+ productos (M={min_items_fabricante})"
    )

    # --- Bloques de año ---
    year_blocks = []
    anchored_decades = set()
    for year in years_sorted:
        decade = (year // 10) * 10

        # El primer año de cada década lleva el ancla (timeline.html#1980).
        # scroll-margin-top evita que la cabecera fija lo tape.
        anchor = ""
        if decade not in anchored_decades:
            anchored_decades.add(decade)
            anchor = f' id="{decade}" style="scroll-margin-top: 6rem"'

        # Agrupar las entradas del año por categoría (clase CSS)
        por_categoria = defaultdict(list)
        for entry in by_year[year]:
            css_class, badge_label = CATEGORY_MAP[entry.get("category", "")]
            por_categoria[(css_class, badge_label)].append(entry)

        # Ordenar los grupos según CATEGORY_ORDER (categorías no listadas van al final)
        grupos_ordenados = sorted(
            por_categoria.items(),
            key=lambda item: CATEGORY_ORDER.index(item[0][0]) if item[0][0] in CATEGORY_ORDER else 99
        )

        # Repartir las fichas entre el lado izquierdo y el derecho
        lados = {"left": [], "right": []}
        for (css_class, badge_label), entradas in grupos_ordenados:
            lado = SIDE_MAP.get(css_class, "right")
            lados[lado].append(build_group_card_html(css_class, badge_label, entradas))

        left_cards = "\n".join(lados["left"])
        right_cards = "\n".join(lados["right"])

        year_blocks.append(f"""      <div class="year-block"{anchor} data-decade="{decade}">
        <div class="year-label">{year}</div>
        <div class="cards-container">
          <div class="tl-side tl-left">
{left_cards}
          </div>
          <div class="tl-side tl-right">
{right_cards}
          </div>
        </div>
      </div>""")

    timeline_html = "\n\n".join(year_blocks)

    # --- Botones de década (dinámicos según los datos) ---
    decade_buttons = ['<button class="filter-btn active" data-filter="dec" data-value="all" onclick="setDecade(this)">All</button>']
    for decade in decades_presentes:
        decade_buttons.append(
            f'<button class="filter-btn" data-filter="dec" data-value="{decade}" onclick="setDecade(this)">{decade}\'s</button>'
        )
    decade_buttons_html = "\n          ".join(decade_buttons)

    # --- Botones de fabricante (umbral M dinámico; vacío si no hay fabricantes) ---
    manufacturer_buttons_html = ""
    if fabricantes_filtro:
        manufacturer_buttons = ['<button class="filter-btn active" data-filter="man" data-value="all" onclick="setManufacturer(this)">All manufacturers</button>']
        for fabricante in fabricantes_filtro:
            fabricante_esc = html.escape(fabricante)
            manufacturer_buttons.append(
                f'<button class="filter-btn" data-filter="man" data-value="{fabricante_esc}" onclick="setManufacturer(this)">{fabricante_esc}</button>'
            )
        manufacturer_buttons_html = "\n          ".join(manufacturer_buttons)

    return timeline_html, decade_buttons_html, manufacturer_buttons_html


TIMELINE_JS = """  let currentCategory = 'all';
  let currentDecade = 'all';
  const selectedManufacturers = new Set();  // vacío = todos

  // Marca el botón pulsado como activo dentro de su grupo y devuelve su valor
  function activate(group, button) {
    document.querySelectorAll('[data-filter="' + group + '"]').forEach(btn => btn.classList.remove('active'));
    button.classList.add('active');
    return button.getAttribute('data-value');
  }

  function setCategory(button) {
    currentCategory = activate('cat', button);
    applyFilters();
  }

  function setDecade(button) {
    currentDecade = activate('dec', button);
    applyFilters();
  }

  // Multiselección: cada pulsación sobre un fabricante lo añade a la selección;
  // una segunda pulsación lo quita. "All manufacturers" vacía la selección.
  function setManufacturer(button) {
    const value = button.getAttribute('data-value');
    const buttons = document.querySelectorAll('[data-filter="man"]');
    const allButton = document.querySelector('[data-filter="man"][data-value="all"]');

    if (value === 'all') {
      selectedManufacturers.clear();
    } else if (selectedManufacturers.has(value)) {
      selectedManufacturers.delete(value);
    } else {
      selectedManufacturers.add(value);
    }

    buttons.forEach(btn => {
      const v = btn.getAttribute('data-value');
      if (v === 'all') return;
      btn.classList.toggle('active', selectedManufacturers.has(v));
    });
    allButton.classList.toggle('active', selectedManufacturers.size === 0);
    applyFilters();
  }

  // Los tres filtros se combinan. Cada ficha agrupa varios modelos, así que el
  // fabricante se filtra modelo a modelo: una ficha se oculta si no le queda
  // ninguno visible, y un año se oculta si no le queda ninguna ficha.
  function applyFilters() {
    document.querySelectorAll('.year-block').forEach(block => {
      const decadeMatch = (currentDecade === 'all' || block.getAttribute('data-decade') === currentDecade);
      let visibleCardsInBlock = 0;

      block.querySelectorAll('.timeline-card').forEach(card => {
        const categoryMatch = (currentCategory === 'all' || card.classList.contains(currentCategory));
        let visibleTitles = 0;

        card.querySelectorAll('.tl-title').forEach(title => {
          const manufacturerMatch = (selectedManufacturers.size === 0 ||
                                     selectedManufacturers.has(title.getAttribute('data-manufacturer')));
          const show = decadeMatch && categoryMatch && manufacturerMatch;
          title.style.display = show ? '' : 'none';
          // el primer modelo visible no lleva margen superior
          title.style.marginTop = (show && visibleTitles === 0) ? '0' : '';
          if (show) visibleTitles++;
        });

        card.style.display = visibleTitles > 0 ? 'block' : 'none';
        if (visibleTitles > 0) visibleCardsInBlock++;
      });

      block.style.display = visibleCardsInBlock > 0 ? 'block' : 'none';
    });
  }"""


def build_page(timeline_body, decade_buttons, manufacturer_buttons):
    manufacturer_row = ""
    if manufacturer_buttons:
        manufacturer_row = f"""

        <div class="filter-row">
          <span class="filter-label">Main Manufacturers</span>
          {manufacturer_buttons}
        </div>"""

    body = f"""    <div class="timeline-wrap">
      <div class="filter-container wide">
        <div class="filter-row">
          <span class="filter-label">Category</span>
          <button class="filter-btn active" data-filter="cat" data-value="all" onclick="setCategory(this)">All</button>
          <button class="filter-btn" data-filter="cat" data-value="ordenador" onclick="setCategory(this)">🖥️ Computers</button>
          <button class="filter-btn" data-filter="cat" data-value="consola" onclick="setCategory(this)">🎮 Video Game Consoles</button>
          <button class="filter-btn" data-filter="cat" data-value="arcade" onclick="setCategory(this)">🕹️ Arcades</button>
        </div>

        <div class="filter-row">
          <span class="filter-label">Era</span>
          {decade_buttons}
        </div>{manufacturer_row}
      </div>

      <div class="timeline">

{timeline_body}

      </div>
    </div>"""

    return render_page(
        current="timeline.html",
        title="Minibots - Timeline",
        description="Timeline",
        heading="Timeline",
        body=body,
        script=TIMELINE_JS,
    )


def main():
    if len(sys.argv) < 2:
        print("Uso: python generar_timeline.py entradas.json [docs/timeline.html]")
        sys.exit(1)

    input_path = Path(sys.argv[1])
    output_path = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("docs/timeline.html")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with input_path.open("r", encoding="utf-8") as f:
        data = json.load(f)

    entries = find_entries(data)
    timeline_body, decade_buttons, manufacturer_buttons = build_timeline_html(entries)

    output_path.write_text(
        build_page(timeline_body, decade_buttons, manufacturer_buttons),
        encoding="utf-8",
    )
    print(f"HTML generado: {output_path}  ({len(entries)} entradas procesadas)")


if __name__ == "__main__":
    main()
