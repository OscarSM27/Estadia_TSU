from __future__ import annotations

from datetime import date, timedelta

CATEGORIAS: dict[str, dict] = {
    "manuales": {"nombre": "Manuales", "retencion_anios": None, "obligatorios": []},
    "procedimientos": {"nombre": "Procedimientos", "retencion_anios": None, "obligatorios": []},
    "facturas": {"nombre": "Facturas", "retencion_anios": 5, "obligatorios": ["contraparte", "fecha_documento"]},
    "garantias": {"nombre": "Garantías", "retencion_anios": None, "obligatorios": ["producto", "fecha_vencimiento"]},
    "licencias": {"nombre": "Licencias", "retencion_anios": None, "obligatorios": ["software", "fecha_vencimiento"]},
    "pedidos": {"nombre": "Pedidos", "retencion_anios": 2, "obligatorios": []},
}


def _fecha_iso(valor: str) -> date:
    try:
        return date.fromisoformat(str(valor))
    except ValueError as exc:
        raise ValueError(f"Fecha inválida '{valor}' (usa AAAA-MM-DD)") from exc


def validar(categoria: str, metadatos: dict) -> None:
    if categoria not in CATEGORIAS:
        raise ValueError(f"Categoría desconocida: {categoria}. Válidas: {', '.join(CATEGORIAS)}")
    faltan = [m for m in CATEGORIAS[categoria]["obligatorios"] if not metadatos.get(m)]
    if faltan:
        raise ValueError(f"Faltan metadatos obligatorios para '{categoria}': {', '.join(faltan)}")
    for campo in ("fecha_documento", "fecha_vencimiento"):
        if metadatos.get(campo):
            _fecha_iso(metadatos[campo])


def calcular_vencimiento(categoria: str, metadatos: dict, hoy: date | None = None) -> date | None:
    if metadatos.get("fecha_vencimiento"):
        return _fecha_iso(metadatos["fecha_vencimiento"])
    anios = CATEGORIAS[categoria]["retencion_anios"]
    if anios:
        return (hoy or date.today()) + timedelta(days=365 * anios)
    return None