# Cómo obtener el catálogo de productos de Aspel (sin abrir Aspel)

El sistema solo necesita **tres datos por producto**: *clave*, *descripción* y (opcional) *existencia*. No hace falta iniciar
Aspel: basta leer la base de datos Firebird con DBeaver, en **modo solo lectura**.

**Tu base es la de Aspel CAJA** (no la de SAE; por eso no existe `INVE01`) y el catálogo de productos está en la tabla
**`CATINVEN`**, con estas columnas:

| Dato que necesita el sistema | Columna de `CATINVEN` | Tipo |
|---|---|---|
| Clave del producto | `PRODUCTO` | VARCHAR(16), llave primaria |
| Descripción | `DESCRIPCIO` (sin la «N» final) | VARCHAR(60) |
| Existencia | `EXISTENCIA` | DOUBLE |

Otras columnas útiles: `ALTA` (VARCHAR 1, probablemente indica si el producto está dado de alta/activo), `TIPOART` (tipo de
artículo: producto, servicio, etc.), `LINEA`, `DEPTO`, `PRECIOP`, `PRECIO2…9` y `CLVALTER1` (clave alterna, quizá código de barras).

## 0. Protege la base (1 minuto)

En DBeaver: clic derecho sobre la conexión de Firebird → **Edit Connection** → pestaña **General** → marca
**Read-only connection**. Así es imposible modificar Aspel por accidente.

## 1. Revisa los datos antes de exportar

Abre el editor SQL (clic derecho sobre la conexión → **SQL Editor** → **Open SQL script**, o `Ctrl + ]`) y ejecuta cada
consulta con `Ctrl + Enter`:

```sql
SELECT FIRST 20 PRODUCTO, DESCRIPCIO, EXISTENCIA, ALTA, TIPOART FROM CATINVEN;
SELECT COUNT(*) FROM CATINVEN;
SELECT ALTA, COUNT(*) FROM CATINVEN GROUP BY ALTA;
SELECT TIPOART, COUNT(*) FROM CATINVEN GROUP BY TIPOART;
```

Con eso sabrás:

- Que `PRODUCTO` y `DESCRIPCIO` son tus productos reales (dulces, abarrotes, refrescos…).
- **Qué significa `ALTA`:** si ves dos valores (por ejemplo `S`/`N` o `A`/`B`), uno suele ser "activo". Revisa con
  `SELECT FIRST 10 PRODUCTO, DESCRIPCIO, ALTA FROM CATINVEN WHERE ALTA = 'N';` cuál grupo son productos que ya no vendes.
- **Qué es `TIPOART`:** si hay servicios o kits que nunca llegan en un pedido, puedes excluirlos del catálogo.

> Si no estás seguro de cómo filtrar, **exporta todo** primero: es mejor un catálogo con productos de más que sin los
> productos que sí se piden. Los filtros se pueden afinar después.

## 2. Exportar el catálogo a CSV (lo que debes guardar)

**Lo que se guarda es un solo archivo de texto, `catalogo_aspel.csv`, con 3 columnas y una fila por producto.** No se guarda la
tabla completa ni capturas de pantalla: solo el resultado de una consulta.

1. En el editor SQL de la conexión de **Firebird**, escribe **exactamente** esto y pulsa `Ctrl + Enter`:
   ```sql
   SELECT PRODUCTO, DESCRIPCIO, EXISTENCIA FROM CATINVEN;
   ```
   Abajo aparece una tabla de resultados con solo 3 columnas. Por ejemplo, con tu registro de muestra:

   | PRODUCTO | DESCRIPCIO | EXISTENCIA |
   |---|---|---|
   | AD003 | HALLS MENTA 30/12 | 74 |

   **No uses `SELECT *`**: la tabla tiene una columna `IMAGEN` (BLOB) que haría el archivo enorme y confuso.
2. Pulsa el botón **Export data** (debajo de la tabla de resultados, o clic derecho sobre los resultados → *Export data*).
3. Se abre un asistente. **Sus páginas están en inglés y sus opciones en español**; configúralo así:

   | Página | Qué hacer |
   |---|---|
   | **Export target** | Selecciona **CSV** en *Target format* → *Next* |
   | **Extraction settings** | Deja **Query the database** seleccionado (así exporta *todas* las filas, no solo las visibles). *Open new connection(s)*, *Select row count* y *Extract in batches* sin marcar. *Fetch size* 10000 → *Next* |
   | **Format settings** | *Extensión de archivo* `csv` · *Delimitador* `,` · *Cabecera* `top` · *Formato de cabecera* `label` · *Tecla de entrecomillado* `"` · *Entrecomillar todo* `disabled` · *Nunca entrecomillar* sin marcar · **Escape formulas: DESMÁRCALO** · *Cadena nula* vacía · **Formato de números: sin marcar** → *Next* |
   | **Output** | *Directory / Directorio*: `C:\DMS` · *File name pattern / Patrón del nombre*: `catalogo_aspel` (borra lo que traiga, como `${table}_${timestamp}`) · *Encoding / Codificación*: `UTF-8` · lo demás (*Insert BOM*, comprimir, dividir) como esté → *Next* |
   | **Confirm** | Revisa el resumen y pulsa el botón final (**Proceed**) |

4. Comprueba que existe **`C:\DMS\catalogo_aspel.csv`**. Con tu base debe tener **4,911 líneas** (1 de encabezado + 4,910 productos): en el Bloc de notas activa *Ver → Barra de estado* y pulsa `Ctrl + Fin` para ver el número de la última línea. Ábrelo con el Bloc de notas: la primera línea debe ser
   `PRODUCTO,DESCRIPCIO,EXISTENCIA` y las siguientes, algo como:
   ```
   AD003,HALLS MENTA 30/12,74
   ```
   Si ves muchas más columnas o una columna `IMAGEN`, repetiste el paso 1 con `SELECT *`.

> **Sobre `ALTA` y `TIPOART`:** en tu base hay 4,910 productos: `ALTA` = `T` en 3,820 y vacío (NULL) en 1,090; `TIPOART` = `I` en 4,882
> y `S` en 28. No sé qué significan con certeza (probablemente `S` = servicio e `I` = inventariable, pero **es una suposición**). Por eso la
> primera exportación va **sin filtro**. Para decidir si excluir el grupo con `ALTA` vacío, compara:
> ```sql
> SELECT ALTA, COUNT(*) AS TOTAL, SUM(CASE WHEN EXISTENCIA > 0 THEN 1 ELSE 0 END) AS CON_EXISTENCIA FROM CATINVEN GROUP BY ALTA;
> SELECT FIRST 20 PRODUCTO, DESCRIPCIO, EXISTENCIA, FECHA_MODIFICACION FROM CATINVEN WHERE ALTA IS NULL ORDER BY FECHA_MODIFICACION DESC;
> SELECT PRODUCTO, DESCRIPCIO FROM CATINVEN WHERE TIPOART = 'S';
> ```
> Si el grupo vacío tiene casi todo en cero y fechas antiguas, probablemente son productos descontinuados; confírmalo con quien usa Aspel.

## 3. Conectarlo al proyecto

En el archivo `.env` (en la carpeta del proyecto, junto a `README.md`), agrega o cambia esta línea:

```
CATALOGO_CSV=C:\DMS\catalogo_aspel.csv
```

Las columnas `PRODUCTO`, `DESCRIPCIO` y `EXISTENCIA` se reconocen solas. Si tu CSV usa otros nombres:

```
CATALOGO_COL_CLAVE=PRODUCTO
CATALOGO_COL_DESCR=DESCRIPCIO
CATALOGO_COL_EXIST=EXISTENCIA
```

Verifica con `py scripts\diagnostico.py`. Debe mostrar algo como:

```
[  OK  ] CATALOGO_CSV cargado: 1234 productos
         columnas usadas -> clave: PRODUCTO | descripción: DESCRIPCIO | existencia: EXISTENCIA
         ejemplo: AD003 | HALLS MENTA 30/12 | existencia=74.0
```
Revisa que los ejemplos sean productos reales. Cuando el catálogo cambie, vuelve a exportar sobre el mismo archivo.

## 4. Alternativa: consulta directa por Python/ODBC (opcional)

Solo si tienes un controlador ODBC de Firebird funcionando con la misma arquitectura (32/64 bits) que Python. El valor por
defecto de `CATALOGO_SQL` ya apunta a `CATINVEN`; para filtrar agrega un `WHERE` (el sistema lo reconoce):

```
FIREBIRD_ODBC=DSN=...;UID=...;PWD=...
CATALOGO_SQL=SELECT FIRST {limite} PRODUCTO, DESCRIPCIO, EXISTENCIA FROM CATINVEN WHERE ALTA = 'S'
```

`py scripts\explorar_firebird.py` y `py scripts\exportar_catalogo.py --tabla CATINVEN --clave PRODUCTO --descr DESCRIPCIO --exist EXISTENCIA`
hacen lo mismo desde Python. Si no logras el ODBC, **no es necesario**: el CSV es equivalente y más sencillo.

## 5. Para la tesina

Describe que la base de datos es la de **Aspel CAJA** sobre Firebird 2.5, que se accedió en modo solo lectura con DBeaver
(controlador JDBC) y que el catálogo de productos está en la tabla `CATINVEN` (clave `PRODUCTO`, descripción `DESCRIPCIO`,
existencia `EXISTENCIA`). En el Capítulo 3, la Tabla 3.3 debe decir `CATINVEN` en lugar de `INVE01`; en el Capítulo 2
(actividad 1) también aparece `INVE01`.
