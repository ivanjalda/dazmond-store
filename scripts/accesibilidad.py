#!/usr/bin/env python3
"""
DAZMOND — Accesibilidad (diario). Solo REVISA y PROPONE: nunca cambia el diseño por su cuenta.

Mira:
  1. Contraste (fórmula WCAG 2.x) de los colores principales de assets/style.css: texto sobre fondo y botones.
     Mínimo 4,5 (texto normal); 3 solo vale para texto grande.
  2. Botones, enlaces con solo icono e inputs con nombre accesible, en index.html y en una ficha /p/.
  3. Idioma del documento (<html lang>) y que no se bloquee el zoom del móvil.
  4. Tamaño mínimo de letra en style.css (menos de 12 px se apunta; menos de 10 px es grave).

Resultado: data/accesibilidad.json (histórico de 30 días) con las propuestas de arreglo.
Telegram solo si hay más fallos que en la medida anterior o si el motor falla.
"""

import os
import re
import sys
import traceback
from html.parser import HTMLParser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import ROOT, notify  # noqa: E402
from motores_util import guardar  # noqa: E402

# Parejas (texto, fondo) que de verdad se usan en la web, con el nombre de las variables de style.css
PAREJAS = [("ivory", "bg", "texto principal"), ("pearl", "bg", "texto secundario"), ("gold", "bg", "títulos y enlaces dorados"),
           ("gold2", "bg", "dorado claro"), ("pearl", "card", "texto secundario sobre tarjeta"),
           ("gold", "card", "dorado sobre tarjeta"), ("ivory", "card2", "texto sobre tarjeta 2"),
           ("#000000", "gold", "botón dorado (texto negro)"), ("#000000", "gold2", "botón dorado claro")]
MIN_TEXTO, MIN_LETRA, LETRA_GRAVE = 4.5, 12.0, 10.0


# ------------------------------------------------------------------ contraste
def hex_rgb(h):
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def luminancia(rgb):
    def c(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (c(v) for v in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contraste(a, b):
    la, lb = sorted((luminancia(hex_rgb(a)), luminancia(hex_rgb(b))), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def variables_css(css):
    m = re.search(r":root\s*\{(.*?)\}", css, re.S)
    return {k: v.lower() for k, v in re.findall(r"--([\w-]+)\s*:\s*(#[0-9a-fA-F]{3,6})\b", m.group(1) if m else "")}


def revisar_contraste(css):
    var, out = variables_css(css), []
    for t, f, que in PAREJAS:
        ct = var.get(t) if not t.startswith("#") else t
        cf = var.get(f)
        if not ct or not cf:
            continue
        r = round(contraste(ct, cf), 2)
        out.append({"pareja": que, "texto": ct, "fondo": cf, "contraste": r, "ok": r >= MIN_TEXTO})
    return out


# ---------------------------------------------------------------- letra mínima
def revisar_letra(css):
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    chicas = []
    for sel, cuerpo in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        m = re.search(r"font-size\s*:\s*([\d.]+)px", cuerpo)
        if m and float(m.group(1)) < MIN_LETRA:
            chicas.append({"selector": " ".join(sel.split())[:60], "px": float(m.group(1))})
    return chicas


# ---------------------------------------------------------------- nombres accesibles
class Nombres(HTMLParser):
    """Recorre el HTML y apunta botones, enlaces solo-icono e inputs sin nombre accesible."""

    def __init__(self):
        super().__init__()
        self.lang, self.viewport = None, ""
        self.fallos, self.pila = [], []
        self.labels_for, self.inputs = set(), []
        self.en_label = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "html":
            self.lang = a.get("lang")
        elif tag == "meta" and a.get("name") == "viewport":
            self.viewport = a.get("content") or ""
        elif tag == "label":
            self.en_label += 1
            if a.get("for"):
                self.labels_for.add(a["for"])
        elif tag in ("button", "a") and not (tag == "a" and not a.get("href")):
            self.pila.append({"tag": tag, "a": a, "texto": "", "svg": False, "id": a.get("id") or a.get("class") or ""})
        elif tag == "svg" and self.pila:
            self.pila[-1]["svg"] = True
        elif tag == "img" and self.pila and (a.get("alt") or "").strip():
            self.pila[-1]["texto"] += a["alt"]
        elif tag in ("input", "select", "textarea") and a.get("type") not in ("hidden", "submit", "button"):
            self.inputs.append({"a": a, "en_label": self.en_label > 0})

    def handle_endtag(self, tag):
        if tag == "label" and self.en_label:
            self.en_label -= 1
        elif tag in ("button", "a") and self.pila and self.pila[-1]["tag"] == tag:
            self.cierra(self.pila.pop())

    def handle_data(self, d):
        if self.pila:
            self.pila[-1]["texto"] += d

    def cierra(self, b):
        a, txt = b["a"], b["texto"].strip()
        if a.get("aria-label") or a.get("aria-labelledby") or a.get("title"):
            return
        if re.search(r"\w", txt):
            return
        if a.get("data-i18n"):  # el texto lo pone app.js al cargar
            return
        quien = f"<{b['tag']} {b['id']}>".replace(" >", ">")
        self.fallos.append({"tipo": "boton_sin_nombre" if not txt else "boton_solo_simbolo", "elemento": quien,
                            "arreglo": f"añadir aria-label a {quien} (ahora: «{txt or 'solo icono'}»)"})

    def cierra_inputs(self):
        for i in self.inputs:
            a = i["a"]
            if a.get("aria-label") or a.get("aria-labelledby") or a.get("title") or i["en_label"] or (a.get("id") and a["id"] in self.labels_for):
                continue
            quien = f"<input {a.get('id') or a.get('name') or a.get('type') or ''}>".replace(" >", ">")
            self.fallos.append({"tipo": "campo_sin_nombre", "elemento": quien,
                                "arreglo": f"añadir aria-label (o <label>) a {quien}; el placeholder no cuenta como nombre"})


def revisar_html(ruta, nombre):
    p = Nombres()
    p.feed(open(ruta, encoding="utf-8").read())
    p.cierra_inputs()
    f = [dict(x, pagina=nombre) for x in p.fallos]
    if not p.lang:
        f.append({"tipo": "sin_idioma", "pagina": nombre, "elemento": "<html>", "arreglo": "añadir lang=\"en\" a <html>"})
    if re.search(r"user-scalable\s*=\s*(no|0)|maximum-scale\s*=\s*1(\.0)?\b", p.viewport):
        f.append({"tipo": "zoom_bloqueado", "pagina": nombre, "elemento": "viewport", "arreglo": "quitar user-scalable=no / maximum-scale=1"})
    return f


def ficha_muestra():
    d = os.path.join(ROOT, "p")
    if os.path.isdir(d):
        for pid in sorted(os.listdir(d)):
            r = os.path.join(d, pid, "index.html")
            if os.path.isfile(r):
                return r, f"p/{pid}/"
    return None, None


def main():
    css = open(os.path.join(ROOT, "assets", "style.css"), encoding="utf-8").read()
    contr = revisar_contraste(css)
    chicas = revisar_letra(css)
    fallos = revisar_html(os.path.join(ROOT, "index.html"), "index.html")
    ruta, nombre = ficha_muestra()
    if ruta:
        fallos += revisar_html(ruta, nombre)

    mal_contraste = [c for c in contr if not c["ok"]]
    graves = [c for c in chicas if c["px"] < LETRA_GRAVE]
    propuestas = [f"{c['pareja']}: contraste {c['contraste']} (mínimo 4,5). Probar aclarar {c['texto']} o oscurecer {c['fondo']}" for c in mal_contraste]
    propuestas += sorted({f["arreglo"] for f in fallos})[:15]
    if chicas:
        propuestas.append(f"subir a 12 px o más las {len(chicas)} reglas de letra pequeña (las de menos de 10 px primero: {len(graves)})")

    metricas = {"contrastes_revisados": len(contr), "contrastes_malos": len(mal_contraste),
                "peor_contraste": min((c["contraste"] for c in contr), default=None),
                "fallos_nombre_idioma": len(fallos), "reglas_letra_pequena": len(chicas), "reglas_letra_grave": len(graves)}
    total = len(mal_contraste) + len(fallos) + len(chicas)
    metricas["total_fallos"] = total
    previo = guardar("accesibilidad", metricas, {"contraste": contr, "fallos": fallos, "letra_pequena": chicas[:40], "propuestas": propuestas})

    print(f"[accesibilidad] {len(contr)} parejas de color ({len(mal_contraste)} por debajo de 4,5) · {len(fallos)} fallos de nombre/idioma · "
          f"{len(chicas)} reglas con letra < 12 px ({len(graves)} < 10 px)")
    for c in contr:
        print(f"   contraste {c['contraste']:>5}  {'ok ' if c['ok'] else 'MAL'}  {c['pareja']} ({c['texto']} sobre {c['fondo']})")
    for f in fallos[:15]:
        print(f"   {f['tipo']}: {f['pagina']} {f['elemento']}")
    for c in chicas[:8]:
        print(f"   letra {c['px']} px: {c['selector']}")
    if previo is not None and total > previo.get("total_fallos", 0):
        notify(f"♿ Accesibilidad: {total} puntos a mejorar (antes {previo.get('total_fallos', 0)}). "
               f"Propuesta: {propuestas[0] if propuestas else 'ver data/accesibilidad.json'}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        notify("♿ El revisor de accesibilidad tuvo un fallo:\n" + traceback.format_exc()[-500:])
        sys.exit(0)
