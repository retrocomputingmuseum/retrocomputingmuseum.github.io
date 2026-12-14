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


def render_page(*, current, title, description, heading, lead="", body, script="",
                extra_head="", components=True, banner=True):
    """Devuelve una página HTML completa dentro del marco del sitio.

    current:  nombre de fichero de la página (para marcar el menú activo)
    body:     HTML del contenido (ya escapado)
    script:   JavaScript propio de la página (sin etiquetas <script>)
    extra_head:  HTML extra para el <head> (meta og:, <style> propio...), tal cual
    components:  False para no enlazar components.css (p. ej. en la portada)
    banner:      True (por defecto) muestra el banner común; False o None lo oculta
    """
    nav_items = []
    for href, label in NAV:
        aria = ' aria-current="page"' if href == current else ""
        nav_items.append(f'          <li><a href="{href}"{aria}>{html.escape(label)}</a></li>')
    nav_html = "\n".join(nav_items)

    lead_html = f'    <p class="lead">{html.escape(lead)}</p>\n' if lead else ""
    components_html = '  <link rel="stylesheet" href="components.css">\n' if components else ""
    extra_head_html = extra_head + "\n" if extra_head else ""
    banner_html = ""
    if banner:
        banner_html = (
            '  <div class="site-banner">\n'
            '    <div class="banner-inner">\n'
            '      <picture>\n'
            '        <source media="(max-width: 700px)" srcset="img/banner-m.webp">\n'
            '        <img src="img/banner.webp" alt="Vintage arcade cabinets, computers and consoles">\n'
            '      </picture>\n'
            '      <p class="banner-kicker">Retrocomputing Museum</p>\n'
            '    </div>\n'
            '  </div>\n'
        )
    # Con banner, el rótulo "Retrocomputing Museum" va sobre la imagen
    kicker_html = "" if banner else '    <p class="kicker">Retrocomputing Museum</p>\n'
    script_html = f"\n  <script>\n{script}\n  </script>\n" if script else ""

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{html.escape(title)}</title>
  <meta name="description" content="{html.escape(description)}">
  <script src="theme.js"></script>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Open+Sans:wght@400;600;700&amp;family=Share+Tech&amp;family=Nunito:wght@800&amp;display=swap">
  <link rel="stylesheet" href="style.css">
{components_html}  <link rel="stylesheet" href="brand.css">
{extra_head_html}</head>
<body>
  <header class="site">
    <div class="bar">
      <a class="brand" href="{BLOG_URL}">
        <img src="img/minibots.png" alt="" class="brand-logo">
        <span class="brand-name">mini<span class="brand-bots">bots</span></span>
      </a>
      <nav aria-label="Main">
        <ul>
{nav_html}
        </ul>
      </nav>
      <button id="theme-toggle" class="theme-toggle" type="button" aria-label="Toggle light/dark mode" hidden></button>
    </div>
  </header>
{banner_html}
  <main>
{kicker_html}    <h1>{html.escape(heading)}</h1>
{lead_html}
{body}
  </main>

  <footer class="site">
    <a href="{BLOG_URL}">Minibots</a> is a blog dedicated to robotics, home automation, operating systems, and programming
  </footer>
{script_html}</body>
</html>
"""
