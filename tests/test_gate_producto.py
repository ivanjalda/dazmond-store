"""Pruebas SIN red ni claves del filtro de producto de DAZMOND. Uso: python -m pytest -q tests/test_gate_producto.py"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import diseno_reglas as dr  # noqa: E402
import dz_common  # noqa: E402
import gate_producto as gate  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

BUENA = {"realista": True, "plano": False, "caja": False, "logo": "correcto", "marca_ajena": False, "completa": True}


def prod(i, nombre="Camiseta Diamante DAZMOND", precio=39.99, cats=None, **extra):
    p = {"id": i, "name_es": nombre, "name_en": nombre, "source_title": nombre, "price_usd": precio, "margin_pct": 22,
         "categories": cats or ["hombre/camisetas"], "display_images": [f"https://x/{i}.jpg"]}
    p.update(extra)
    return p


def mundo(tmp, monkeypatch, juicio):
    dz_common.DATA = str(tmp)
    dz_common.save_json("config.json", {})
    gate._PROV_FALLO.clear()
    monkeypatch.setattr(gate, "_foto_b64", lambda url: url)
    monkeypatch.setattr(gate, "_gemini", lambda b64: juicio(b64))
    monkeypatch.setattr(gate, "_openai_vision", lambda *a, **k: None)


def test_foto_plana_y_sin_juez(tmp_path, monkeypatch):
    mundo(tmp_path, monkeypatch, lambda u: dict(BUENA, realista=False, plano=True))
    v = gate.veredicto(gate.cargar(), prod("a"), [], [5])
    assert v["estado"] == "rechazado" and "dibujo" in " ".join(v["motivos"])
    mundo(tmp_path / "b", monkeypatch, lambda u: None)
    (tmp_path / "b").mkdir(exist_ok=True)
    v = gate.veredicto(gate.cargar(), prod("b"), [], [5])
    assert v["estado"] == "sin_verificar"           # sin juez NO se propone (antes salía tras 4 intentos)


def test_caja_logo_marca_de_agua(tmp_path, monkeypatch):
    for k, j in {"caja": dict(BUENA, caja=True), "peq": dict(BUENA, logo="pequeno"), "enorme": dict(BUENA, logo="enorme"),
                 "marca": dict(BUENA, marca_ajena=True)}.items():
        mundo(tmp_path / k, monkeypatch, lambda u, j=j: j)
        (tmp_path / k).mkdir(exist_ok=True)
        assert gate.veredicto(gate.cargar(), prod("x" + k), [], [5])["estado"] == "rechazado", k
    mundo(tmp_path / "ok", monkeypatch, lambda u: BUENA)
    (tmp_path / "ok").mkdir(exist_ok=True)
    assert gate.veredicto(gate.cargar(), prod("okp"), [], [5])["estado"] == "ok"


def test_precio_en_banda_y_aviso_en_catalogo(tmp_path, monkeypatch):
    mundo(tmp_path, monkeypatch, lambda u: BUENA)
    assert gate.precio_check(prod("a", precio=39.99))[0]
    assert not gate.precio_check(prod("b", "Camiseta Diamante DAZMOND", 189.0))[0]
    caro = prod("c", "Camiseta Diamante DAZMOND", 189.0)
    ocultos = []
    res = gate.revisar_catalogo([caro], lambda p, w: ocultos.append(p["id"]), presupuesto=[5])
    assert not ocultos and res["fuera_de_banda"] == 1        # en el catálogo el precio solo se avisa
    v = gate.veredicto(gate.cargar(), prod("d", "Camiseta Diamante DAZMOND", 189.0, display_images=["https://x/d.jpg"]), [], [5])
    assert v["estado"] == "rechazado"                         # una propuesta fuera de banda no se ofrece


def test_aislamiento_de_marca():
    assert not gate.genero_logo_check(prod("a", "Camiseta Tiger Gold Immortal Warrior"))[0]
    assert not gate.genero_logo_check(prod("b", "Gorra DPF Emblem"))[0]
    assert gate.genero_logo_check(prod("c", "Camiseta Diamante DAZMOND Imperial"))[0]


def test_diseno_con_caja_se_limpia_y_transparente_vale():
    im = Image.new("RGBA", (2000, 2400), (10, 10, 10, 255))
    ImageDraw.Draw(im).rectangle((300, 800, 1700, 1500), fill=(255, 255, 255, 255))
    assert not dr.validar_png(im)[0]
    limpio, cambios = dr.limpiar_png(im)
    assert "fondo liso quitado" in cambios and limpio.getpixel((3, 3))[3] == 0
    texto = Image.new("RGBA", (2000, 2400), (0, 0, 0, 0))
    d = ImageDraw.Draw(texto)
    for i in range(5):
        d.rectangle((300, 500 + i * 220, 300 + 300 + 250 * (i % 3), 570 + i * 220), fill=(197, 160, 89, 255))
    assert dr.validar_png(dr.limpiar_png(texto)[0])[0]
    assert dr.sin_marcas_ajenas("diamante.png") and not dr.sin_marcas_ajenas("canva-logo.png")


def test_interruptor_juez(monkeypatch):
    import gate_producto as g
    llamadas = []
    monkeypatch.setattr(g, "_foto_b64", lambda u: llamadas.append(u) or "x")
    monkeypatch.setattr(g, "_gemini", lambda b: None)
    monkeypatch.setattr(g, "_openai_vision", lambda *a, **k: None)
    g._FALLOS_SEGUIDOS[0] = 0
    for i in range(6):
        assert g.juzgar_foto(f"http://x/{i}.jpg", {}, [100]) is None
    assert len(llamadas) == 3
    g._FALLOS_SEGUIDOS[0] = 0
