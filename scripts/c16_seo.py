#!/usr/bin/env python3
"""C16 SEO diario (solo biblioteca estandar de Python, sin claves ni pagos).

Que hace, cada dia, SOLO con los archivos de ESTA web (nunca mezcla marcas):
  1. Lee todos los sitemaps de la web (los que cita robots.txt y los sitemap*.xml de la raiz).
  2. --extra : busca paginas indexables que no esten en ningun sitemap y las
               pone en sitemap-c16.xml (con lastmod), y lo cita en robots.txt.
  3. --map   : crea mapa-web.html (mapa del sitio en HTML con todas las paginas)
               y pone un enlace a el en la portada, para que toda pagina quede
               a 2 clics de la portada.
  4. --indexnow all|extra : avisa a Bing, Yandex, Seznam, Naver... (IndexNow,
               sin cuenta) de todas las direcciones (all) o solo de las nuevas
               de sitemap-c16.xml (extra). Usa la llave publica ya publicada.
Nunca toca precios, pagos ni correos. Si algo falla, lo dice y no rompe nada.
"""
import argparse
import hashlib
import html
import json
import os
import re
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse, unquote

NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
TODAY = datetime.now(timezone.utc).strftime("%Y-%m-%d")
SKIP_DIRS = {".git", ".github", "node_modules", "estado", "propuestas", "motores", "motores80",
             "scripts", "data", "tests", "aprendizaje", "equipo", "templates", "plantillas",
             "borradores", "kit", "cloudflare", "asistente", "informes-internos", "_site"}
MAP_FILE = "mapa-web.html"
EXTRA_FILE = "sitemap-c16.xml"
STATE_FILE = os.path.join("data", "c16_seo_state.json")
MARK_A, MARK_B = "<!-- c16-seo-map -->", "<!-- /c16-seo-map -->"


def read(p):
    try:
        with open(p, encoding="utf-8", errors="ignore") as f:
            return f.read()
    except OSError:
        return ""


def write_if_changed(p, text):
    if read(p) == text:
        return False
    os.makedirs(os.path.dirname(p) or ".", exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)
    return True


class Site:
    def __init__(self, site):
        self.site = site if site.endswith("/") else site + "/"
        self.host = urlparse(self.site).netloc
        self.bare = self.host.replace("www.", "")

    def same(self, u):
        n = urlparse(u).netloc
        return n.replace("www.", "") == self.bare

    def url_to_file(self, u):
        path = unquote(urlparse(u).path).lstrip("/")
        if path == "" or path.endswith("/"):
            cands = [path + "index.html"]
        elif os.path.splitext(path)[1]:
            cands = [path]
        else:
            cands = [path + ".html", path + "/index.html"]
        for c in cands:
            if os.path.isfile(c):
                return os.path.normpath(c)
        return None


def robots_info():
    txt = read("robots.txt")
    sitemaps, disallow, agent_star = [], [], False
    for line in txt.splitlines():
        k, _, v = line.partition(":")
        k, v = k.strip().lower(), v.strip()
        if k == "sitemap" and v:
            sitemaps.append(v)
        elif k == "user-agent":
            agent_star = (v == "*")
        elif k == "disallow" and agent_star and v:
            disallow.append(v)
    return txt, sitemaps, disallow


def sitemap_urls(S, robots_sitemaps):
    files = set(f for f in os.listdir(".") if re.match(r"sitemap.*\.xml$", f) and f != EXTRA_FILE)
    for sm in robots_sitemaps:
        if S.same(sm):
            f = S.url_to_file(sm)
            if f and f != EXTRA_FILE:
                files.add(f)
    urls, seen_files = {}, set()
    todo = sorted(files)
    while todo:
        f = todo.pop()
        if f in seen_files:
            continue
        seen_files.add(f)
        try:
            root = ET.parse(f).getroot()
        except Exception as e:  # noqa: BLE001
            print(f"[aviso] {f} no es XML valido: {e}")
            continue
        for sm in root.iter(NS + "sitemap"):
            loc = sm.find(NS + "loc")
            if loc is not None and loc.text and S.same(loc.text.strip()):
                lf = S.url_to_file(loc.text.strip())
                if lf:
                    todo.append(lf)
        for u in root.iter(NS + "url"):
            loc = u.find(NS + "loc")
            if loc is not None and loc.text:
                urls[loc.text.strip()] = f
    return urls, sorted(seen_files)


def page_info(fp):
    s = read(fp)
    head = s.split("</head>", 1)[0] if "</head>" in s else s[:200000]
    g = lambda rx: re.search(rx, head, re.I | re.S)  # noqa: E731
    t = g(r"<title[^>]*>(.*?)</title>")
    c = g(r"<link[^>]+rel=[\"']canonical[\"'][^>]*href=[\"']([^\"']+)") or \
        g(r"<link[^>]+href=[\"']([^\"']+)[\"'][^>]*rel=[\"']canonical[\"']")
    return {
        "title": re.sub(r"\s+", " ", html.unescape(t.group(1))).strip() if t else "",
        "canonical": c.group(1).strip() if c else "",
        "noindex": bool(g(r"<meta[^>]+name=[\"']robots[\"'][^>]*noindex")),
        "refresh": bool(g(r"http-equiv=[\"']refresh[\"']")),
        "hash": hashlib.sha1(s.encode("utf-8", "ignore")).hexdigest(),
    }


def scan_html(disallow):
    out = []
    for dp, dn, fn in os.walk("."):
        rel = os.path.relpath(dp, ".")
        parts = [] if rel == "." else rel.split(os.sep)
        if any(p in SKIP_DIRS or p.startswith(".") for p in parts):
            dn[:] = []
            continue
        for f in fn:
            if not f.endswith(".html") or f == "404.html" or re.match(r"google[0-9a-f]+\.html$", f):
                continue
            path = os.path.normpath(os.path.join(rel, f))
            web = "/" + path.replace(os.sep, "/")
            if any(web.startswith(d) for d in disallow if d != "/"):
                continue
            out.append(path)
    return sorted(out)


def file_url(S, fp, info):
    if info["canonical"] and S.same(info["canonical"]):
        return info["canonical"]
    p = fp.replace(os.sep, "/")
    if p == "index.html":
        return S.site
    if p.endswith("/index.html"):
        return S.site + p[: -len("index.html")]
    return S.site + p


def brand_and_logo(S):
    s = read("index.html")
    head = s.split("</head>", 1)[0]
    m = re.search(r"<meta[^>]+property=[\"']og:site_name[\"'][^>]+content=[\"']([^\"']+)", head, re.I)
    brand = html.unescape(m.group(1)).strip() if m else ""
    if not brand:
        t = re.search(r"<title[^>]*>(.*?)</title>", head, re.I | re.S)
        brand = re.split(r"\s[|·—–-]\s", html.unescape(t.group(1)).strip())[0] if t else S.bare
    logo = ""
    for rx in (r"<img[^>]+src=[\"']([^\"']*logo[^\"']*)[\"']",
               r"<link[^>]+rel=[\"'](?:apple-touch-icon|icon)[\"'][^>]*href=[\"']([^\"']+)",
               r"<link[^>]+href=[\"']([^\"']+)[\"'][^>]*rel=[\"'](?:apple-touch-icon|icon)[\"']"):
        m = re.search(rx, s, re.I)
        if m and not m.group(1).startswith("data:"):
            logo = urljoin(S.site, m.group(1))
            break
    return brand, logo


def section_name(key):
    if key == "":
        return "Principal · Main"
    return unquote(key).replace("-", " ").replace("_", " ").strip().capitalize()


def build_map(S, entries):
    """entries: list of (url, title)."""
    brand, logo = brand_and_logo(S)
    groups = {}
    for u, t in entries:
        path = urlparse(u).path.strip("/")
        key = path.split("/")[0] if "/" in path else ""
        if key.endswith(".html"):
            key = ""
        groups.setdefault(key, []).append((u, t))
    E = lambda x: html.escape(x, quote=True)  # noqa: E731
    canon = S.site + MAP_FILE
    desc = f"Mapa del sitio de {brand}: todas las páginas y guías en un solo lugar. Site map of {brand}: every page in one place."
    ld = json.dumps({"@context": "https://schema.org", "@type": "CollectionPage", "name": f"Mapa del sitio · {brand}",
                     "url": canon, "isPartOf": {"@type": "WebSite", "name": brand, "url": S.site}}, ensure_ascii=False)
    parts = [f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Mapa del sitio · Site map | {E(brand)}</title>
<meta name="description" content="{E(desc)}">
<meta name="robots" content="index,follow">
<link rel="canonical" href="{E(canon)}">
<meta property="og:type" content="website">
<meta property="og:title" content="Mapa del sitio · Site map | {E(brand)}">
<meta property="og:description" content="{E(desc)}">
<meta property="og:url" content="{E(canon)}">
<meta property="og:site_name" content="{E(brand)}">
{f'<meta property="og:image" content="{E(logo)}">' if logo else ''}
<script type="application/ld+json">{ld}</script>
<style>
*{{box-sizing:border-box}}body{{margin:0;font-family:system-ui,-apple-system,Segoe UI,Roboto,Arial,sans-serif;color:#1a1a1a;background:#fafafa;line-height:1.45}}
header{{width:100%;padding:16px 4vw;background:#fff;border-bottom:1px solid #e5e5e5;display:flex;align-items:center;gap:14px}}
header img{{height:40px;width:auto}}header a{{color:#111;text-decoration:none;font-weight:700;font-size:20px}}
main{{width:100%;padding:24px 4vw 40px}}h1{{font-size:26px;margin:0 0 6px}}h2{{font-size:18px;margin:28px 0 8px;border-bottom:1px solid #ddd;padding-bottom:4px}}
ul{{columns:3 320px;column-gap:28px;padding-left:18px;margin:0}}li{{margin:3px 0;break-inside:avoid}}a{{color:#0b57d0}}
footer{{width:100%;padding:18px 4vw;font-size:13px;color:#555;border-top:1px solid #ddd}}
</style>
</head>
<body>
<header>{f'<img src="{E(logo)}" alt="{E(brand)}">' if logo else ''}<a href="/">{E(brand)}</a></header>
<main>
<h1>Mapa del sitio · Site map</h1>
<p>{len(entries)} páginas · pages</p>
"""]
    for key in sorted(groups, key=lambda k: (k != "", k)):
        items = sorted(groups[key], key=lambda x: (x[0] != S.site, x[1].lower(), x[0]))
        parts.append(f"<h2>{E(section_name(key))}</h2>\n<ul>\n")
        for u, t in items:
            label = (t or urlparse(u).path)[:120]
            parts.append(f'<li><a href="{E(u)}">{E(label)}</a></li>\n')
        parts.append("</ul>\n")
    parts.append(f'</main>\n<footer><a href="/">{E(brand)}</a></footer>\n</body>\n</html>\n')
    return "".join(parts)


def ensure_home_link(path):
    s = read(path)
    if not s or MAP_FILE in s:
        return False
    i = s.lower().rfind("</body>")
    if i < 0:
        return False
    block = (f'{MARK_A}<nav aria-label="Mapa del sitio" style="width:100%;text-align:center;padding:14px 8px;font-size:13px">'
             f'<a href="/{MAP_FILE}">Mapa del sitio · Site map</a></nav>{MARK_B}\n')
    with open(path, "w", encoding="utf-8") as f:
        f.write(s[:i] + block + s[i:])
    return True


def ensure_robots_sitemap(S, robots_txt):
    line = f"Sitemap: {S.site}{EXTRA_FILE}"
    if line in robots_txt:
        return False
    txt = robots_txt.rstrip("\n") + "\n" + line + "\n" if robots_txt else f"User-agent: *\nAllow: /\n\n{line}\n"
    with open("robots.txt", "w", encoding="utf-8") as f:
        f.write(txt)
    return True


def find_key(explicit):
    """Devuelve (llave, archivo) de la llave publica IndexNow ya publicada en la raiz."""
    if explicit:
        return explicit, explicit + ".txt"
    for f in sorted(os.listdir(".")):
        if not f.endswith(".txt") or f in ("robots.txt", "llms.txt", "llms-full.txt"):
            continue
        k = read(f).strip()
        if re.fullmatch(r"[A-Za-z0-9-]{8,128}", k) and k in f:
            return k, f
    return "", ""


def indexnow(S, key, keyfile, urls):
    if not key:
        print("[indexnow] no hay llave publica en la raiz; no se avisa.")
        return
    urls = [u for u in dict.fromkeys(urls) if S.same(u)]
    if not urls:
        print("[indexnow] nada que avisar.")
        return
    for i in range(0, len(urls), 10000):
        chunk = urls[i:i + 10000]
        body = json.dumps({"host": S.host, "key": key, "keyLocation": f"{S.site}{keyfile}",
                           "urlList": chunk}).encode()
        req = urllib.request.Request("https://api.indexnow.org/indexnow", data=body,
                                     headers={"Content-Type": "application/json; charset=utf-8",
                                              "User-Agent": "C16-SEO/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                print(f"[indexnow] {len(chunk)} direcciones enviadas a Bing/Yandex/Seznam/Naver: respuesta {r.status}")
        except urllib.error.HTTPError as e:
            print(f"[indexnow] respuesta {e.code}: {e.read()[:200]!r}")
        except Exception as e:  # noqa: BLE001
            print(f"[indexnow] fallo de red: {e}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", required=True)
    ap.add_argument("--map", action="store_true")
    ap.add_argument("--extra", action="store_true")
    ap.add_argument("--indexnow", choices=["all", "extra", "none"], default="none")
    ap.add_argument("--key", default="")
    ap.add_argument("--home", action="append", default=[], help="portadas donde enlazar el mapa")
    a = ap.parse_args()
    S = Site(a.site)
    robots_txt, robots_sm, disallow = robots_info()
    sm_urls, sm_files = sitemap_urls(S, robots_sm)
    print(f"[sitemap] {len(sm_urls)} direcciones en {', '.join(sm_files) or 'ningun sitemap'}")

    infos, file_of = {}, {}
    for fp in scan_html(disallow):
        inf = page_info(fp)
        if inf["noindex"] or inf["refresh"]:
            continue
        u = file_url(S, fp, inf)
        if not S.same(u):
            continue
        infos[u] = inf
        file_of[u] = fp
    known = set(sm_urls)
    known_files = {S.url_to_file(u) for u in sm_urls}
    extras = [u for u in infos if u not in known and file_of[u] not in known_files
              and file_of[u] != MAP_FILE]

    changed = []
    if a.map:
        entries = []
        for u in sm_urls:
            f = S.url_to_file(u)
            if f and not f.endswith(".html"):
                continue
            t = page_info(f)["title"] if f else ""
            entries.append((u, t))
        entries += [(u, infos[u]["title"]) for u in extras]
        if write_if_changed(MAP_FILE, build_map(S, entries)):
            changed.append(MAP_FILE)
        for h in (a.home or ["index.html"]):
            if ensure_home_link(h):
                changed.append(h)
        infos[S.site + MAP_FILE] = page_info(MAP_FILE)
        if S.site + MAP_FILE not in known:
            extras.append(S.site + MAP_FILE)

    if a.extra or a.map:
        state = {}
        try:
            state = json.loads(read(STATE_FILE) or "{}")
        except ValueError:
            state = {}
        rows = []
        for u in sorted(set(extras)):
            h = infos.get(u, {}).get("hash", "")
            old = state.get(u)
            lm = old[1] if old and old[0] == h else TODAY
            state[u] = [h, lm]
            rows.append(f"<url><loc>{html.escape(u)}</loc><lastmod>{lm}</lastmod></url>")
        state = {u: v for u, v in state.items() if u in set(extras)}
        if rows:
            xml = ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                   + "\n".join(rows) + "\n</urlset>\n")
            if write_if_changed(EXTRA_FILE, xml):
                changed.append(EXTRA_FILE)
            if write_if_changed(STATE_FILE, json.dumps(state, indent=1, sort_keys=True) + "\n"):
                changed.append(STATE_FILE)
            if ensure_robots_sitemap(S, robots_txt):
                changed.append("robots.txt")
        print(f"[extra] {len(rows)} paginas fuera de los sitemaps -> {EXTRA_FILE if rows else 'ninguna'}")

    print("[cambios] " + (", ".join(changed) if changed else "ninguno"))
    if a.indexnow != "none":
        key, keyfile = find_key(a.key)
        urls = list(sm_urls) + extras if a.indexnow == "all" else extras
        indexnow(S, key, keyfile, urls)
    return 0


if __name__ == "__main__":
    sys.exit(main())
