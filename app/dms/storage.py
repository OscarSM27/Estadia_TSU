from __future__ import annotations

import os
import shutil
from pathlib import Path

from app import config


class FlujoArchivo:

    def __init__(self, ruta: Path):
        self._f = open(ruta, "rb")

    def stream(self, tamano: int = 32 * 1024):
        while bloque := self._f.read(tamano):
            yield bloque

    def close(self) -> None:
        self._f.close()

    def release_conn(self) -> None:
        pass


class Storage:
    def __init__(self, raiz: Path | str | None = None):
        self.raiz = Path(raiz or config.STORAGE_DIR).resolve()
        self.raiz.mkdir(parents=True, exist_ok=True)

    def _ruta(self, clave: str) -> Path:
        ruta = (self.raiz / clave).resolve()
        if self.raiz not in ruta.parents:
            raise ValueError(f"Clave de almacenamiento inválida: {clave}")
        return ruta

    def subir(self, clave: str, ruta: Path, mime: str | None = None) -> None:
        destino = self._ruta(clave)
        if destino.exists():
            raise FileExistsError(f"Ya existe {clave}; las versiones no se sobrescriben")
        destino.parent.mkdir(parents=True, exist_ok=True)
        temporal = destino.with_name(destino.name + ".tmp")
        shutil.copyfile(ruta, temporal)
        os.replace(temporal, destino)

    def eliminar(self, clave: str) -> None:
        try:
            self._ruta(clave).unlink(missing_ok=True)
        except Exception:
            pass

    def abrir(self, clave: str) -> FlujoArchivo:
        return FlujoArchivo(self._ruta(clave))