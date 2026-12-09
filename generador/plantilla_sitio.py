#!/usr/bin/env python3
"""
plantilla_sitio.py

Marco común (cabecera, menú y pie) de las páginas que generan
generar_timeline.py y generar_fichas.py. Las páginas generadas usan el mismo
style.css que el resto del sitio, de modo que heredan el tema claro/oscuro.

Para añadir o renombrar una sección del menú, edita NAV (y el menú de
index.html y de las páginas escritas a mano, si las hay).
"""

import html

BLOG_URL = "https://minibots.wordpress.com"

# (fichero, etiqueta)
NAV = [
    ("index.html", "Home"),
    ("timeline.html", "Timeline"),
    ("computers.html", "Computers"),
    ("video-game-consoles.html", "Video Game Consoles"),
    ("arcades.html", "Arcades"),
    ("platforms.html", "Platforms"),
]


def render_page(*, current, title, description, heading, lead="", body, script=""):
    """Devuelve una página HTML completa dentro del marco del sitio.

    current:  nombre de fichero de la página (para marcar el menú activo)
    body:     HTML del contenido (ya escapado)
    script:   JavaScript propio de la página (sin etiquetas <script>)
    """
    nav_items = []
    for href, label in NAV:
        aria = ' aria-current="page"' if href == current else ""
        nav_items.append(f'          <li><a href="{href}"{aria}>{html.escape(label)}</a></li>')
    nav_html = "\n".join(nav_items)

    lead_html = f'    <p class="lead">{html.escape(lead)}</p>\n' if lead else ""
    script_html = f"\n  <script>\n{script}\n  </script>\n" if script else ""

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{html.escape(title)}</title>
  <meta name="description" content="{html.escape(description)}">
  <script src="theme.js"></script>
  <link rel="stylesheet" href="style.css">
  <link rel="stylesheet" href="components.css">
</head>
<body>
  <header class="site">
    <div class="bar">
      <a class="brand" href="index.html">Minibots</a>
      <nav aria-label="Main">
        <ul>
{nav_html}
        </ul>
      </nav>
      <button id="theme-toggle" class="theme-toggle" type="button" aria-label="Toggle light/dark mode" hidden></button>
    </div>
  </header>

  <main>
    <p class="kicker">Retrocomputing Museum</p>
    <h1>{html.escape(heading)}</h1>
{lead_html}
{body}
  </main>

  <footer class="site">
    <a href="{BLOG_URL}">Minibots</a> is a blog dedicated to robotics, home automation, operating systems, and programming
  </footer>
{script_html}</body>
</html>
"""
