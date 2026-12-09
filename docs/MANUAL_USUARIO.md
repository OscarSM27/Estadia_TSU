---
title: "Manual de usuario"
subtitle: "Pedidos de WhatsApp y gestor documental"
---

# 1. ¿Para qué sirve?

1. Cuando un cliente manda su pedido en una **foto por WhatsApp**, el sistema la lee y prepara una **orden de pedido en
   Word** con las claves de producto de Aspel.
2. Guarda las fotos y las órdenes, y permite **buscar y descargar** cualquier documento de la empresa: manuales,
   procedimientos, facturas, garantías y licencias.

# 2. Cómo guardar la foto de un pedido

1. Abre WhatsApp Web y entra a la conversación del cliente.
2. Descarga la imagen (la carpeta de descargas del navegador ya está configurada).
3. Espera un momento: el sistema la procesa solo. **No muevas ni renombres** el archivo mientras se procesa.

Para mejores resultados, pide al cliente fotos **derechas, con buena luz, sin sombras y sin recortar** el texto.

# 3. Entrar al gestor

Abre en el navegador la dirección que te indique el administrador (por ejemplo `http://localhost:8000`), escribe tu
**clave** en el cuadro "API key" y listo. Tu clave define lo que puedes hacer: **lector** (buscar y descargar),
**operador** (además, cargar documentos) o **administrador** (todo).

# 4. Ver los pedidos de WhatsApp

Pulsa **Ver últimos pedidos**. Cada renglón es un pedido:

| Color | Significado | Qué hacer |
|---|---|---|
| Verde (`procesado`) | Todas las líneas se reconocieron | Descargar el Word y surtir |
| Amarillo (`requiere_revision`) | Hay líneas dudosas | Descargar el Word y confirmar esas líneas antes de surtir |
| Rojo (`error`) | No se pudo leer la imagen | Pedir al cliente otra foto o capturar a mano |

Con los enlaces **Word** e **imagen** descargas la orden o la foto original.

# 5. Leer la orden de pedido (Word)

La tabla trae: cantidad, unidad, **clave de Aspel**, descripción oficial, existencia y estatus.

- **Fila sin color (OK):** el sistema está seguro de la clave.
- **Amarillo (REVISAR):** parece ser ese producto, pero confírmalo con la foto original. También se marca cuando el cliente
  no puso cantidad y el sistema supuso 1.
- **Rojo (SIN CLAVE):** no se encontró el producto; aparece entre comillas lo que escribió el cliente. Búscalo en Aspel.

Al final del documento se indica cuántas líneas necesitan confirmación.

# 6. Buscar un documento

1. Escribe una o varias palabras en **Buscar** (puedes equivocarte en una letra: el sistema lo tolera).
2. Si quieres, elige una **categoría**.
3. Pulsa **Buscar**. Verás el título, la versión y fragmentos con las palabras encontradas resaltadas.
4. Pulsa **descargar** para bajar el archivo.

# 7. Cargar un documento (operador o administrador)

1. En **Cargar documento** elige el archivo y la **categoría**.
2. Escribe un título (opcional).
3. En **Metadatos** escribe los datos que pida la categoría, en este formato:

| Categoría | Metadatos obligatorios | Ejemplo |
|---|---|---|
| Manuales, Procedimientos | Ninguno | `{}` |
| Facturas | `contraparte`, `fecha_documento` | `{"contraparte":"Dulces del Norte","fecha_documento":"2026-10-15"}` |
| Garantías | `producto`, `fecha_vencimiento` | `{"producto":"Refrigerador","fecha_vencimiento":"2027-03-01"}` |
| Licencias | `software`, `fecha_vencimiento` | `{"software":"Aspel SAE","fecha_vencimiento":"2027-01-31"}` |

Las fechas siempre en formato **AAAA-MM-DD**. Pulsa **Subir**. Si el archivo ya existía en esa categoría, el sistema avisa
"duplicado" y no lo guarda otra vez.

# 8. Mensajes frecuentes

| Mensaje | Qué significa |
|---|---|
| Error 401 | La clave es incorrecta |
| Error 403 | Tu rol no permite esa acción |
| "Faltan metadatos obligatorios…" | Completa los metadatos de la categoría |
| "Fecha inválida" | Usa el formato AAAA-MM-DD |
| Duplicado | Ese archivo ya estaba guardado |

Ante cualquier otro problema, avisa al administrador con una captura de pantalla.
