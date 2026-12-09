---
title: "Manual técnico"
subtitle: "Sistema de automatización de pedidos y gestor documental"
---

# 1. Descripción general

El sistema convierte las imágenes de pedidos recibidas por WhatsApp en un documento Word listo para surtir y las
resguarda en un gestor documental con búsqueda. Consta de dos bloques:

- **Procesamiento de pedidos:** vigilante de carpeta → OCR (OpenCV + EasyOCR) → análisis de líneas → cruce con el catálogo
  de Aspel (solo lectura) → Word (python-docx).
- **Gestor documental (DMS):** carpeta de archivos + PostgreSQL (metadatos, pedidos, bitácora) + Elasticsearch (búsqueda),
  con API REST e interfaz web (FastAPI).

El sistema **nunca escribe en Aspel**: las consultas se limitan a `SELECT` (el código rechaza cualquier otra sentencia).

# 2. Requisitos

| Componente | Detalle |
|---|---|
| Sistema operativo | Windows 10/11 |
| Python | 3.10 o superior (ver la nota de 32/64 bits en el checklist) |
| PostgreSQL | 14 o superior; usuario y base `dms` con codificación UTF-8 |
| Elasticsearch | 8.x o 9.x, un solo nodo, seguridad desactivada en red local |
| Aspel SAE/Caja | Firebird 2.5 con controlador ODBC |
| Memoria | 8 GB recomendados (Elasticsearch 0.5 GB, EasyOCR ~1 GB) |

# 3. Instalación

1. Instalar PostgreSQL y crear usuario y base:
   `CREATE USER dms WITH PASSWORD '...'; CREATE DATABASE dms OWNER dms ENCODING 'UTF8' TEMPLATE template0;`
2. Descomprimir Elasticsearch (por ejemplo en `C:\elasticsearch-9.5.6`) y agregar a `config\elasticsearch.yml`:
   `xpack.security.enabled: false` y `discovery.type: single-node`. Opcional: instalarlo como servicio con
   `bin\elasticsearch-service.bat install`.
3. Crear el entorno de Python e instalar dependencias:
   `py -m venv .venv`, `.venv\Scripts\activate`, `pip install -r requirements.txt`.
4. Copiar `.env.example` a `.env` y completarlo (ver `docs\CHECKLIST_CONFIGURACION.md`).
5. Crear las tablas: `py -m app.cli init-db`.
6. Comprobar: `py scripts\diagnostico.py` y `py scripts\verificar_infra.py`.

# 4. Configuración (`.env`)

| Variable | Función |
|---|---|
| `POSTGRES_DSN` | Conexión a PostgreSQL |
| `ES_URL` | Dirección de Elasticsearch (por defecto `http://localhost:9200`) |
| `STORAGE_DIR` | Carpeta de los archivos del gestor |
| `CATALOGO_CSV` | Archivo CSV con el catálogo exportado de Aspel (opción recomendada; ver `GUIA_CATALOGO_ASPEL.md`) |
| `FIREBIRD_ODBC` | Cadena ODBC de Aspel (alternativa al CSV) |
| `CATALOGO_SQL` | Con ODBC: consulta del catálogo, 3 columnas (clave, descripción, existencia); lleva `{limite}` |
| `WATCH_DIR` / `SALIDA_DIR` | Carpeta vigilada de imágenes / carpeta de los Word generados |
| `UMBRAL_OK` / `UMBRAL_REVISION` | Umbrales de similitud (iniciales 85 y 60) |
| `API_KEYS` | Claves y roles de la interfaz (`clave:admin,clave:operador,clave:lector`) |
| `RESPALDO_DIR` | Carpeta de los respaldos |

# 5. Operación diaria

`powershell -ExecutionPolicy Bypass -File scripts\iniciar_servicios.ps1` inicia PostgreSQL, Elasticsearch (si `ES_HOME`
está definido), el servidor web (puerto 8000) y el vigilante de WhatsApp. Para que el vigilante arranque solo:
`scripts\programar_vigilante.ps1`.

| Comando | Para qué |
|---|---|
| `py -m app.cli pedidos` | Últimos pedidos y su estado |
| `py -m app.cli buscar "texto"` | Búsqueda desde consola |
| `py -m app.cli auditoria` | Bitácora de operaciones |
| `py -m app.cli reindexar` | Reindexa documentos que quedaron pendientes si Elasticsearch estuvo caído |
| `py -m app.cli retencion` | Archiva documentos vencidos (también se programa a diario) |

Bitácora de texto del vigilante: `logs\vigilante.log`. Imágenes atendidas: `WATCH_DIR\procesados`; fallidas: `WATCH_DIR\errores`.

# 6. Respaldos y restauración

- Respaldo: `py scripts\respaldo.py` crea `respaldos\respaldo_FECHA\` con `base.dump` (PostgreSQL) y `almacen.zip`
  (archivos). `scripts\programar_tareas.ps1` lo programa a diario a las 23:00 y conserva 14. **Ambas partes deben
  restaurarse juntas.**
- Restauración: `createdb -U dms dms_nueva`, `pg_restore -U dms -d dms_nueva base.dump`, y descomprimir `almacen.zip` en
  `STORAGE_DIR`. Después `py -m app.cli reindexar` y, si el índice se perdió, volver a indexar con la carga de documentos.
- Probar la restauración periódicamente: `py scripts\verificar_semana10.py` lo hace en una base temporal.

# 7. Seguridad

- Roles: **admin** (todo, incluida la bitácora), **operador** (cargar, buscar, descargar) y **lector** (buscar, descargar).
- La bitácora (`auditoria`) es de solo anexado: un disparador en PostgreSQL rechaza modificarla o borrarla.
- Las claves se guardan en `.env` (no lo compartas ni lo subas a un repositorio público). La bitácora solo registra el rol y
  las 4 primeras letras de la clave.
- Elasticsearch sin seguridad solo es aceptable en red local; si se expone, habilitar autenticación y TLS.
- Integración con SSO/Active Directory: no incluida (mejora futura).

# 8. Solución de problemas

| Síntoma | Causa y solución |
|---|---|
| `Python was not found; run without arguments to install from the Microsoft Store` | Entorno virtual no activo o alias de la Store; usar `py ...` o `.venv\Scripts\activate` |
| `No module named psycopg2` (u otro) | `py -m pip install -r requirements.txt` |
| `'utf-8' codec can't decode byte 0xf3` al conectar | PostgreSQL envía errores en Windows-1252; el sistema ya muestra el mensaje real (suele ser contraseña de `dms`) |
| `WinError 10061` en el puerto 9200 | Elasticsearch no está corriendo |
| `psql`/`pg_dump` no reconocido | Agregar `C:\Program Files\PostgreSQL\<versión>\bin` al PATH (`respaldo.py` también lo busca solo) |
| `API key inválida` (401) | La clave no está en `API_KEYS` o no se reinició `uvicorn` tras cambiar `.env` |
| La imagen no se procesa | Revisar `logs\vigilante.log`; ¿extensión .jpg/.jpeg/.png/.webp? ¿Aspel responde? |
| Pedido en `errores` con "No se detectaron líneas" | Imagen borrosa, de baja resolución o sin texto; pedir una mejor foto |
| Todas las líneas salen REVISAR/SIN CLAVE | Revisar `CATALOGO_SQL` (columnas, `STATUS`) y calibrar los umbrales con `scripts\evaluar_precision.py` |
| El documento no aparece al buscar | Elasticsearch estuvo caído al cargarlo: `py -m app.cli reindexar` |

# 9. Pruebas y calibración

- Pruebas automáticas (lógica, sin servicios): `py -m unittest discover -v` (59 pruebas).
- Verificaciones con servicios reales: `verificar_infra.py`, `verificar_semana10.py`, `verificar_semana11.py`.
- Precisión: `scripts\evaluar_precision.py` (genera tabla, barrido de umbrales y gráficas). Para pedidos históricos reales
  se necesita un `verdad.csv` (`imagen,clave,cantidad`). `scripts\generar_dataset_sintetico.py` crea datos de laboratorio
  para ensayar el procedimiento; **no sustituyen** la medición con pedidos reales.
- Estrés: `scripts\prueba_estres.py --n 30`.

# 10. Límites conocidos

- Un solo servidor y una sola sede; el almacén en disco no replica.
- El remitente solo se conoce si cada chat se descarga en su propia subcarpeta.
- PDF escaneados no se indexan por contenido (solo PDF con texto e imágenes).
- Letra manuscrita, fotos muy inclinadas o borrosas reducen la precisión del OCR.
