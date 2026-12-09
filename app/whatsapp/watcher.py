from __future__ import annotations

import logging
import queue
import shutil
import threading
import time
from pathlib import Path

from app.pipeline.orchestrator import ProcesadorPedidos

log = logging.getLogger("whatsapp")
EXTENSIONES = {".jpg", ".jpeg", ".png", ".webp"}
REINTENTOS = 3


def imagen_valida(ruta: Path) -> bool:
    try:
        from PIL import Image
    except ImportError:
        return True
    try:
        with Image.open(ruta) as im:
            im.load()
        return True
    except Exception:
        return False


def esperar_archivo_estable(ruta: Path, intervalo: float = 1.0, max_espera: float = 30.0, comprobar=imagen_valida) -> bool:
    previo, t0 = -1, time.time()
    while time.time() - t0 < max_espera:
        try:
            actual = ruta.stat().st_size
        except FileNotFoundError:
            return False
        if actual == previo and actual > 0 and (comprobar is None or comprobar(ruta)):
            return True
        previo = actual
        time.sleep(intervalo)
    return False


def _mover(ruta: Path, raiz: Path, subcarpeta: str) -> None:
    destino = raiz / subcarpeta
    destino.mkdir(exist_ok=True)
    shutil.move(str(ruta), str(destino / f"{int(time.time())}_{ruta.name}"))


class Vigilante:
    def __init__(self, procesador: ProcesadorPedidos, carpeta: Path, intervalo: float = 1.0,
                 max_espera: float = 30.0, espera_reintento: float = 2.0):
        self.procesador = procesador
        self.carpeta = Path(carpeta)
        self.intervalo, self.max_espera, self.espera_reintento = intervalo, max_espera, espera_reintento
        self.cola: queue.Queue[Path] = queue.Queue()
        self._vistos: set[Path] = set()
        self._obs = None

    def encolar(self, ruta: Path) -> None:
        ruta = Path(ruta)
        if ruta.suffix.lower() in EXTENSIONES and ruta not in self._vistos \
                and ruta.parent.name not in ("procesados", "errores"):
            self._vistos.add(ruta)
            self.cola.put(ruta)

    def _atender(self, ruta: Path) -> None:
        if not esperar_archivo_estable(ruta, self.intervalo, self.max_espera):
            log.warning("Archivo incompleto o desaparecido, se omite: %s", ruta)
            return
        remitente = ruta.parent.name if ruta.parent != self.carpeta else "desconocido"
        for intento in range(1, REINTENTOS + 1):
            try:
                res = self.procesador.procesar_imagen(ruta, remitente)
                log.info("%s -> %s %s %s", ruta.name, res.folio, res.estado, res.mensaje)
                _mover(ruta, self.carpeta, "errores" if res.estado == "error" else "procesados")
                return
            except Exception:
                log.exception("Intento %d/%d falló para %s", intento, REINTENTOS, ruta.name)
                if intento == REINTENTOS:
                    _mover(ruta, self.carpeta, "errores")
                else:
                    time.sleep(self.espera_reintento * intento)

    def _trabajador(self) -> None:
        while True:
            ruta = self.cola.get()
            try:
                self._atender(ruta)
            except Exception:
                log.exception("Error inesperado atendiendo %s", ruta)
            finally:
                self._vistos.discard(ruta)
                self.cola.task_done()

    def iniciar(self) -> None:
        from watchdog.events import FileSystemEventHandler
        from watchdog.observers import Observer

        vigilante = self

        class Manejador(FileSystemEventHandler):
            def on_created(self, evento):
                if not evento.is_directory:
                    vigilante.encolar(Path(evento.src_path))

            def on_moved(self, evento):
                if not evento.is_directory:
                    vigilante.encolar(Path(evento.dest_path))

        self.carpeta.mkdir(parents=True, exist_ok=True)
        for existente in self.carpeta.rglob("*"):
            if existente.is_file():
                self.encolar(existente)
        threading.Thread(target=self._trabajador, daemon=True).start()
        self._obs = Observer()
        self._obs.schedule(Manejador(), str(self.carpeta), recursive=True)
        self._obs.start()
        log.info("Vigilando %s ...", self.carpeta)

    def detener(self) -> None:
        if self._obs:
            self._obs.stop()
            self._obs.join()

    def ejecutar(self) -> None:
        self.iniciar()
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            self.detener()