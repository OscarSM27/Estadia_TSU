from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path

from app import config


def decodificar_error_servidor(exc: UnicodeDecodeError) -> str:
    datos = exc.object if isinstance(exc.object, (bytes, bytearray)) else b""
    return bytes(datos).decode("cp1252", errors="replace").strip()


class Database:
    def __init__(self, dsn: str | None = None):
        self.dsn = dsn or config.POSTGRES_DSN

    def cursor(self):
        return self._cursor()

    @contextmanager
    def _cursor(self):
        import psycopg2
        from psycopg2.extras import RealDictCursor

        try:
            conn = psycopg2.connect(self.dsn, cursor_factory=RealDictCursor, client_encoding="utf8")
        except UnicodeDecodeError as exc:
            raise RuntimeError(f"PostgreSQL rechazó la conexión: {decodificar_error_servidor(exc)}") from None
        try:
            with conn.cursor() as cur:
                yield cur
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def uno(self, sql: str, params=()) -> dict | None:
        with self._cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchone() if cur.description else None

    def todos(self, sql: str, params=()) -> list[dict]:
        with self._cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchall() if cur.description else []

    def ejecutar(self, sql: str, params=()) -> None:
        with self._cursor() as cur:
            cur.execute(sql, params)

    def aplicar_esquema(self) -> None:
        ruta = Path(__file__).resolve().parents[2] / "sql" / "schema.sql"
        self.ejecutar(ruta.read_text(encoding="utf-8"))