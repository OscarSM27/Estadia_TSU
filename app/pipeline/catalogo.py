from __future__ import annotations

import csv
import re
import unicodedata
from pathlib import Path

from app import config
from app.pipeline.matcher import Producto, normalizar

NOMBRES_CLAVE = ("CVE_ART", "CVE_ARTICULO", "CVEART", "CLAVE", "CVE_PROD", "CODIGO", "CVE", "SKU", "NUMART", "PRODUCTO")
NOMBRES_DESCR = ("DESCR", "DESCRIPCION", "DESCRIP", "NOMBRE", "ARTICULO", "DESC", "PRODUCTO")
NOMBRES_EXIST = ("EXIST", "EXISTENCIA", "EXISTENCIAS", "STOCK", "CANTIDAD")
_NO_PREFIJO = ("SAT", "CATEG", "ALTER", "UNID")


def _limpia(nombre: str) -> str:
    t = unicodedata.normalize("NFKD", str(nombre)).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", "_", t.strip().upper())


def _buscar(nombres_limpios: dict[str, str], candidatos: tuple[str, ...], excluir: tuple = ()) -> str | None:
    disponibles = {l: o for l, o in nombres_limpios.items() if o not in excluir}
    for c in candidatos:
        if c in disponibles:
            return disponibles[c]
    for c in candidatos:
        if len(c) < 5:
            continue
        for limpio, original in disponibles.items():
            if limpio.startswith(c) and not any(x in limpio for x in _NO_PREFIJO):
                return original
    return None


def detectar_columnas(nombres: list[str], forzadas: tuple[str, str, str] = ("", "", "")) -> tuple[str | None, str | None, str | None]:
    mapa = {_limpia(n): n for n in nombres}
    f_clave, f_descr, f_exist = forzadas
    clave = (mapa.get(_limpia(f_clave)) if f_clave else None) or _buscar(mapa, NOMBRES_CLAVE)
    descr = (mapa.get(_limpia(f_descr)) if f_descr else None) or _buscar(mapa, NOMBRES_DESCR, (clave,))
    exist = (mapa.get(_limpia(f_exist)) if f_exist else None) or _buscar(mapa, NOMBRES_EXIST, (clave, descr))
    return clave, descr, exist


def puntuar_tablas(columnas_por_tabla: dict[str, list[str]]) -> list[dict]:
    candidatas = []
    for tabla, columnas in columnas_por_tabla.items():
        clave, descr, exist = detectar_columnas(columnas)
        if not (clave and descr):
            continue
        puntos = 2 + (1 if exist else 0)
        nombre = _limpia(tabla)
        if any(p in nombre for p in ("INVE", "ARTIC", "PROD", "CATINV", "CAT")):
            puntos += 1
        if any(p in nombre for p in ("TMP", "TEMP", "HIST", "COMPRA", "VENTA", "MOV")):
            puntos -= 2
        candidatas.append({"tabla": tabla, "clave": clave, "descr": descr, "exist": exist, "puntos": puntos})
    return sorted(candidatas, key=lambda c: -c["puntos"])


def _num(valor) -> float | None:
    try:
        t = str(valor).strip().replace("$", "").replace(" ", "")
        if t == "":
            return None
        if "," in t and "." in t:
            if t.rfind(",") > t.rfind("."):
                t = t.replace(".", "").replace(",", ".")
            else:
                t = t.replace(",", "")
        else:
            t = t.replace(",", ".")
        return float(t)
    except ValueError:
        return None


class CatalogoCSV:

    def __init__(self, ruta: str | Path | None = None):
        self.ruta = Path(ruta or config.CATALOGO_CSV)
        self._productos: list[Producto] | None = None
        self._normalizadas: list[str] = []
        self.columnas: tuple[str | None, str | None, str | None] = (None, None, None)

    @staticmethod
    def _leer_texto(ruta: Path) -> str:
        crudo = ruta.read_bytes()
        for enc in ("utf-8-sig", "cp1252", "latin-1"):
            try:
                return crudo.decode(enc)
            except UnicodeDecodeError:
                continue
        return crudo.decode("utf-8", errors="replace")

    def _cargar(self) -> list[Producto]:
        if self._productos is not None:
            return self._productos
        if not self.ruta.exists():
            raise FileNotFoundError(f"No existe el archivo del catálogo: {self.ruta}. Revisa CATALOGO_CSV en .env")
        texto = self._leer_texto(self.ruta)
        primera = texto.splitlines()[0] if texto.strip() else ""
        try:
            dialecto = csv.Sniffer().sniff(primera, delimiters=",;\t|")
        except csv.Error:
            dialecto = csv.excel
        lector = csv.DictReader(texto.splitlines(), dialect=dialecto)
        campos = [c for c in (lector.fieldnames or []) if c]
        c_clave, c_descr, c_exist = detectar_columnas(
            campos, (config.CATALOGO_COL_CLAVE, config.CATALOGO_COL_DESCR, config.CATALOGO_COL_EXIST))
        self.columnas = (c_clave, c_descr, c_exist)
        if not (c_clave and c_descr):
            raise ValueError(
                f"No se reconocieron las columnas de clave y descripción en {self.ruta.name}. Columnas encontradas: "
                f"{', '.join(campos)}. Indica cuáles son en .env con CATALOGO_COL_CLAVE y CATALOGO_COL_DESCR "
                "(y CATALOGO_COL_EXIST para la existencia).")
        vistos, productos = set(), []
        for fila in lector:
            clave, descr = (fila.get(c_clave) or "").strip(), (fila.get(c_descr) or "").strip()
            if not clave or not descr or clave in vistos:
                continue
            vistos.add(clave)
            productos.append(Producto(clave, descr, _num(fila.get(c_exist)) if c_exist else None))
        if not productos:
            raise ValueError(f"El catálogo {self.ruta.name} no tiene productos utilizables")
        self._productos = productos
        self._normalizadas = [normalizar(p.descripcion) for p in productos]
        return productos

    def __len__(self) -> int:
        return len(self._cargar())

    def candidatos(self, texto: str, limite: int = 50) -> list[Producto]:
        productos = self._cargar()
        palabras = sorted({p for p in normalizar(texto).split() if len(p) >= 3}, key=len, reverse=True)[:4]
        if not palabras:
            return productos[:2000]
        aciertos = []
        for prod, norm in zip(productos, self._normalizadas):
            n = sum(1 for p in palabras if p in norm)
            if n:
                aciertos.append((n, prod))
        if not aciertos:
            return productos
        aciertos.sort(key=lambda x: -x[0])
        return [p for _, p in aciertos[: max(limite, 200)]]


def catalogo_desde_config():
    if config.CATALOGO_CSV:
        return CatalogoCSV()
    from app.pipeline.matcher import CatalogoFirebird
    return CatalogoFirebird()


def describir(catalogo) -> str:
    return {"CatalogoCSV": f"archivo CSV ({getattr(catalogo, 'ruta', '')})", "CatalogoFirebird": "Aspel/Firebird (solo lectura)",
            "CatalogoMemoria": "ejemplo (--demo)"}.get(type(catalogo).__name__, type(catalogo).__name__)