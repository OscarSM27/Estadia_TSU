import os
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


def _e(clave: str, defecto: str = "") -> str:
    return os.environ.get(clave, defecto)


POSTGRES_DSN = _e("POSTGRES_DSN", "postgresql://dms:dms_pass@localhost:5432/dms")
STORAGE_DIR = Path(_e("STORAGE_DIR", "almacen"))
ES_URL = _e("ES_URL", "http://localhost:9200")

CATALOGO_CSV = _e("CATALOGO_CSV")
CATALOGO_COL_CLAVE = _e("CATALOGO_COL_CLAVE")
CATALOGO_COL_DESCR = _e("CATALOGO_COL_DESCR")
CATALOGO_COL_EXIST = _e("CATALOGO_COL_EXIST")
FIREBIRD_ODBC = _e("FIREBIRD_ODBC")
CATALOGO_SQL = _e(
    "CATALOGO_SQL",
    "SELECT FIRST {limite} PRODUCTO, DESCRIPCIO, EXISTENCIA FROM CATINVEN",
)

WATCH_DIR = Path(_e("WATCH_DIR", "entrada"))
SALIDA_DIR = Path(_e("SALIDA_DIR", "salida"))
UMBRAL_OK = float(_e("UMBRAL_OK", "85"))
UMBRAL_REVISION = float(_e("UMBRAL_REVISION", "60"))


def api_keys() -> dict[str, str]:
    pares = [p.split(":", 1) for p in _e("API_KEYS").split(",") if ":" in p]
    return {k.strip(): r.strip() for k, r in pares}