from __future__ import annotations

import re
import time
import unicodedata
from dataclasses import dataclass, field

from app import config

try:
    from rapidfuzz import fuzz

    def _sim(a: str, b: str) -> float:
        return 0.55 * fuzz.token_set_ratio(a, b) + 0.45 * fuzz.token_sort_ratio(a, b)
except ImportError:
    from difflib import SequenceMatcher

    def _sim(a: str, b: str) -> float:
        ta, tb = set(a.split()), set(b.split())
        jaccard = len(ta & tb) / max(1, len(ta | tb))
        return 100 * max(SequenceMatcher(None, a, b).ratio(), jaccard)


@dataclass
class Producto:
    clave: str
    descripcion: str
    existencia: float | None = None


@dataclass
class Coincidencia:
    producto: Producto | None
    score: float
    estado: str
    alternativas: list[tuple[Producto, float]] = field(default_factory=list)


def normalizar(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", t.lower())).strip()


def clasificar(ranking, umbral_ok: float, umbral_revision: float):
    if not ranking:
        return "SIN_COINCIDENCIA", None, 0.0
    mejor, score = ranking[0][0], ranking[0][-1]
    segundo = ranking[1][-1] if len(ranking) > 1 else 0.0
    if score >= umbral_ok and (score - segundo >= 3 or score >= 99):
        return "OK", mejor, score
    if score >= umbral_revision:
        return "REVISAR", mejor, score
    return "SIN_COINCIDENCIA", None, score


class CatalogoMemoria:

    def __init__(self, productos: list[Producto]):
        self.productos = productos

    def candidatos(self, texto: str, limite: int = 50) -> list[Producto]:
        return self.productos


def columna_descripcion(sql: str) -> str:
    if config.CATALOGO_COL_DESCR:
        return config.CATALOGO_COL_DESCR
    m = re.search(r"select\s+(?:first\s+\S+\s+)?(.*?)\s+from\b", sql, re.I | re.S)
    columnas = [c.strip() for c in m.group(1).split(",")] if m else []
    if len(columnas) >= 2 and columnas[1]:
        return columnas[1].split()[0]
    return "DESCR"


class CatalogoFirebird:

    def __init__(self, cadena_odbc: str | None = None):
        self.cadena = cadena_odbc or config.FIREBIRD_ODBC
        if not self.cadena:
            raise RuntimeError("Define FIREBIRD_ODBC en .env")
        self._cache: tuple[float, list[Producto]] | None = None

    def _consultar(self, sql: str, params=()) -> list[Producto]:
        if not sql.lstrip().upper().startswith("SELECT"):
            raise PermissionError("Solo se permiten consultas SELECT sobre Aspel")
        import pyodbc

        try:
            conn = pyodbc.connect(self.cadena, readonly=True, autocommit=True)
        except pyodbc.Error:
            conn = pyodbc.connect(self.cadena, autocommit=True)
        try:
            cur = conn.cursor()
            cur.execute(sql, params)
            return [Producto(str(c).strip(), str(d).strip(), float(e) if e is not None else None) for c, d, e in cur.fetchall()]
        finally:
            conn.close()

    def candidatos(self, texto: str, limite: int = 50) -> list[Producto]:
        palabras = sorted({p for p in normalizar(texto).split() if len(p) >= 3}, key=len, reverse=True)[:3]
        base = config.CATALOGO_SQL.format(limite=limite)
        if palabras:
            col = columna_descripcion(base)
            cond = " OR ".join(f"UPPER({col}) LIKE ?" for _ in palabras)
            union = " AND " if " WHERE " in base.upper() else " WHERE "
            sql = f"{base}{union}({cond})"
            encontrados = self._consultar(sql, tuple(f"%{p.upper()}%" for p in palabras))
            if encontrados:
                return encontrados
        ahora = time.time()
        if not self._cache or ahora - self._cache[0] > 600:
            self._cache = (ahora, self._consultar(config.CATALOGO_SQL.format(limite=2000)))
        return self._cache[1]


class Matcher:
    def __init__(self, catalogo, umbral_ok: float | None = None, umbral_revision: float | None = None):
        self.catalogo = catalogo
        self.umbral_ok = config.UMBRAL_OK if umbral_ok is None else umbral_ok
        self.umbral_revision = config.UMBRAL_REVISION if umbral_revision is None else umbral_revision

    def ranking(self, descripcion: str) -> list[tuple[Producto, float]]:
        consulta = normalizar(descripcion)
        return sorted(
            ((p, _sim(consulta, normalizar(p.descripcion))) for p in self.catalogo.candidatos(descripcion)),
            key=lambda x: x[1], reverse=True,
        )

    def buscar(self, descripcion: str) -> Coincidencia:
        ranking = self.ranking(descripcion)
        estado, producto, score = clasificar(ranking, self.umbral_ok, self.umbral_revision)
        if estado == "SIN_COINCIDENCIA":
            return Coincidencia(None, score, estado, ranking[:3])
        return Coincidencia(producto, score, estado, ranking[1:4])