#!/usr/bin/env python3

import html
import json
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import dataclass, asdict, field
from urllib.parse import quote
import re

NS = {
    "wp": "http://wordpress.org/export/1.2/",
    "content": "http://purl.org/rss/1.0/modules/content/",
    "excerpt": "http://wordpress.org/export/1.2/excerpt/",
    "dc": "http://purl.org/dc/elements/1.1/",
}

EXPORT_CATEGORIES = {
    "Videojuegos",
    "Retroinformática",
    "Arcades",
    "Retro",
}

# Solo se exportan los posts con este estado. El export de WordPress también
# incluye borradores (draft), privados (private), pendientes (pending),
# programados (future) y papelera (trash), que no deben llegar a la web.
PUBLISHED_STATUS = "publish"

# Máximo de títulos que se listan en cada apartado del informe
REPORT_MAX_LINES = 30

# <img src="..."> dentro del contenido del post (comillas dobles o simples)
IMG_SRC_RE = re.compile(
    r"""<img\b[^>]*?\bsrc\s*=\s*(["'])(.*?)\1""",
    re.IGNORECASE | re.DOTALL,
)

# Imágenes del contenido que no sirven como miniatura (emojis, píxeles de
# seguimiento, avatares)
IGNORED_IMAGE_HOSTS = (
    "s.w.org",
    "pixel.wp.com",
    "stats.wordpress.com",
    "gravatar.com",
)


@dataclass
class Attachment:
    id: int
    title: str
    url: str


@dataclass
class Post:
    id: int
    title: str
    slug: str
    url: str

    category: str | None = None
    tags: list[str] = field(default_factory=list)

    manufacturer: str | None = None
    model: str | None = None
    year: str | None = None
    platform: str | None = None

    thumbnail_id: int | None = None
    thumbnail_url: str | None = None


class WordpressExport:

    def __init__(
            self,
            filenames,
            manufacturers_file="manufacturers.txt",
            boards_file="boards.txt",
            ):

        if isinstance(filenames, str):
            filenames = [filenames]

        self.filenames = filenames
        self.posts = []
        self.attachments = {}

        # Etiquetas conocidas: {nombre en minúsculas: nombre canónico}
        self.manufacturers = load_names(manufacturers_file)
        self.boards = load_names(boards_file)

        # Datos para el informe de control
        self.skipped_by_status = []      # (estado, título) de posts no publicados
        self.discarded_titles = []       # títulos que no empiezan por "Emulador de"
        self.no_platform = []            # títulos sin ninguna etiqueta de boards.txt
        self.multi_platform = []         # (título, [plataformas]) con varias etiquetas
        self.thumb_featured = 0          # miniaturas tomadas de la imagen destacada
        self.thumb_from_content = []     # (título, motivo) miniatura sacada del contenido
        self.no_image = []               # (título, motivo) sin ninguna imagen utilizable
        self.urls_normalized = 0         # URLs de imagen que ha habido que corregir


    def load(self):

        channels = []

        for filename in self.filenames:

            tree = ET.parse(filename)
            root = tree.getroot()

            channel = root.find("channel")

            if channel is None:
                raise RuntimeError(
                        f"No se encontró <channel> en '{filename}'"
                        )

            channels.append(channel)

        #
        # Primera pasada (sobre todos los ficheros):
        # Leer adjuntos
        #
        for channel in channels:
            self._load_attachments(channel)

        #
        # Segunda pasada (sobre todos los ficheros):
        # Leer posts
        #
        for channel in channels:
            self._load_posts(channel)

    def _load_attachments(self, channel):

        for item in channel.findall("item"):

            post_type = item.findtext("wp:post_type", namespaces=NS)

            if post_type != "attachment":
                continue

            post_id = item.findtext("wp:post_id", namespaces=NS)

            if post_id is None:
                continue

            attachment = Attachment(
                    id=int(post_id),
                    title=item.findtext("title", default=""),
                    url=item.findtext("wp:attachment_url",
                                      default="",
                                      namespaces=NS)
                    )

            self.attachments[attachment.id] = attachment

    def _resolve_featured_image(self, thumbnail_id):
        """
        URL de la imagen destacada. Devuelve (url, None) o (None, motivo).
        """
        if thumbnail_id is None:
            return None, "sin imagen destacada"

        attachment = self.attachments.get(thumbnail_id)

        if attachment is None:
            return None, f"adjunto {thumbnail_id} no encontrado en los export"

        url = normalize_image_url(attachment.url)

        if url is None:
            return None, f"URL de adjunto no válida: {attachment.url!r}"

        if url != attachment.url:
            self.urls_normalized += 1

        return url, None

    def _load_posts(self, channel):

        for item in channel.findall("item"):

            post_type = item.findtext("wp:post_type", namespaces=NS)

            if post_type != "post":
                continue

            post_id = int(item.findtext("wp:post_id", namespaces=NS))

            tags = []
            categories = []

            for cat in item.findall("category"):

                domain = cat.attrib.get("domain")
                text = (cat.text or "").strip()

                if domain == "post_tag":
                  tags.append(text)

                elif domain == "category":
                  categories.append(text)

            category = next(
                (c for c in categories if c in EXPORT_CATEGORIES),
                None
                )

            if category is None:
                continue

            title = (item.findtext("title", default="") or "").strip()

            #
            # Solo posts publicados (se descartan borradores, privados,
            # pendientes, programados y papelera)
            #
            status = (
                item.findtext("wp:status", default="", namespaces=NS) or ""
            ).strip().lower()

            if status != PUBLISHED_STATUS:
                self.skipped_by_status.append((status or "(sin estado)", title))
                continue

            #
            # Solo títulos del tipo "Emulador de ..."
            #
            model = extract_model(title)

            if model is None:
                self.discarded_titles.append(title)
                continue

            thumbnail_id = None

            for meta in item.findall("wp:postmeta", NS):

                key = meta.findtext("wp:meta_key", namespaces=NS)

                if key == "_thumbnail_id":

                    value = meta.findtext(
                            "wp:meta_value",
                            namespaces=NS
                            )

                    if value:
                        thumbnail_id = int(value)

                    break


            year = None
            manufacturer = None
            platforms_found = []

            for tag in tags:
                #
                # Año
                #
                if re.fullmatch(r"(19\d{2}|20\d{2}|2100)", tag):
                    year = tag

                #
                # Fabricante
                #
                manufacturer = self.manufacturers.get(tag.lower(), manufacturer)

                #
                # Plataforma (placa de boards.txt)
                #
                board = self.boards.get(tag.lower())

                if board is not None and board not in platforms_found:
                    platforms_found.append(board)

            #
            # Si hay varias etiquetas de plataforma gana la última (igual que
            # con el fabricante); el informe avisa para que se pueda revisar.
            #
            platform = platforms_found[-1] if platforms_found else None

            if len(platforms_found) > 1:
                self.multi_platform.append((title, platforms_found))
            elif not platforms_found:
                self.no_platform.append(title)

            post = Post(
                    id=post_id,
                    title=title,
                    slug=item.findtext(
                        "wp:post_name",
                        default="",
                        namespaces=NS
                        ),
                    url=item.findtext("link", default=""),
                    category=category,
                    tags=tags,
                    year=year,
                    manufacturer=manufacturer,
                    model=model,
                    platform=platform,
                    thumbnail_id=thumbnail_id,
                    )

            #
            # Miniatura:
            #   1) imagen destacada (_thumbnail_id), si su adjunto está en los export
            #   2) si no, la primera imagen del contenido del post
            #
            url, reason = self._resolve_featured_image(thumbnail_id)

            if url is not None:
                self.thumb_featured += 1

            else:
                content = item.findtext(
                    "content:encoded", default="", namespaces=NS
                )
                found = find_content_image(content)

                if found is not None:
                    url, raw = found
                    if url != raw:
                        self.urls_normalized += 1
                    self.thumb_from_content.append((title, reason))
                else:
                    self.no_image.append((title, reason))

            post.thumbnail_url = url

            self.posts.append(post)

    def save_json(self, filename):

        with open(filename, "w", encoding="utf-8") as f:

            json.dump(
                [asdict(p) for p in self.posts],
                f,
                indent=4,
                ensure_ascii=False,
            )

    def report(self):
        """Informe de control: qué se ha dejado fuera y por qué."""

        def lines(items, fmt):
            for item in items[:REPORT_MAX_LINES]:
                print("   " + fmt(item))
            if len(items) > REPORT_MAX_LINES:
                print(f"   ... y {len(items) - REPORT_MAX_LINES} más")

        print("Informe de control")
        print("-" * 60)

        # Posts no publicados
        if self.skipped_by_status:
            por_estado = Counter(s for s, _ in self.skipped_by_status)
            resumen = ", ".join(f"{s}={n}" for s, n in sorted(por_estado.items()))
            print(f"Descartados por no estar publicados: {len(self.skipped_by_status)} ({resumen})")
            lines(self.skipped_by_status, lambda x: f"[{x[0]}] {x[1]}")
        else:
            print("Descartados por no estar publicados: 0")

        # Títulos que no empiezan por "Emulador de"
        print(f'Descartados por título (no empiezan por "Emulador de"): {len(self.discarded_titles)}')
        lines(self.discarded_titles, lambda t: f"- {t}")

        # Plataformas (boards.txt)
        con_plataforma = len(self.posts) - len(self.no_platform)
        print(
            "Plataforma: "
            f"{con_plataforma} posts con etiqueta de plataforma, "
            f"{len(self.no_platform)} sin ella, "
            f"{len(self.multi_platform)} con varias"
        )
        if self.no_platform:
            print("   Sin etiqueta de plataforma (no saldrán en Platforms):")
            lines(self.no_platform, lambda t: f"   - {t}")
        if self.multi_platform:
            print("   Con varias etiquetas de plataforma (solo se guarda la última):")
            lines(
                self.multi_platform,
                lambda x: f"   - {x[0]}  {x[1]} -> {x[1][-1]!r}",
            )

        # Imágenes
        print("Imágenes:")
        print(f"   Imagen destacada correcta: {self.thumb_featured}")
        print(f"   Tomada de la primera imagen del contenido: {len(self.thumb_from_content)}")
        lines(self.thumb_from_content, lambda x: f"   - {x[0]}  [destacada: {x[1]}]")
        print(f"   Sin imagen (ni destacada ni en el contenido): {len(self.no_image)}")
        lines(self.no_image, lambda x: f"   - {x[0]}  [destacada: {x[1]}]")
        print(f"   URLs corregidas (http->https, espacios, caracteres especiales): {self.urls_normalized}")

        print("-" * 60)


def load_names(filename: str) -> dict[str, str]:
    """
    Lee un fichero con un nombre por línea (manufacturers.txt, boards.txt)
    y devuelve {nombre en minúsculas: nombre tal como está escrito}.
    Así una etiqueta "lilygo ttgo vga32" se guarda con el nombre canónico.
    """
    names = {}

    try:
        # utf-8-sig: tolera ficheros guardados con BOM (Notepad de Windows)
        with open(filename, encoding="utf-8-sig") as f:
            for line in f:
                line = line.strip()
                if line:
                    names[line.lower()] = line
    except FileNotFoundError:
        print(f"Aviso: no existe '{filename}'")

    return names


def normalize_image_url(url: str | None) -> str | None:
    """
    Deja la URL de una imagen lista para <img src="...">:

      - quita espacios y saltos de línea sobrantes
      - //host/ruta            -> https://host/ruta
      - http://host/ruta       -> https://host/ruta (una web en https bloquea
                                  o rompe las imágenes http)
      - elimina lo que haya detrás del nombre del fichero: parámetros
        (?w=300, ?w=300&h=200) y fragmentos (#...)
      - codifica espacios, tildes, comillas, etc., sin volver a codificar lo
        que ya venía codificado (%20 se queda como %20)

    Devuelve None si no queda una URL https utilizable.
    """
    if not url:
        return None

    url = re.sub(r"[\r\n\t]", "", url).strip()

    if url.startswith("//"):
        url = "https:" + url
    elif url.lower().startswith("http://"):
        url = "https://" + url[len("http://"):]

    if not url.lower().startswith("https://"):
        return None

    # Quitar parámetros y fragmento: ...ibm_pc_5150.jpg?w=300 -> ...ibm_pc_5150.jpg
    # (un '?' o '#' que formara parte del nombre vendría codificado como %3F / %23)
    url = re.split(r"[?#]", url, maxsplit=1)[0]

    # Un '%' que no forma parte de una secuencia %XX se codifica como %25
    url = re.sub(r"%(?![0-9A-Fa-f]{2})", "%25", url)

    return quote(url, safe=":/?#[]@!$&()*+,;=%~")


def find_content_image(content: str | None) -> tuple[str, str] | None:
    """
    Primera imagen utilizable del contenido (HTML) de un post.

    Devuelve (url_normalizada, src_original) o None. El src original ya viene
    sin entidades HTML (&#038; -> &), que es como WordPress escribe los
    parámetros de las imágenes (p. ej. ?w=300&#038;h=200). La URL normalizada
    no lleva parámetros (ver normalize_image_url).
    """
    for m in IMG_SRC_RE.finditer(content or ""):

        raw = html.unescape(m.group(2)).strip()

        if any(host in raw for host in IGNORED_IMAGE_HOSTS):
            continue

        url = normalize_image_url(raw)

        if url is not None:
            return url, raw

    return None


def extract_model(title: str) -> str | None:
    """
    Extrae el modelo de títulos del tipo:

        Emulador de Sinclair ZX Spectrum con Lilygo TTgo VGA32

    -> Sinclair ZX Spectrum
    """
    m = re.search(
        r"^Emulador\s+de\s+(?:arcade\s+)?(.+?)(?:\s+con\s+.+)?$",
        title,
        flags=re.IGNORECASE,
    )

    if not m:
        return None

    return m.group(1).strip()


def main():

    if len(sys.argv) < 2:
        print(
                "Uso: "
                f"{sys.argv[0]} archivo1.xml [archivo2.xml ...]"
                )
        sys.exit(1)

    filenames = sys.argv[1:]

    wp = WordpressExport(filenames)

    wp.load()

    print(f"{len(wp.posts)} posts encontrados")
    print(f"{len(wp.attachments)} adjuntos encontrados")

    print()

    wp.report()

    print()

    for post in wp.posts[:5]:

        print(post.title)
        print(post.url)
        print(post.tags)
        print(post.thumbnail_url)
        print("-" * 60)

    wp.save_json("posts.json")


if __name__ == "__main__":
    main()
