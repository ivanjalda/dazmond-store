# -*- coding: utf-8 -*-
"""Base común de los motores (solo Python estándar). Este negocio, y solo este.

El repositorio es PÚBLICO: los motores nunca escriben secretos ni datos personales en pantalla ni en archivos.
"""
import glob
import hashlib
import html
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AHORA = datetime.now(timezone.utc)
HOY = AHORA.strftime("%Y-%m-%d")
UA = "Community16-motores/1.0"
_SECRETOS = [k for k in ("GEMINI_API_KEY", "GEMINI_API_KEY_2", "GEMINI_API_KEY_3", "GROQ_API_KEY", "OPENROUTER_API_KEY",
                         "CLOUDFLARE_API_TOKEN", "GITHUB_TOKEN", "TELEGRAM_BOT_TOKEN", "TELEGRAM_TOKEN", "STRIPE_SECRET_KEY")]
MOTORES = []  # registro de motores nuevos (los rellena el decorador @motor)


def env(n):
    return (os.environ.get(n) or "").strip()


def limpiar(txt):
    """Quita cualquier secreto que se haya colado en un texto."""
    txt = str(txt)
    for k in _SECRETOS:
        v = env(k)
        if len(v) > 8:
            txt = txt.replace(v, "***")
    return txt


def motor(id, rol, desc, fuente, freq="diaria", ventas=False, aplica=False, ia=False):
    """Registra un motor. freq: diaria | semanal | mensual (el día se reparte solo según el nombre)."""
    def deco(fn):
        MOTORES.append(dict(id=id, rol=rol, desc=desc, fuente=fuente, freq=freq, ventas=ventas, aplica=aplica, ia=ia, fn=fn))
        return fn
    return deco


def toca_hoy(m, fecha=None):
    fecha = fecha or AHORA
    h = int(hashlib.md5(m["id"].encode()).hexdigest(), 16)
    if m["freq"] == "semanal":
        return fecha.weekday() == h % 7
    if m["freq"] == "mensual":
        return fecha.day == 1 + h % 28
    return True


class Ctx:
    """Todo lo que un motor necesita: archivos del sitio, catálogo, IA gratuita y dónde escribir."""

    def __init__(self, perfil):
        self.p = perfil
        self.root = ROOT
        self.hoy = HOY
        self.ahora = AHORA
        self.aplicados = []
        self.propuestas = []
        self._cache = {}
        self._lock = threading.Lock()
        self._ia_llamadas = 0
        self.ia_max = int(env("MOTORES_IA_MAX") or 24)
        self.ia_proveedor = {}

    # ---- archivos ----
    def ruta(self, *a):
        return os.path.join(self.root, *a)

    def leer(self, rel, defecto=""):
        try:
            with open(self.ruta(rel), encoding="utf-8", errors="ignore") as f:
                return f.read()
        except OSError:
            return defecto

    def json(self, rel, defecto=None):
        try:
            return json.loads(self.leer(rel) or "null") if self.leer(rel) else defecto
        except ValueError:
            return defecto

    def paginas(self):
        """Todas las páginas HTML publicadas del sitio: {ruta_relativa: texto}."""
        with self._lock:
            if "paginas" not in self._cache:
                out = {}
                for f in glob.glob(self.ruta("**", "*.html"), recursive=True):
                    rel = os.path.relpath(f, self.root).replace(os.sep, "/")
                    if rel.split("/")[0] in (".git", "node_modules", "estado", "propuestas", "tests", "kit") or rel.startswith(".github"):
                        continue
                    try:
                        out[rel] = open(f, encoding="utf-8", errors="ignore").read()
                    except OSError:
                        pass
                self._cache["paginas"] = out
            return self._cache["paginas"]

    def url_de(self, rel):
        site = self.p["SITE"]
        if rel == "index.html":
            return site + "/"
        if rel.endswith("/index.html"):
            return site + "/" + rel[:-len("index.html")]
        return site + "/" + rel

    def existe(self, rel):
        return os.path.exists(self.ruta(rel))

    # ---- salidas ----
    def estado(self, id, datos):
        d = dict(datos)
        d["motor"] = id
        d["fecha"] = HOY
        d["firma"] = "— %s, %s" % (self.p["EQUIPO_FIRMA"], self.p["ROL_DE"].get(id, ""))
        os.makedirs(self.ruta("estado"), exist_ok=True)
        with open(self.ruta("estado", id + ".json"), "w", encoding="utf-8") as f:
            f.write(limpiar(json.dumps(d, ensure_ascii=False, indent=1)) + "\n")

    def propuesta(self, id, titulo, cuerpo, tipo="propuesta"):
        """Texto listo para usar. Nunca se publica solo: el dueño o la Dirección lo aprueba."""
        os.makedirs(self.ruta("propuestas"), exist_ok=True)
        rel = "propuestas/%s.md" % id
        enc = ("# %s\n\n> %s · %s · generado el %s\n> Estado: PROPUESTA (no se publica ni se envía sola; precios, pagos, correos a clientes y redes públicas "
               "pasan siempre por aprobación).\n\n" % (titulo, tipo, self.p["EQUIPO_FIRMA"], HOY))
        with open(self.ruta(rel), "w", encoding="utf-8") as f:
            f.write(limpiar(enc + cuerpo.strip() + "\n"))
        self.propuestas.append(rel)
        return rel

    def aplicar(self, rel, contenido):
        """Cambio en la web viva (páginas nuevas, datos que lee el generador). Solo escribe si cambió."""
        ruta = self.ruta(rel)
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        antes = self.leer(rel, None)
        if antes == contenido:
            return False
        with open(ruta, "w", encoding="utf-8") as f:
            f.write(contenido)
        self.aplicados.append(rel)
        with self._lock:
            self._cache.pop("paginas", None)
        return True

    # ---- IA gratuita (Gemini → Groq → OpenRouter → Cloudflare); degrada sin romper ----
    def ia(self, prompt, system="", max_tokens=1500, json_mode=False):
        """Devuelve texto o None. Nunca lanza error."""
        with self._lock:
            if self._ia_llamadas >= self.ia_max:
                return None
            self._ia_llamadas += 1
        sistema = (system or "") + " " + self.p["REGLAS_IA"]
        claves = [k for k in ("GEMINI_API_KEY", "GEMINI_API_KEY_2", "GEMINI_API_KEY_3", "GROQ_API_KEY", "OPENROUTER_API_KEY", "CLOUDFLARE_API_TOKEN") if env(k)]
        self.ia_proveedor["claves_disponibles"] = len(claves)
        for fn in (self._gemini, self._groq, self._openrouter, self._cloudflare):
            try:
                t = fn(prompt, sistema, max_tokens)
            except Exception as e:  # noqa: BLE001
                self.ia_proveedor["error_" + fn.__name__] = limpiar(str(e))[:80]
                t = None
            if t and len(t.strip()) > 20:
                self.ia_proveedor[fn.__name__] = self.ia_proveedor.get(fn.__name__, 0) + 1
                return t.strip()
        return None

    def _post(self, url, body, headers, timeout=40):
        req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                     headers=dict({"Content-Type": "application/json", "User-Agent": UA}, **headers))
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode())

    def _gemini(self, prompt, sistema, mt):
        for k in ("GEMINI_API_KEY", "GEMINI_API_KEY_2", "GEMINI_API_KEY_3"):
            key = env(k)
            if not key:
                continue
            for modelo in ("gemini-flash-latest", "gemini-flash-lite-latest"):
                try:
                    r = self._post("https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent?key=%s" % (modelo, key),
                                   {"systemInstruction": {"parts": [{"text": sistema}]}, "contents": [{"parts": [{"text": prompt}]}],
                                    "generationConfig": {"maxOutputTokens": mt, "temperature": 0.6}}, {})
                    return r["candidates"][0]["content"]["parts"][0]["text"]
                except urllib.error.HTTPError as e:
                    self.ia_proveedor["gemini_http_" + str(e.code)] = self.ia_proveedor.get("gemini_http_" + str(e.code), 0) + 1
                    if e.code in (429, 403):
                        break  # esa clave sin cupo: probar la siguiente
                except Exception as e:  # noqa: BLE001
                    self.ia_proveedor["gemini_error"] = limpiar(str(e))[:60]
                    continue
        return None

    def _openai_like(self, url, key, modelo, prompt, sistema, mt, extra=None):
        r = self._post(url, {"model": modelo, "max_tokens": mt, "temperature": 0.6,
                             "messages": [{"role": "system", "content": sistema}, {"role": "user", "content": prompt}]},
                       dict({"Authorization": "Bearer " + key}, **(extra or {})))
        return r["choices"][0]["message"]["content"]

    def _groq(self, prompt, sistema, mt):
        if not env("GROQ_API_KEY"):
            return None
        return self._openai_like("https://api.groq.com/openai/v1/chat/completions", env("GROQ_API_KEY"), "openai/gpt-oss-120b", prompt, sistema, mt)

    def _openrouter(self, prompt, sistema, mt):
        if not env("OPENROUTER_API_KEY"):
            return None
        return self._openai_like("https://openrouter.ai/api/v1/chat/completions", env("OPENROUTER_API_KEY"),
                                 "meta-llama/llama-3.3-70b-instruct:free", prompt, sistema, mt)

    def _cloudflare(self, prompt, sistema, mt):
        acc, tok = env("CLOUDFLARE_ACCOUNT_ID"), env("CLOUDFLARE_API_TOKEN")
        if not (acc and tok):
            return None
        r = self._post("https://api.cloudflare.com/client/v4/accounts/%s/ai/run/@cf/meta/llama-3.1-8b-instruct" % acc,
                       {"messages": [{"role": "system", "content": sistema}, {"role": "user", "content": prompt}], "max_tokens": mt},
                       {"Authorization": "Bearer " + tok})
        return (r.get("result") or {}).get("response")

    def borrador(self, prompt, plantilla, system="", max_tokens=1500):
        """Texto de la IA si pasa el filtro de promesas de dinero; si no, la plantilla (siempre válida)."""
        t = self.ia(prompt, system, max_tokens)
        if t and claims_ok(t)[0]:
            return t, "ia"
        return plantilla, "plantilla"

    # ---- red (solo lectura, tiempo corto) ----
    def get(self, url, timeout=15):
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", "ignore")

    def github(self, ruta):
        tok = env("GITHUB_TOKEN")
        if not tok:
            return None
        req = urllib.request.Request("https://api.github.com/" + ruta,
                                     headers={"Authorization": "Bearer " + tok, "Accept": "application/vnd.github+json", "User-Agent": UA})
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read().decode())


# ---- filtros de calidad y de cumplimiento (promesas de dinero, datos personales) ----
PROHIBIDO = [
    r"garantizad[oa]s?\b", r"\bguarantee[sd]?\b", r"sin riesgo", r"risk[- ]free", r"hazte rico", r"get rich", r"dinero f[aá]cil", r"easy money",
    r"ingresos? pasivos? de", r"passive income of", r"ganar[áa]s? \$?\d", r"you(?:'ll| will) (?:earn|make) \$?\d", r"duplica(?:r|rás)? tu (?:dinero|capital)",
    r"double your (?:money|capital)", r"\b\d{2,}\s?% (?:mensual|al mes|monthly|a month)", r"te har[áa] millonario", r"make you (?:a )?millionaire",
    r"rentabilidad asegurada", r"assured returns?", r"100 ?% seguro", r"nunca pierdas", r"never lose",
]
PROHIBIDO_RE = re.compile("|".join(PROHIBIDO), re.I)


NEGACION_RE = re.compile(r"(?:\bno\b|\bnot\b|n't|\bnever\b|\bnunca\b|\bni\b|\bsin\b|\bwithout\b|\bnor\b|\bnada\b|\bnadie\b|\bavoid\b|\bevita\w*|\bcuidado\b|\bbeware\b|\bpromis\w+\b|\bpromet\w+\b|\bdesconf\w+|\bwary\b|\bpuedes? ?desconfiar|\bpuede\w*\b|\bcan\b|\bcannot\b|\bnobody\b|\bnothing\b)", re.I)


def claims_ok(txt):
    """(True, []) si no hay promesas de ganancias ni garantías; si no, la lista de lo que falló.
    Se ignoran las frases negadas («no está garantizado», «not guaranteed», «sin atajos ni dinero fácil»)."""
    txt = txt or ""
    malos = set()
    for m in PROHIBIDO_RE.finditer(txt):
        antes = txt[max(0, m.start() - 70):m.start()]
        if NEGACION_RE.search(antes):
            continue
        ini = max(txt.rfind(".", 0, m.start()), txt.rfind(">", 0, m.start()), txt.rfind("\n", 0, m.start()))
        fin = [i for i in (txt.find("?", m.end()), txt.find(".", m.end())) if i != -1]
        if txt[ini + 1:m.start()].count("¿") or (fin and txt[min(fin)] == "?"):
            continue  # es una pregunta («¿Están garantizados los dividendos?»), no una promesa
        malos.add(m.group(0).lower())
    return (not malos, sorted(malos))


PII_RE = re.compile(r"[\w.+-]+@(?:gmail|hotmail|outlook|yahoo|icloud)\.[a-z]{2,}|\b(?:sk|rk|pk)_(?:live|test)_[A-Za-z0-9]{12,}|AIza[0-9A-Za-z_-]{30,}|ghp_[A-Za-z0-9]{30,}|\b\d{9}:[A-Za-z0-9_-]{30,}", re.I)


def texto_plano(h):
    h = re.sub(r"(?is)<(script|style).*?</\1>", " ", h or "")
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h))).strip()


def esc(x):
    return html.escape(str(x if x is not None else ""), quote=True)


def slug(t):
    t = (t or "").lower()
    for a, b in (("á", "a"), ("é", "e"), ("í", "i"), ("ó", "o"), ("ú", "u"), ("ñ", "n"), ("ü", "u")):
        t = t.replace(a, b)
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")


def titulo_de(h):
    m = re.search(r"(?is)<title[^>]*>(.*?)</title>", h or "")
    return html.unescape(m.group(1)).strip() if m else ""


def meta_desc(h):
    m = re.search(r'(?is)<meta[^>]+name=["\']description["\'][^>]+content=["\'](.*?)["\']', h or "")
    return html.unescape(m.group(1)).strip() if m else ""


def rotar(lista, n, salto=None):
    """Elige n elementos distintos que van cambiando cada día (rotación sin azar)."""
    if not lista:
        return []
    dia = AHORA.timetuple().tm_yday + (salto or 0)
    return [lista[(dia * n + i) % len(lista)] for i in range(min(n, len(lista)))]


def _catalogo(self):
    d = self.json("data/catalog.json", {}) or {}
    return d.get("products", []) if isinstance(d, dict) else []


Ctx.catalogo = _catalogo
