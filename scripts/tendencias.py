#!/usr/bin/env python3
"""
DAZMOND & Co. — Motor de tendencias diario.

Una vez al día pregunta a Gemini (con su búsqueda de Google si la clave la admite) qué se ve en la temporada de las
grandes casas de lujo y las pasarelas, y se queda SOLO con lo genérico e inspirador:
paletas de color (hex), motivos genéricos (rayas, cuadros, florales, geometría déco...), siluetas y prendas,
materiales/acabados y ambiente de foto.

Regla de oro: nada protegido. Un filtro en código rechaza marcas, logos, monogramas y estampados característicos
de una marca. Las fuentes citadas se guardan solo como referencia interna (no se usan para diseñar).

Salida: data/tendencias.json (día actual + histórico corto de 14 días).
La colección diaria (coleccion_diaria.py) y el estudio (design_studio.py) la leen con cargar_vigentes():
si el archivo no existe o tiene más de 3 días, siguen exactamente como siempre.
"""

import json
import os
import re
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

TODAY = datetime.now(timezone.utc).strftime("%Y-%m-%d")
ARCHIVO = "tendencias.json"
MAX_DIAS_VIGENTE = 3      # más viejo que esto: no se usa
HISTORICO_DIAS = 14
MAX_INTENTOS_DIA = 3      # si Gemini falla, se reintenta en las próximas vueltas horarias, no más

# Prendas que entendemos (el resto se descarta). Vocabulario cerrado para poder enlazar con las familias.
PRENDAS = ["dress", "skirt", "trousers", "shorts", "shirt", "bodysuit", "swimwear", "pajamas", "underwear",
           "boots", "slippers", "tie", "bag", "cushion", "t-shirt", "hoodie", "sweatshirt", "polo", "jacket"]
# prenda → familia de coleccion_diaria.py
PRENDA_A_FAMILIA = {
    "dress": "faldas y vestidos", "skirt": "faldas y vestidos",
    "trousers": "pantalones", "shorts": "pantalones",
    "bodysuit": "bodies y baño", "swimwear": "bodies y baño",
    "pajamas": "noche e interior", "underwear": "noche e interior",
    "shirt": "camisas", "boots": "calzado", "slippers": "calzado",
    "tie": "accesorios", "bag": "accesorios", "cushion": "accesorios",
}
# palabra clave del motivo → estilo de coleccion_diaria.py / estilo de design_studio.py
MOTIVO_A_ESTILO = [
    (("stripe", "pinstripe", "rayas", "rayado"), "rayas", None),
    (("check", "plaid", "gingham", "tartan", "harlequin", "checker", "cuadros", "damero", "tablero"), "damero", "celosia"),
    (("deco", "geometric", "geometr", "fan", "sunburst", "chevron"), "deco", "deco"),
    (("lattice", "trellis", "grid", "diamond", "argyle", "celos"), "celosia", "celosia"),
    (("floral", "flower", "botanic", "paisley", "baroque", "ornament", "medallion", "scroll", "damask", "lace",
      "arabesque", "flor", "barroc"), "medallon", "caleido"),
]

# ------------------------------------------------------------------ filtro de marcas y elementos protegidos
MARCAS = [
    "louis vuitton", "vuitton", "dior", "christian dior", "chanel", "gucci", "prada", "miu miu", "hermes", "hermès",
    "burberry", "balenciaga", "saint laurent", "ysl", "yves saint", "fendi", "versace", "valentino", "givenchy",
    "celine", "céline", "loewe", "bottega", "bottega veneta", "balmain", "dolce", "gabbana", "armani", "moschino",
    "ralph lauren", "polo ralph", "tommy hilfiger", "hilfiger", "calvin klein", "hugo boss", "boss", "lacoste",
    "off-white", "off white", "alexander mcqueen", "mcqueen", "stella mccartney", "tom ford", "cartier", "tiffany",
    "bulgari", "bvlgari", "van cleef", "rolex", "jacquemus", "kenzo", "lanvin", "chloe", "chloé", "mugler",
    "schiaparelli", "jil sander", "max mara", "brunello", "cucinelli", "zegna", "ferragamo", "tods", "tod's",
    "coach", "michael kors", "kate spade", "marc jacobs", "tory burch", "oscar de la renta", "carolina herrera",
    "nike", "adidas", "puma", "supreme", "gap", "zara", "h&m", "uniqlo", "fila", "gymshark",
    "vetements", "acne studios", "ami paris", "isabel marant", "etro", "pucci", "missoni", "fendace", "palm angels",
    "amiri", "rick owens", "maison margiela", "margiela", "comme des", "issey", "yohji", "sacai", "toteme", "totême",
    "khaite", "the row", "ganni", "simone rocha", "erdem", "roksanda", "victoria beckham", "thom browne",
    "disney", "marvel", "nova check", "toile de jouy dior", "louis", "lv", "gg", "cd", "ff",
]
# Palabras sueltas muy cortas: solo cuentan como palabra entera (para no frenar «lvory», «cdn»...)
MARCAS_CORTAS = {"lv", "gg", "cd", "ff", "gap", "ysl", "boss", "coach", "louis", "fila", "puma", "etro",
                 "dior", "dolce", "celine"}
PATRON_PROTEGIDO = re.compile(
    r"\b(monogram\w*|logo\w*|wordmark|trademark\w*|®|™|crest|emblem|insignia|signature (?:print|check|pattern|stripe|plaid|"
    r"motif|lining)|house (?:check|plaid|print|stripe|code)|interlocking|double[- ]?[a-z]\b|"
    r"iconic (?:print|pattern|check|monogram)|branded|brand name|label|"
    r"monograma\w*|marca\w*|firma de la casa|estampado (?:de la casa|ic[oó]nico))\b",
    re.I)


def _norm(t):
    return re.sub(r"\s+", " ", str(t or "")).strip()


def contiene_marca(texto):
    """True si el texto nombra una marca o un logo/monograma/estampado característico de una casa."""
    t = _norm(texto).lower()
    if not t:
        return False
    if PATRON_PROTEGIDO.search(t):
        return True
    for m in MARCAS:
        if m in MARCAS_CORTAS or len(m) <= 3:
            if re.search(r"(?<![a-z0-9])" + re.escape(m) + r"(?![a-z0-9])", t):
                return True
        elif m in t:
            return True
    # "X's check", "X check" sin marca conocida: un cuadro/estampado atribuido a un nombre propio
    if re.search(r"\b[A-Z][a-z]+(?:'s|’s)\s+(?:check|plaid|print|stripe|monogram|pattern|motif)\b", _norm(texto)):
        return True
    return False


# ------------------------------------------------------------------ limpieza de la respuesta
def _hex(c):
    c = _norm(c).lstrip("#")
    if re.fullmatch(r"[0-9a-fA-F]{3}", c):
        c = "".join(ch * 2 for ch in c)
    return "#" + c.upper() if re.fullmatch(r"[0-9a-fA-F]{6}", c) else None


def _lista_texto(v, limite, largo=60):
    """Lista de textos limpios, sin marcas ni repetidos."""
    out, vistos = [], set()
    for x in v if isinstance(v, list) else []:
        if isinstance(x, dict):
            x = x.get("name") or x.get("en") or ""
        t = _norm(x)[:largo].lower()
        if t and not contiene_marca(t) and t not in vistos:
            vistos.add(t)
            out.append(t)
    return out[:limite]


def limpiar_tendencia(t, rechazos):
    """Devuelve una tendencia validada y sin marcas, o None. rechazos: lista donde se anota qué se quitó."""
    if not isinstance(t, dict):
        return None
    name_en, name_es = _norm(t.get("name_en") or t.get("name"))[:70], _norm(t.get("name_es"))[:70]
    if not name_en:
        return None
    for campo in (name_en, name_es):
        if contiene_marca(campo):
            rechazos.append(f"tendencia descartada por marca/logo en el nombre: {campo[:50]}")
            return None
    pal = []
    for c in t.get("palette") or t.get("palette_hex") or []:
        h = _hex(c.get("hex") if isinstance(c, dict) else c)
        if h and h not in pal:
            pal.append(h)
    motifs = _lista_texto(t.get("motifs"), 6)
    materiales = _lista_texto(t.get("materials"), 5)
    prendas = [g for g in _lista_texto(t.get("garments"), 8, 30) if g in PRENDAS]
    siluetas = _lista_texto(t.get("silhouettes"), 5)
    for campo in ("motifs", "materials", "silhouettes", "garments"):
        crudo = t.get(campo) if isinstance(t.get(campo), list) else []
        quitados = [x for x in crudo if isinstance(x, str) and contiene_marca(x)]
        for q in quitados:
            rechazos.append(f"{campo}: quitado «{q[:40]}»")
    mood = _norm(t.get("photo_mood"))[:140]
    if contiene_marca(mood):
        rechazos.append("ambiente de foto quitado por marca/logo")
        mood = ""
    if len(pal) < 2 or not (motifs or prendas):
        rechazos.append(f"tendencia incompleta: {name_en[:40]}")
        return None
    try:
        prio = max(1, min(5, int(t.get("priority", 3))))
    except (TypeError, ValueError):
        prio = 3
    return {"name_en": name_en, "name_es": name_es or name_en, "palette": pal[:6], "motifs": motifs,
            "garments": prendas, "silhouettes": siluetas, "materials": materiales, "photo_mood": mood,
            "priority": prio}


def construir(crudo, fuentes, buscada):
    """Convierte la respuesta de Gemini (dict) en el documento del día. (doc | None, rechazos)."""
    rechazos = []
    if not isinstance(crudo, dict):
        return None, ["respuesta no válida"]
    tendencias = []
    for t in crudo.get("trends") or crudo.get("tendencias") or []:
        ok = limpiar_tendencia(t, rechazos)
        if ok:
            tendencias.append(ok)
    tendencias.sort(key=lambda x: -x["priority"])
    tendencias = tendencias[:8]
    for i, t in enumerate(tendencias, 1):
        t["id"] = f"{TODAY.replace('-', '')}-{i}"
    if not tendencias:
        return None, rechazos
    temporada = _norm(crudo.get("season"))[:60]
    if contiene_marca(temporada):
        temporada = ""
    return {"fecha": TODAY, "temporada": temporada or "sin indicar", "con_busqueda_google": bool(buscada),
            "tendencias": tendencias,
            "fuentes": [{"title": _norm(f.get("title"))[:120], "url": f.get("url", "")} for f in (fuentes or [])][:12],
            "fuentes_nota": "Solo referencia interna: no se usan para diseñar."}, rechazos


# ------------------------------------------------------------------ Gemini
PROMPT = """You are the trend analyst of DAZMOND & Co., an American fashion house. Today is {today}.
Look up PUBLIC information about the current season: recent runway shows, cruise/resort collections and fashion press
notes from the big luxury houses and fashion weeks. Then report ONLY generic, inspiring, non-protected design ingredients.

STRICT RULES for everything you return:
- NEVER write any brand, designer, label or house name. Never mention logos, monograms, crests or signature prints/patterns
  of any brand (no monogram letters, no famous house checks or toiles). No copying of specific designs.
- Only generic building blocks: colors, generic motifs (stripes, checks, florals, art deco geometry, generic animal print,
  lattice, medallions...), silhouettes, garment types, materials/finishes and photo mood.
- Palettes: 3 to 5 colors as hex codes like "#1A2B3C".
- "garments": choose only from this list: {prendas}.
- "priority": 1 (minor) to 5 (the strongest trend of the season).
Give 4 to 6 trends. Spanish names must be natural Spanish.

Return ONLY a JSON object, no commentary:
{{"season": "e.g. Spring/Summer 2027 and Resort 2027",
 "trends": [{{"name_en": "", "name_es": "", "palette": ["#RRGGBB"], "motifs": [""], "garments": [""],
              "silhouettes": [""], "materials": [""], "photo_mood": "", "priority": 3}}]}}"""


def _a_json(txt):
    """Saca el JSON de un texto (con o sin ```)."""
    if not txt:
        return None
    t = re.sub(r"^```(?:json)?|```$", "", txt.strip(), flags=re.M).strip()
    m = re.search(r"\{.*\}", t, re.S)
    for cand in (t, m.group(0) if m else None):
        if not cand:
            continue
        try:
            out = json.loads(cand)
            return out if isinstance(out, dict) else None
        except ValueError:
            continue
    return None


def preguntar():
    """Llama a Gemini. Devuelve (dict crudo | None, fuentes, con_busqueda)."""
    import ai_vision
    if not ai_vision.ready():
        print("[tendencias] sin clave de Gemini")
        return None, [], False
    body = {"contents": [{"role": "user", "parts": [{"text": PROMPT.format(today=TODAY, prendas=", ".join(PRENDAS))}]}],
            "generationConfig": {"temperature": 0.5}}
    texto, fuentes, buscada = ai_vision.generate_search(body, 180)
    if texto is None:
        print(f"[tendencias] Gemini no respondió: {ai_vision.LAST_ERROR[:160]}")
    return _a_json(texto), fuentes, buscada


# ------------------------------------------------------------------ lectura para otros scripts
def cargar_vigentes(max_dias=MAX_DIAS_VIGENTE, ruta=None):
    """Lista de tendencias del día si el archivo existe y no tiene más de max_dias; si no, []."""
    try:
        from dz_common import load_json
        doc = load_json(ruta or ARCHIVO, {})
        f = datetime.strptime(str(doc.get("fecha", "")), "%Y-%m-%d").replace(tzinfo=timezone.utc)
        if (datetime.now(timezone.utc) - f).days > max_dias:
            return []
        out = []
        for t in doc.get("tendencias") or []:
            # defensa extra por si alguien edita el archivo a mano: nunca marcas
            vistos = [t.get("name_en"), t.get("name_es")] + list(t.get("motifs") or []) + list(t.get("materials") or [])
            if any(contiene_marca(x) for x in vistos if x):
                continue
            if len([c for c in t.get("palette") or [] if _hex(c)]) >= 2:
                out.append(t)
        return sorted(out, key=lambda x: -int(x.get("priority", 3) or 3))
    except Exception:
        return []


def hex_a_rgb(h):
    h = _hex(h) or "#000000"
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def luminancia(rgb):
    def f(c):
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = rgb
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def contraste(a, b):
    la, lb = sorted((luminancia(a), luminancia(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def paleta_estampado(tendencia, rng):
    """(fondo, motivo, acento) en RGB a partir de la paleta de la tendencia, con buen contraste."""
    cols = [hex_a_rgb(c) for c in tendencia["palette"] if _hex(c)]
    bg = rng.choice(cols)
    fg = max(cols, key=lambda c: contraste(bg, c))
    if contraste(bg, fg) < 3:  # paleta muy plana: marfil u oscuro de la casa
        fg = (245, 241, 232) if luminancia(bg) < 0.4 else (28, 28, 30)
    resto = [c for c in cols if c not in (bg, fg)]
    ac = max(resto, key=lambda c: contraste(bg, c)) if resto else tuple((x + y) // 2 for x, y in zip(bg, fg))
    return bg, fg, ac


def estilo_de(tendencia, indice, ventana):
    """Primer estilo (según la columna `indice` de MOTIVO_A_ESTILO) que encaja con los motivos; si no, None."""
    for motivo in tendencia.get("motifs") or []:
        for claves, *estilos in MOTIVO_A_ESTILO:
            if any(k in motivo for k in claves) and estilos[indice] in ventana:
                return estilos[indice]
    return None


def familias_sugeridas(tendencias):
    """Familias de coleccion_diaria.py que piden las tendencias, de más a menos prioritarias, sin repetir."""
    out = []
    for t in tendencias:
        for g in t.get("garments") or []:
            fam = PRENDA_A_FAMILIA.get(g)
            if fam and fam not in out:
                out.append(fam)
    return out


# ------------------------------------------------------------------ resumen para Telegram
ESTILO_ES = {"rayas": "rayas", "damero": "cuadros", "deco": "geometría art déco", "celosia": "celosía",
             "medallon": "ornamentos florales"}


def resumen(doc):
    ts = doc["tendencias"]
    nombres = ", ".join(t["name_es"] for t in ts[:3])
    top = ts[0]
    estilos = []
    for t in ts[:3]:
        e = estilo_de(t, 0, ESTILO_ES)
        if e and ESTILO_ES[e] not in estilos:
            estilos.append(ESTILO_ES[e])
    fams = familias_sugeridas(ts)[:3]
    lineas = [f"Tendencias de hoy ({doc['temporada']}): {nombres}.",
              f"La colección de mañana usará la paleta de «{top['name_es']}»"
              + (f" y motivos de {', '.join(estilos)}." if estilos else ".")]
    if fams:
        lineas.append("Prendas que suben de prioridad: " + ", ".join(fams) + ".")
    lineas.append("Todo genérico, sin marcas ni logos; los diseños siguen siendo DAZMOND.")
    return "\n".join(lineas)


# ------------------------------------------------------------------ principal
def main(force=False):
    from dz_common import load_json, save_json, notify
    previo = load_json(ARCHIVO, {})
    if previo.get("fecha") == TODAY and not force:
        print("[tendencias] las de hoy ya están hechas")
        return 0
    intentos = previo.get("intentos") or {}
    n = intentos.get("n", 0) if intentos.get("fecha") == TODAY else 0
    if n >= MAX_INTENTOS_DIA and not force:
        print("[tendencias] ya se intentó 3 veces hoy; se sigue con las anteriores")
        return 0
    crudo, fuentes, buscada = preguntar()
    doc, rechazos = construir(crudo, fuentes, buscada)
    for r in rechazos[:12]:
        print(f"[tendencias] filtro: {r}")
    if not doc:
        previo["intentos"] = {"fecha": TODAY, "n": n + 1}
        if previo.get("fecha"):
            save_json(ARCHIVO, previo)
        print("[tendencias] sin tendencias nuevas hoy: se siguen usando las anteriores (si no son viejas)")
        return 0
    doc["filtradas"] = len(rechazos)
    hist = list(previo.get("historico") or [])
    if previo.get("fecha") and previo["fecha"] != TODAY and previo.get("tendencias"):
        hist.insert(0, {"fecha": previo["fecha"], "temporada": previo.get("temporada", ""),
                        "tendencias": previo["tendencias"]})
    doc["historico"] = [h for h in hist if h.get("fecha") != TODAY][:HISTORICO_DIAS]
    save_json(ARCHIVO, doc)
    print(f"[tendencias] {len(doc['tendencias'])} tendencias guardadas ({doc['temporada']}), búsqueda de Google: "
          f"{'sí' if buscada else 'no'}")
    notify(resumen(doc))
    return 0


if __name__ == "__main__":
    sys.exit(main(force="--force" in sys.argv))
