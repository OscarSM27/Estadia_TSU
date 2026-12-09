from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path

_lector = None


@dataclass
class LineaOCR:
    texto: str
    confianza: float


def _configurar_ssl_certificados() -> None:
    if not os.environ.get("SSL_CERT_FILE"):
        try:
            import certifi

            os.environ["SSL_CERT_FILE"] = certifi.where()
        except ImportError:
            pass


def _get_lector():
    global _lector
    if _lector is None:
        _configurar_ssl_certificados()
        import easyocr

        _lector = easyocr.Reader(["es"], gpu=False)
    return _lector


def preprocesar(ruta: Path):
    import cv2
    import numpy as np

    img = cv2.imdecode(np.fromfile(str(ruta), dtype=np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError(f"No se pudo leer la imagen: {ruta}")
    gris = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    if max(gris.shape) < 1200:
        gris = cv2.resize(gris, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    gris = cv2.GaussianBlur(gris, (3, 3), 0)
    return cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gris)


def agrupar_lineas(resultados, tolerancia: float = 0.6) -> list[LineaOCR]:
    items = []
    for bbox, texto, conf in resultados:
        ys = [p[1] for p in bbox]
        xs = [p[0] for p in bbox]
        items.append({"yc": sum(ys) / len(ys), "h": max(ys) - min(ys), "x": min(xs), "t": texto, "c": float(conf)})
    items.sort(key=lambda i: i["yc"])

    lineas: list[list[dict]] = []
    for it in items:
        if lineas:
            ref = lineas[-1]
            yc_ref = sum(i["yc"] for i in ref) / len(ref)
            h_ref = max(i["h"] for i in ref + [it])
            if abs(it["yc"] - yc_ref) <= tolerancia * h_ref:
                ref.append(it)
                continue
        lineas.append([it])

    salida = []
    for linea in lineas:
        linea.sort(key=lambda i: i["x"])
        texto = " ".join(i["t"].strip() for i in linea if i["t"].strip())
        if texto:
            salida.append(LineaOCR(texto, sum(i["c"] for i in linea) / len(linea)))
    return salida


def extraer_lineas(ruta) -> list[LineaOCR]:
    ruta = Path(ruta)
    return agrupar_lineas(_get_lector().readtext(preprocesar(ruta)))