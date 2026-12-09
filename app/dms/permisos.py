from __future__ import annotations

PERMISOS: dict[str, set[str]] = {
    "admin": {"cargar", "buscar", "descargar", "archivar", "auditoria"},
    "operador": {"cargar", "buscar", "descargar"},
    "lector": {"buscar", "descargar"},
}


class NoAutenticado(Exception):
    pass


class SinPermiso(Exception):
    pass


def autorizar(clave: str, permiso: str, claves: dict[str, str]) -> str:
    rol = claves.get(clave or "")
    if not rol:
        raise NoAutenticado("API key inválida")
    if permiso not in PERMISOS.get(rol, set()):
        raise SinPermiso(f"El rol '{rol}' no tiene permiso para '{permiso}'")
    return f"{rol}:{clave[:4]}***"