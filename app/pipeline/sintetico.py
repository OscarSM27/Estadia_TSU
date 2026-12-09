from __future__ import annotations

import csv
import random
from pathlib import Path

from app.pipeline.demo_catalogo import PRODUCTOS

ALIAS = {
    "DEMO-001": ["coca cola 600", "coca 600 ml", "refresco coca 600"],
    "DEMO-002": ["coca cola 2 lt", "coca 2 litros", "coca cola 2lt"],
    "DEMO-003": ["sabritas original 45g", "sabritas orig 45 g", "sabritas sal 45g"],
    "DEMO-004": ["paleta payaso", "paletas payaso", "payaso paleta"],
    "DEMO-005": ["galleta emperador chocolate", "emperador chocolate", "galletas emperador choc"],
    "DEMO-006": ["chicle trident menta", "trident menta", "chicles trident menta"],
    "DEMO-007": ["mazapan de la rosa", "mazapan rosa", "mazapanes de la rosa"],
    "DEMO-008": ["chocolate carlos v", "carlos v chocolate", "carlos 5 chocolate"],
}
UNIDADES = ["cajas", "pz", "paquetes", "bolsas"]
RUIDO = ["Buenas tardes", "Hola", "Gracias", "10:32", "Por favor", "ok"]
FONDOS = [(236, 229, 221), (220, 248, 198), (255, 255, 255), (245, 245, 245)]


def generar_pedido(rng: random.Random, n_lineas: int) -> tuple[list[str], list[tuple[str, int]]]:
    claves = rng.sample(sorted(ALIAS), n_lineas)
    texto, esperado = [], []
    if rng.random() < 0.6:
        texto.append(rng.choice(RUIDO[:3]))
    for clave in claves:
        q, alias = rng.randint(1, 24), rng.choice(ALIAS[clave])
        formato = rng.choice(["inicio", "inicio_unidad", "x", "final_unidad"])
        if formato == "inicio":
            linea = f"{q} {alias}"
        elif formato == "inicio_unidad":
            linea = f"{q} {rng.choice(UNIDADES)} {alias}"
        elif formato == "x":
            linea = f"{alias} x{q}"
        else:
            linea = f"{alias} {q} {rng.choice(['pz', 'cajas'])}"
        texto.append(linea)
        esperado.append((clave, q))
    if rng.random() < 0.5:
        texto.append(rng.choice(RUIDO[3:]))
    return texto, esperado


def _fuente(tam: int):
    from PIL import ImageFont
    for ruta in ("C:/Windows/Fonts/arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        if Path(ruta).exists():
            return ImageFont.truetype(ruta, tam)
    return ImageFont.load_default(size=tam)


def renderizar(lineas: list[str], destino: Path, rng: random.Random, dificultad: float = 1.0) -> Path:
    from PIL import Image, ImageDraw, ImageFilter

    tam = rng.randint(30, 44)
    alto = 90 + (tam + 34) * len(lineas)
    img = Image.new("RGB", (880, alto), rng.choice(FONDOS))
    dib = ImageDraw.Draw(img)
    fuente = _fuente(tam)
    for i, texto in enumerate(lineas):
        dib.text((50, 45 + i * (tam + 34)), texto, fill=(25, 25, 25), font=fuente)
    img = img.rotate(rng.uniform(-2.5, 2.5) * dificultad, expand=True, fillcolor=img.getpixel((2, 2)), resample=Image.BICUBIC)
    if dificultad > 0:
        img = img.filter(ImageFilter.GaussianBlur(rng.uniform(0.3, 1.1) * dificultad))
        factor = max(0.4, 1 - rng.uniform(0.1, 0.4) * dificultad)
        img = img.resize((int(img.width * factor), int(img.height * factor)))
    destino = Path(destino)
    img.save(destino, "JPEG", quality=int(max(30, 85 - 30 * dificultad * rng.random())))
    return destino


def generar_dataset(carpeta: Path, n: int = 40, semilla: int = 7, dificultad: float = 1.0) -> Path:
    rng = random.Random(semilla)
    carpeta = Path(carpeta)
    (carpeta / "imagenes").mkdir(parents=True, exist_ok=True)
    ruta_csv = carpeta / "verdad.csv"
    with open(ruta_csv, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["imagen", "clave", "cantidad", "linea"])
        for i in range(1, n + 1):
            lineas, esperado = generar_pedido(rng, rng.randint(2, min(6, len(ALIAS))))
            nombre = f"pedido_{i:03d}.jpg"
            renderizar(lineas, carpeta / "imagenes" / nombre, rng, dificultad)
            utiles = [l for l in lineas if l not in RUIDO]
            for (clave, q), texto in zip(esperado, utiles):
                w.writerow([nombre, clave, q, texto])
    return ruta_csv


def catalogo_ids() -> list[str]:
    return [p.clave for p in PRODUCTOS]