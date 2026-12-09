from app.pipeline.matcher import CatalogoMemoria, Producto

PRODUCTOS = [
    Producto("DEMO-001", "COCA COLA 600 ML", 120),
    Producto("DEMO-002", "COCA COLA 2 LT", 40),
    Producto("DEMO-003", "SABRITAS ORIGINAL 45 G", 300),
    Producto("DEMO-004", "PALETA PAYASO", 80),
    Producto("DEMO-005", "GALLETA EMPERADOR CHOCOLATE", 15),
    Producto("DEMO-006", "CHICLE TRIDENT MENTA", 200),
    Producto("DEMO-007", "MAZAPAN DE LA ROSA", 500),
    Producto("DEMO-008", "CHOCOLATE CARLOS V", 90),
]


def catalogo_demo() -> CatalogoMemoria:
    return CatalogoMemoria(PRODUCTOS)