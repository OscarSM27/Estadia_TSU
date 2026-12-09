from __future__ import annotations

import re
from dataclasses import dataclass

UNIDADES = r"(?:cajas?|cjas?|pzas?|pz|piezas?|paquetes?|pqtes?|pqt|bolsas?|bultos?|kgs?|docenas?|dz|display|bot|botellas?|sixpack|six)"
TAMANOS = r"(?:ml|mls|g|gr|grs|lt|lts|l|oz|cc)"

RUIDO = re.compile(
    r"^(?:hola|buen[oa]s?(?:\s+(?:dias|tardes|noches))?|gracias|pedido|favor|por favor|ok|saludos|"
    r"\d{1,2}[:.]\d{2}(?:\s*[ap]\.?\s*m\.?)?|\d{1,2}/\d{1,2}(?:/\d{2,4})?)\W*$",
    re.IGNORECASE,
)


@dataclass
class ItemPedido:
    texto_original: str
    cantidad: float
    unidad: str | None
    descripcion: str
    cantidad_inferida: bool
    confianza_ocr: float = 1.0


def _num(s: str) -> float:
    return float(s.replace(",", "."))


def limpiar(texto: str) -> str:
    t = re.sub(r"^[\s\-–•*·.>)\]]+", "", texto.strip())
    return re.sub(r"\s+", " ", t)


def parsear_linea(texto: str, confianza: float = 1.0) -> ItemPedido | None:
    t = limpiar(texto)
    if len(t) < 3 or RUIDO.match(t) or not re.search(r"[A-Za-zÁÉÍÓÚáéíóúÑñ]{2}", t):
        return None

    m = re.match(rf"^(\d+(?:[.,]\d+)?)(?![\d.,])(?!\s*{TAMANOS}\b)\s*({UNIDADES}\b)?\s*(?:de\s+)?(.+)$", t, re.IGNORECASE)
    if m and re.search(r"[A-Za-zÁÉÍÓÚáéíóúÑñ]", m.group(3)):
        return ItemPedido(texto, _num(m.group(1)), (m.group(2) or "").lower() or None, m.group(3).strip(), False, confianza)

    m = re.match(r"^(.+?)\s*[xX*]\s*(\d+(?:[.,]\d+)?)$", t)
    if m:
        return ItemPedido(texto, _num(m.group(2)), None, m.group(1).strip(), False, confianza)

    m = re.match(rf"^(.+?)\s+(\d+(?:[.,]\d+)?)\s*({UNIDADES})$", t, re.IGNORECASE)
    if m:
        return ItemPedido(texto, _num(m.group(2)), m.group(3).lower(), m.group(1).strip(), False, confianza)

    return ItemPedido(texto, 1.0, None, t, True, confianza)


def parsear_lineas(lineas) -> list[ItemPedido]:
    items = []
    for l in lineas:
        it = parsear_linea(l.texto, l.confianza)
        if it:
            items.append(it)
    return items