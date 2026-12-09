from __future__ import annotations

import csv
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from app.pipeline.matcher import clasificar


@dataclass
class Registro:
    imagen: str
    linea: int
    texto: str
    cantidad: float
    top: list[tuple[str, str, float]]
    conf_ocr: float = 1.0
    correcto: bool | None = None
    cantidad_ok: bool | None = None


def _num(valor: str) -> float:
    return float(str(valor).strip().replace(",", "."))


def cargar_verdad(ruta: Path) -> dict[str, list[tuple[str, float]]]:
    texto = Path(ruta).read_text(encoding="utf-8-sig")
    dialecto = csv.Sniffer().sniff(texto.splitlines()[0], delimiters=",;\t")
    verdad: dict[str, list[tuple[str, float]]] = defaultdict(list)
    for fila in csv.DictReader(texto.splitlines(), dialect=dialecto):
        fila = {k.strip().lower(): (v or "").strip() for k, v in fila.items() if k}
        nombre = Path(fila["imagen"]).name
        verdad[nombre].append((fila["clave"], _num(fila["cantidad"]) if fila.get("cantidad") else 1.0))
    return dict(verdad)


def _buscar_verdad(verdad: dict, nombre: str):
    if nombre in verdad:
        return verdad[nombre]
    stem = Path(nombre).stem.lower()
    for k, v in verdad.items():
        if Path(k).stem.lower() == stem:
            return v
    return None


def evaluar_imagen(nombre: str, items, matcher, verdad_img, conf_ocr: float = 1.0) -> list[Registro]:
    registros = []
    for n, it in enumerate(items, 1):
        rk = matcher.ranking(it.descripcion)[:3]
        top = [(p.clave, p.descripcion, float(s)) for p, s in rk]
        registros.append(Registro(nombre, n, it.texto_original, it.cantidad, top, conf_ocr))
    if verdad_img is not None:
        restantes: dict[str, list[float]] = defaultdict(list)
        for clave, cant in verdad_img:
            restantes[clave].append(cant)
        for r in sorted(registros, key=lambda r: r.top[0][2] if r.top else -1, reverse=True):
            clave = r.top[0][0] if r.top else None
            if clave and restantes.get(clave):
                r.correcto = True
                cants = restantes[clave]
                r.cantidad_ok = r.cantidad in cants
                cants.remove(r.cantidad if r.cantidad_ok else cants[0])
            else:
                r.correcto = False
                r.cantidad_ok = False
    return registros


def estado_de(r: Registro, umbral_ok: float, umbral_revision: float) -> str:
    return clasificar(r.top, umbral_ok, umbral_revision)[0]


def resumen(registros: list[Registro], n_verdad: int | None, umbral_ok: float, umbral_revision: float) -> dict:
    estados = [estado_de(r, umbral_ok, umbral_revision) for r in registros]
    n = len(registros)
    ok = [r for r, e in zip(registros, estados) if e == "OK"]
    rev = sum(1 for e in estados if e == "REVISAR")
    sin = sum(1 for e in estados if e == "SIN_COINCIDENCIA")
    res = {"lineas_detectadas": n, "ok": len(ok), "revisar": rev, "sin_coincidencia": sin,
           "pct_ok": 100 * len(ok) / n if n else 0.0, "pct_revisar": 100 * rev / n if n else 0.0,
           "pct_sin": 100 * sin / n if n else 0.0}
    if n_verdad is not None:
        asignadas_bien = sum(1 for r, e in zip(registros, estados) if r.correcto and e != "SIN_COINCIDENCIA")
        ok_bien = sum(1 for r in ok if r.correcto)
        res.update({
            "lineas_referencia": n_verdad,
            "recall_clave": 100 * asignadas_bien / n_verdad if n_verdad else 0.0,
            "recall_ok": 100 * ok_bien / n_verdad if n_verdad else 0.0,
            "precision_ok": 100 * ok_bien / len(ok) if ok else 100.0,
            "errores_ok": len(ok) - ok_bien,
            "cantidad_correcta": 100 * sum(1 for r in registros if r.correcto and r.cantidad_ok) /
                                 max(1, sum(1 for r in registros if r.correcto)),
        })
    return res


def barrido(registros, n_verdad, oks=range(60, 100, 5), revs=range(30, 75, 10)) -> list[dict]:
    filas = []
    for o in oks:
        for rv in revs:
            if rv > o:
                continue
            f = resumen(registros, n_verdad, o, rv)
            f.update({"umbral_ok": o, "umbral_revision": rv})
            filas.append(f)
    return filas


def recomendar(filas: list[dict], objetivo_precision: float = 98.0) -> dict | None:
    validas = [f for f in filas if f.get("ok", 0) > 0 and f.get("precision_ok", 0) >= objetivo_precision]
    if not validas:
        return None
    return max(validas, key=lambda f: (f["recall_ok"], -f["errores_ok"], f["umbral_revision"]))


def percentil(valores: list[float], p: float) -> float:
    if not valores:
        return 0.0
    v = sorted(valores)
    k = (len(v) - 1) * p / 100
    f = int(k)
    return v[f] + (v[min(f + 1, len(v) - 1)] - v[f]) * (k - f)