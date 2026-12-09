from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    ap = argparse.ArgumentParser(prog="app.cli")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("init-db", help="aplica sql/schema.sql")
    sub.add_parser("reindexar", help="indexa documentos pendientes en Elasticsearch")
    sub.add_parser("retencion", help="archiva documentos vencidos")
    p = sub.add_parser("auditoria", help="muestra la bitácora")
    p.add_argument("--accion"); p.add_argument("--limite", type=int, default=20)

    p = sub.add_parser("cargar", help="carga un documento al DMS")
    p.add_argument("archivo"); p.add_argument("--categoria", required=True)
    p.add_argument("--titulo"); p.add_argument("--meta", default="{}", help="JSON de metadatos")
    p.add_argument("--grupo", help="UUID de grupo para crear una nueva versión")

    p = sub.add_parser("buscar", help="busca por palabras clave")
    p.add_argument("consulta"); p.add_argument("--categoria")

    p = sub.add_parser("pedido", help="procesa UNA imagen de pedido de punta a punta")
    p.add_argument("imagen"); p.add_argument("--remitente", default="desconocido")
    p.add_argument("--sin-dms", action="store_true", help="solo OCR+cruce+Word, sin resguardar")
    p.add_argument("--demo", action="store_true", help="usa un catálogo de ejemplo en lugar de Aspel")

    p = sub.add_parser("vigilar", help="servicio que vigila WATCH_DIR")
    p.add_argument("--demo", action="store_true", help="usa un catálogo de ejemplo en lugar de Aspel")
    p = sub.add_parser("pedidos", help="lista los últimos pedidos procesados")
    p.add_argument("--limite", type=int, default=20)
    a = ap.parse_args()

    if a.cmd == "init-db":
        from app.dms.db import Database
        Database().aplicar_esquema(); print("Esquema aplicado")
        return

    def _procesador(con_dms: bool, demo: bool = False):
        from app.pipeline.catalogo import catalogo_desde_config
        from app.pipeline.matcher import Matcher
        from app.pipeline.orchestrator import ProcesadorPedidos
        from app.dms.service import DocumentService
        if demo:
            from app.pipeline.demo_catalogo import catalogo_demo
            catalogo = catalogo_demo()
        else:
            catalogo = catalogo_desde_config()
        return ProcesadorPedidos(Matcher(catalogo), DocumentService() if con_dms else None)

    if a.cmd == "pedido":
        r = _procesador(not a.sin_dms, a.demo).procesar_imagen(Path(a.imagen), a.remitente)
        print(f"{r.folio}: {r.estado} {r.mensaje}\nWord: {r.docx}")
        for i in r.items:
            print(f"  {i['estado']:<17}{i['cantidad']:>6} {i['clave'] or '-':<12} {i['descripcion'] or i['texto_original']}")
    elif a.cmd == "vigilar":
        from logging.handlers import RotatingFileHandler
        from app import config
        from app.whatsapp.watcher import Vigilante
        Path("logs").mkdir(exist_ok=True)
        manejador = RotatingFileHandler("logs/vigilante.log", maxBytes=1_000_000, backupCount=5, encoding="utf-8")
        manejador.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        logging.getLogger().addHandler(manejador)
        Vigilante(_procesador(True, a.demo), config.WATCH_DIR).ejecutar()
    else:
        from app.dms.service import DocumentService
        svc = DocumentService()
        if a.cmd == "cargar":
            print(svc.ingest(a.archivo, a.categoria, "cli", a.titulo, json.loads(a.meta), grupo=a.grupo))
        elif a.cmd == "buscar":
            for r in svc.buscar(a.consulta, "cli", categoria=a.categoria):
                print(f"[{r['id']}] {r['categoria']:<14} v{r['version']} {r['titulo']}  ({r['score']:.1f})")
                for f in r["fragmentos"]:
                    print("      …", f.replace("\n", " "))
        elif a.cmd == "reindexar":
            print("Reindexados:", svc.reindexar_pendientes())
        elif a.cmd == "auditoria":
            for f in svc.consultar_auditoria(a.accion, None, a.limite):
                print(f"{f['ts']:%Y-%m-%d %H:%M:%S}  {f['usuario']:<14} {f['accion']:<18} doc={f['documento_id']}  {f['detalle']}")
        elif a.cmd == "pedidos":
            for f in svc.listar_pedidos(a.limite):
                print(f"{f['creado_en']:%Y-%m-%d %H:%M} {f['folio']:<26} {f['estado']:<18} líneas={f['total_items']} "
                      f"ok={f['items_ok']} revisar={f['items_revisar']} sin_clave={f['items_sin_match']}  {f['remitente']}")
        elif a.cmd == "retencion":
            print("Archivados por retención:", svc.aplicar_retencion())


if __name__ == "__main__":
    main()
