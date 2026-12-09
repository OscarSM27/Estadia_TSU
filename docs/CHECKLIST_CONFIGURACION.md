# Qué debes ajustar para que el proyecto funcione completo

Ejecuta `py scripts\diagnostico.py` en cualquier momento: te dice qué falta y qué hacer.

## 1. Obligatorio (sin esto no funciona)

| # | Qué | Dónde | Detalle |
|---|---|---|---|
| 1 | Crear `.env` | raíz del proyecto | `copy .env.example .env` |
| 2 | Contraseña de PostgreSQL | `.env` → `POSTGRES_DSN` | Debe coincidir con el usuario `dms` creado en PostgreSQL |
| 3 | Claves de acceso | `.env` → `API_KEYS` | Una por rol: `clave:admin,clave:operador,clave:lector`. Largas, sin `,` ni `:` |
| 4 | Carpeta del almacén | `.env` → `STORAGE_DIR` | Ej. `C:\DMS\almacen` (se respalda junto con la base) |
| 5 | Carpeta de entrada de WhatsApp | `.env` → `WATCH_DIR` | **Exclusiva** (ej. `C:\Pedidos\entrada`), no `Descargas`. En WhatsApp Web, pon la descarga del navegador en esa carpeta |
| 6 | Catálogo de productos de Aspel | `.env` → `CATALOGO_CSV` | **Camino recomendado:** exportar a CSV desde DBeaver la tabla **`CATINVEN`** (Aspel CAJA): `SELECT PRODUCTO, DESCRIPCIO, EXISTENCIA FROM CATINVEN` (ver `docs\GUIA_CATALOGO_ASPEL.md`). Alternativa: `FIREBIRD_ODBC` + `CATALOGO_SQL` |
| 7 | (Solo si usas ODBC) Consulta del catálogo | `.env` → `CATALOGO_SQL` | Debe devolver **3 columnas en este orden: clave, descripción, existencia** y empezar con `SELECT FIRST {limite}`. Usa los nombres reales de tu tabla (`py scripts\explorar_firebird.py` los propone) |
| 8 | Elasticsearch en marcha | servicio o `bin\elasticsearch.bat` | Con `xpack.security.enabled: false` y `discovery.type: single-node` en su `elasticsearch.yml` |
| 9 | Tabla de clientes | Capítulo 3, Tabla 3.3 | Escribe el nombre real de la tabla de clientes de Aspel |

## 2. Muy recomendable

| Qué | Por qué |
|---|---|
| **Calibrar `UMBRAL_OK` y `UMBRAL_REVISION`** con pedidos históricos reales (`scripts\evaluar_precision.py`) | Los valores 85/60 son iniciales. Con el catálogo de ejemplo (`--demo`) **no** se pueden calibrar: es de solo 8 productos |
| Validar plazos de retención (`app\dms\taxonomy.py`: facturas 5 años, pedidos 2) | Son supuestos; los define contabilidad/legal |
| Servicio de Windows para Elasticsearch | Si cierras su ventana, el buscador deja de funcionar |
| `py scripts\programar_tareas.ps1` (como administrador) y `scripts\programar_vigilante.ps1` | Respaldo diario, retención de vencidos y arranque automático del vigilante |
| Contraseñas propias | Cambia `dms_pass` y las claves de ejemplo |
| Firewall | Si otras PCs usarán la web: permite el puerto 8000 solo dentro de la red de la oficina |

## 3. Según tu equipo

- **Python 32 vs 64 bits.** El controlador ODBC de Firebird 2.5 (32 bits) exige Python de 32 bits, y PyTorch (EasyOCR) no existe para 32 bits. Si ya lo resolviste en las semanas 3-4, conserva esa configuración; si no, conecta con un controlador de 64 bits al servidor Firebird por TCP (`localhost:3050`).
- **Primera ejecución de EasyOCR** descarga sus modelos (requiere internet una vez).
- **Si tu preprocesamiento del OCR o tu analizador de líneas de la semana 3-4 es mejor que el del repositorio**, reemplaza `app\pipeline\ocr.py` / `parser.py` conservando las firmas (`extraer_lineas(ruta)` y `parsear_lineas(lineas)`).

## 4. Capítulo 3 de la tesina

- Sustituye los recuadros amarillos `[...]` por resultados reales (tablas 3.12, estrés, capacitación).
- Genera las figuras con `scripts\generar_figuras_cap3.py` (ver `docs\FIGURAS_CAPITULO3.md`).
- Actualiza en el Capítulo 2 las menciones a MinIO (objetivo específico 4, actividad 6 y apartado 2.5.3).
- La tabla 3.11 (pruebas automatizadas) dice 27 pruebas; el repositorio ahora tiene 59.

## 5. Orden sugerido de verificación

1. `py scripts\diagnostico.py`
2. `py scripts\verificar_infra.py` (sem. 6)
3. `py scripts\cargar_demo.py` y la web en http://localhost:8000 (sem. 7-9)
4. `py scripts\verificar_semana10.py` (sem. 10)
5. `py scripts\verificar_semana11.py --demo`, luego sin `--demo` con Aspel (sem. 11)
6. `py scripts\generar_dataset_sintetico.py` + `py scripts\evaluar_precision.py ... --demo` (ensayo), luego con históricos reales (sem. 13)
7. `py scripts\prueba_estres.py --n 30 --demo` (sem. 14)
8. `py scripts\generar_figuras_cap3.py todo` (figuras)
