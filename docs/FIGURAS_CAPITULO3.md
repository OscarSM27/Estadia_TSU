# Cómo obtener cada figura del Capítulo 3

Las imágenes salen en `figuras_cap3\`. Requisitos: `py -m pip install pillow` y, para los diagramas, Graphviz
(`winget install Graphviz.Graphviz`, luego abre una terminal nueva).

| Figura | Contenido | Cómo se genera |
|---|---|---|
| 3.1 | Arquitectura general | `py scripts\generar_figuras_cap3.py diagramas` (fuente: `docs\diagramas\figura_3_1_arquitectura.dot`) |
| 3.2 | DBeaver con Firebird (tabla CATINVEN) | **Captura manual** (Recortes de Windows: `Win + Shift + S`) |
| 3.3 | Salida del OCR | `py scripts\generar_figuras_cap3.py ocr ruta\pedido.jpg` (cajas detectadas + texto reconstruido) |
| 3.4 | Orden de pedido en Word | `py scripts\generar_figuras_cap3.py word salida\PED-....docx` (requiere Word o LibreOffice) |
| 3.5 | Verificación de infraestructura | `py scripts\verificar_infra.py` y luego `py scripts\generar_figuras_cap3.py consola evidencia_semana6.txt` |
| 3.6 | DBeaver (`documentos`) + carpeta del almacén | **Captura manual** |
| 3.7 | Interfaz web con una búsqueda | **Captura manual** (http://localhost:8000) |
| 3.8 | Flujo de un pedido | `py scripts\generar_figuras_cap3.py diagramas` |
| 3.9 | Diagrama del proceso de desarrollo | `py scripts\generar_figuras_cap3.py diagramas` |

`py scripts\generar_figuras_cap3.py todo` genera de una vez los diagramas y una imagen de terminal por cada archivo
`evidencia_*.txt` (de las semanas 6, 10, 11 y 14). Las figuras 3.2, 3.6 y 3.7 no se pueden producir por código.

**Para editar un diagrama:** abre el `.dot` correspondiente en `docs\diagramas\`, cambia el texto de los nodos y vuelve a
ejecutar el comando `diagramas`. Si no puedes instalar Graphviz, pega el contenido del `.dot` en
https://dreampuf.github.io/GraphvizOnline y descarga el PNG.

**Nota de honestidad académica:** las imágenes de "consola" son la salida real de los scripts renderizada como imagen,
no capturas de pantalla; en la tesina rotúlalas como "salida del script", no como captura.
