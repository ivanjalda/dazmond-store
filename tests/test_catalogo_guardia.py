"""Pruebas SIN red de la guardia del catálogo (scripts/catalogo_guardia.py).
Uso: python tests/test_catalogo_guardia.py   (o python -m pytest -q tests/test_catalogo_guardia.py)"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import catalogo_guardia as g  # noqa: E402


def zap(i, nombre, bp, cats, cg=None, color="Black"):
    return {"id": i, "name_es": nombre, "name_en": nombre, "blueprint_id": bp, "categories": cats,
            "cg": cg or i, "color": color, "price_usd": 79.99}


H, M = ["calzado-hombre/zapatillas-hombre"], ["calzado-mujer/zapatillas"]


def test_tigre_solo_hombre():
    if not g.DPF:
        assert g.aplicar([zap("a", "Immortal Warrior Tiger Sneakers · Black", 1072, H + M)]) == []  # aislamiento
        return
    out = g.aplicar([zap("a", "Immortal Warrior Tiger Sneakers · Black", 1072, H + M)])
    assert out[0]["categories"] == H


def test_conejo_solo_mujer():
    if not g.DPF:
        return
    out = g.aplicar([zap("b", "Tough Bitch Bunny Sneakers · Black", 1219, H + M)])
    assert out[0]["categories"] == M


def test_tigre_en_modelo_de_mujer_fuera():
    if g.DPF:  # 2793 = modelo de mujer: el tigre no puede ir ahí
        assert g.aplicar([zap("c", "Immortal Warrior Iron Never Lies 3 · White", 2793, H)]) == []


def test_emblema_en_modelo_de_mujer_va_a_mujer():
    if g.DPF:
        out = g.aplicar([zap("d", "Lift Heavy 2 Sneakers · White", 2793, H)])
        assert out[0]["categories"] == M


def test_repetidos_mismo_modelo_y_diseno():
    n = "Immortal Warrior Tiger Sneakers" if g.DPF else "Diamond Luxury Sneakers"
    ps = [zap("e1", n + " · Black", 1072, H, cg="X"),
          zap("e2", n + " · White", 1072, H, cg="X", color="White"),
          zap("f1", n + " · Black", 1072, H, cg="Y")]
    out = g.aplicar(ps)
    assert sorted(p["id"] for p in out) == ["e1", "e2"]   # un producto, dos colores
    assert g.problemas(out) == []
    assert any("repetido" in e for e in g.problemas(ps))


def test_comprobacion_detecta_genero_mal():
    if not g.DPF:
        assert g.problemas([zap("h", "Diamond Women's Sneakers · Black", 1, H)])
        return
    errs = g.problemas([zap("h", "Immortal Warrior Tiger Sneakers · Black", 1072, M)])
    assert errs and "mujer" in errs[0]


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_") and callable(f):
            f()
            n += 1
    print(f"OK: {n} pruebas de la guardia del catálogo")
