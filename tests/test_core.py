"""Pruebas de la lógica pura. Ejecutar:  python -m unittest discover -v"""
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from app.dms import taxonomy
from app.dms.permisos import NoAutenticado, SinPermiso, autorizar
from app.dms.search import Buscador
from app.dms.storage import Storage
from app.pipeline.matcher import CatalogoMemoria, Matcher, Producto, normalizar
from app.pipeline.ocr import LineaOCR, agrupar_lineas
from app.pipeline.orchestrator import ProcesadorPedidos
from app.pipeline.parser import parsear_linea

CATALOGO = [
    Producto("001", "COCA COLA 600 ML", 120),
    Producto("002", "COCA COLA 2 LT", 40),
    Producto("003", "SABRITAS ORIGINAL 45 G", 300),
    Producto("004", "PALETA PAYASO", 80),
    Producto("005", "GALLETA EMPERADOR CHOCOLATE", 15),
]


class TestParser(unittest.TestCase):
    def test_cantidad_al_inicio_con_unidad(self):
        r = parsear_linea("2 cajas coca cola 600")
        self.assertEqual((r.cantidad, r.unidad, r.descripcion), (2, "cajas", "coca cola 600"))

    def test_tamano_no_es_cantidad(self):
        r = parsear_linea("600 ml coca")
        self.assertTrue(r.cantidad_inferida)
        self.assertEqual(r.cantidad, 1)

    def test_cantidad_con_x(self):
        r = parsear_linea("sabritas original x12")
        self.assertEqual((r.cantidad, r.descripcion), (12, "sabritas original"))

    def test_cantidad_final_con_unidad(self):
        r = parsear_linea("paleta payaso 3 pz")
        self.assertEqual((r.cantidad, r.unidad), (3, "pz"))

    def test_ruido_descartado(self):
        for t in ("Hola", "buenas tardes", "10:32", "gracias", "ok", "12"):
            self.assertIsNone(parsear_linea(t), t)

    def test_vineta(self):
        self.assertEqual(parsear_linea("- 5 paleta payaso").cantidad, 5)


class TestOCRAgrupacion(unittest.TestCase):
    def test_une_fragmentos_de_la_misma_linea(self):
        caja = lambda x, y: [[x, y], [x + 40, y], [x + 40, y + 20], [x, y + 20]]  # noqa: E731
        res = [(caja(100, 12), "cola", 0.9), (caja(10, 10), "2 coca", 0.8), (caja(10, 60), "paleta", 0.7)]
        lineas = agrupar_lineas(res)
        self.assertEqual([l.texto for l in lineas], ["2 coca cola", "paleta"])
        self.assertAlmostEqual(lineas[0].confianza, 0.85)


class TestMatcher(unittest.TestCase):
    def setUp(self):
        self.m = Matcher(CatalogoMemoria(CATALOGO), umbral_ok=85, umbral_revision=60)

    def test_normalizar(self):
        self.assertEqual(normalizar("Galleta  EMPERÁDOR!"), "galleta emperador")

    def test_coincidencia_clara(self):
        c = self.m.buscar("sabritas original 45g")
        self.assertEqual((c.estado, c.producto.clave), ("OK", "003"))

    def test_error_de_ocr_tolerado(self):
        c = self.m.buscar("sabrltas orlginal 45 g")  # i -> l típico de OCR
        self.assertEqual(c.producto.clave, "003")
        self.assertIn(c.estado, ("OK", "REVISAR"))

    def test_sin_coincidencia(self):
        self.assertEqual(self.m.buscar("llantas para tractor").estado, "SIN_COINCIDENCIA")

    def test_ambiguo_va_a_revision(self):
        c = self.m.buscar("coca cola")  # 600 ml vs 2 lt
        self.assertNotEqual(c.estado, "OK")

    def test_no_sobrevalora_palabra_generica_corta(self):
        m = Matcher(CatalogoMemoria([
            Producto("EF02", "M & M GALLETA 24/6", 0),
            Producto("GA36", "EMPERADOR CHOCOLATE 91GR 16/1", 29),
        ]), umbral_ok=85, umbral_revision=60)
        c = m.buscar("galleta emperador chocolate")
        self.assertEqual(c.producto.clave, "GA36")
        self.assertNotEqual(c.estado, "SIN_COINCIDENCIA")


class TestTaxonomia(unittest.TestCase):
    def test_categoria_invalida(self):
        with self.assertRaises(ValueError):
            taxonomy.validar("memes", {})

    def test_obligatorios_garantia(self):
        with self.assertRaises(ValueError):
            taxonomy.validar("garantias", {"producto": "Refri"})
        taxonomy.validar("garantias", {"producto": "Refri", "fecha_vencimiento": "2027-05-01"})

    def test_fecha_mal_formada(self):
        with self.assertRaises(ValueError):
            taxonomy.validar("licencias", {"software": "Aspel", "fecha_vencimiento": "01/05/2027"})

    def test_vencimiento(self):
        self.assertEqual(taxonomy.calcular_vencimiento("manuales", {}), None)
        self.assertEqual(taxonomy.calcular_vencimiento("licencias", {"fecha_vencimiento": "2027-05-01"}), date(2027, 5, 1))
        self.assertEqual(taxonomy.calcular_vencimiento("facturas", {}, hoy=date(2026, 1, 1)), date(2026, 1, 1) + timedelta(days=365 * 5))


class TestConsultaBusqueda(unittest.TestCase):
    def test_filtros(self):
        q = Buscador.construir_consulta("garantia refri", categoria="garantias", desde="2026-01-01")
        filtros = q["bool"]["filter"]
        self.assertIn({"term": {"categoria": "garantias"}}, filtros)
        self.assertIn({"term": {"es_ultima": True}}, filtros)
        self.assertTrue(any("range" in f for f in filtros))
        self.assertIn("multi_match", q["bool"]["must"][0])

    def test_consulta_vacia_lista_todo(self):
        self.assertIn("match_all", Buscador.construir_consulta("")["bool"]["must"][0])


class TestAlmacenLocal(unittest.TestCase):
    def test_subir_leer_y_no_sobrescribir(self):
        with tempfile.TemporaryDirectory() as tmp:
            origen = Path(tmp) / "a.txt"; origen.write_bytes(b"hola" * 50000)
            st = Storage(Path(tmp) / "almacen")
            st.subir("pedidos/g1/v1/a.txt", origen)
            f = st.abrir("pedidos/g1/v1/a.txt")
            self.assertEqual(b"".join(f.stream(1000)), b"hola" * 50000)
            f.close(); f.release_conn()
            with self.assertRaises(FileExistsError):
                st.subir("pedidos/g1/v1/a.txt", origen)
            st.eliminar("pedidos/g1/v1/a.txt")
            self.assertFalse((Path(tmp) / "almacen/pedidos/g1/v1/a.txt").exists())

    def test_rechaza_rutas_fuera_del_almacen(self):
        with tempfile.TemporaryDirectory() as tmp:
            st = Storage(Path(tmp) / "almacen")
            with self.assertRaises(ValueError):
                st.abrir("../secreto.txt")
            with self.assertRaises(ValueError):
                st.subir("../../fuera.txt", Path(tmp))


class TestPermisos(unittest.TestCase):
    CLAVES = {"kadm1": "admin", "kop22": "operador", "klec3": "lector"}

    def test_roles(self):
        self.assertTrue(autorizar("kadm1", "auditoria", self.CLAVES).startswith("admin:"))
        self.assertTrue(autorizar("kop22", "cargar", self.CLAVES).startswith("operador:"))
        autorizar("klec3", "buscar", self.CLAVES)

    def test_rechazos(self):
        with self.assertRaises(SinPermiso):
            autorizar("klec3", "cargar", self.CLAVES)
        with self.assertRaises(SinPermiso):
            autorizar("kop22", "auditoria", self.CLAVES)
        with self.assertRaises(SinPermiso):
            autorizar("kop22", "archivar", self.CLAVES)
        for mala in ("", "inventada"):
            with self.assertRaises(NoAutenticado):
                autorizar(mala, "buscar", self.CLAVES)

    def test_la_identidad_no_expone_la_clave(self):
        self.assertNotIn("kadm1", autorizar("kadm1", "buscar", self.CLAVES))


class TestRotacionRespaldos(unittest.TestCase):
    def test_conserva_los_mas_recientes(self):
        from scripts.respaldo import rotar
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            nombres = [f"respaldo_2026110{d}-230000" for d in range(1, 6)]
            for n in nombres:
                (raiz / n).mkdir()
            (raiz / "otra_carpeta").mkdir()  # no debe tocarse
            borrados = rotar(raiz, 2)
            self.assertEqual(sorted(p.name for p in borrados), nombres[:3])
            self.assertEqual(sorted(p.name for p in raiz.iterdir()), sorted(nombres[3:] + ["otra_carpeta"]))


class TestErrorPostgresWindows(unittest.TestCase):
    def test_recupera_mensaje_en_cp1252(self):
        from app.dms.db import decodificar_error_servidor
        crudo = 'FATAL:  la autentificación password falló para el usuario "dms"'.encode("cp1252")
        with self.assertRaises(UnicodeDecodeError) as ctx:
            crudo.decode("utf-8")
        self.assertIn("autentificación password falló", decodificar_error_servidor(ctx.exception))


class TestCompresionAlmacen(unittest.TestCase):
    def test_zip_con_archivos_y_vacio(self):
        import zipfile
        from scripts.respaldo import comprimir_almacen
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp) / "alm"
            (raiz / "pedidos/g1/v1").mkdir(parents=True)
            (raiz / "pedidos/g1/v1/a.txt").write_text("hola")
            self.assertEqual(comprimir_almacen(raiz, Path(tmp) / "a.zip"), 1)
            self.assertIn("pedidos/g1/v1/a.txt", zipfile.ZipFile(Path(tmp) / "a.zip").namelist())
            vacio = Path(tmp) / "vacio"; vacio.mkdir()
            self.assertEqual(comprimir_almacen(vacio, Path(tmp) / "v.zip"), 0)
            self.assertGreater((Path(tmp) / "v.zip").stat().st_size, 0)


class FalsoDMS:
    """DMS simulado para probar el orquestador sin PostgreSQL ni Elasticsearch."""
    def __init__(self, imagen_duplicada=False, pedido_previo=None):
        self.dup, self.previo, self.registrados = imagen_duplicada, pedido_previo, []

    def ingest(self, ruta, categoria, usuario, titulo=None, **kw):
        if titulo and titulo.endswith("(imagen)"):
            return {"id": 1, "duplicado": self.dup}
        return {"id": 2, "duplicado": False}

    def pedido_de_imagen(self, doc_id):
        return self.previo

    def registrar_pedido(self, folio, remitente, id_img, id_docx, estado, items, conf):
        self.registrados.append((folio, estado, len(items), id_docx))
        return 1


class TestOrquestadorConDMS(unittest.TestCase):
    LINEAS = [LineaOCR("2 cajas coca cola 600", 0.9), LineaOCR("5 paleta payaso", 0.9)]

    def _proc(self, dms, lineas=None):
        tmp = tempfile.mkdtemp()
        return ProcesadorPedidos(Matcher(CatalogoMemoria(CATALOGO)), dms=dms, salida=Path(tmp),
                                 extractor=lambda r: self.LINEAS if lineas is None else lineas)

    def test_duplicado_real_no_se_reprocesa(self):
        dms = FalsoDMS(True, {"folio": "PED-ANTERIOR"})
        r = self._proc(dms).procesar_imagen(Path("x.jpg"))
        self.assertEqual((r.estado, r.folio), ("duplicado", "PED-ANTERIOR"))
        self.assertEqual(dms.registrados, [])

    def test_imagen_guardada_sin_pedido_se_reprocesa(self):
        """Caso: Aspel falló tras guardar la imagen; el reintento NO debe darla por procesada."""
        dms = FalsoDMS(True, None)
        r = self._proc(dms).procesar_imagen(Path("x.jpg"))
        self.assertNotEqual(r.estado, "duplicado")
        self.assertTrue(r.docx.exists())
        self.assertEqual(len(dms.registrados), 1)
        self.assertEqual(dms.registrados[0][3], 2)  # id_docx debe corresponder al Word, no a la imagen

    def test_error_de_ocr_deja_constancia(self):
        dms = FalsoDMS()
        r = self._proc(dms, lineas=[]).procesar_imagen(Path("x.jpg"))
        self.assertEqual(r.estado, "error")
        self.assertEqual(dms.registrados[0][1:], ("error", 0, None))


try:
    import watchdog  # noqa: F401
    HAY_WATCHDOG = True
except ImportError:
    HAY_WATCHDOG = False


@unittest.skipUnless(HAY_WATCHDOG, "watchdog no instalado")
class TestVigilante(unittest.TestCase):
    def _espera(self, condicion, limite=10.0):
        import time
        t0 = time.time()
        while time.time() - t0 < limite:
            if condicion():
                return True
            time.sleep(0.1)
        return False

    def _png(self):
        import io
        from PIL import Image
        b = io.BytesIO()
        Image.new("RGB", (300, 200), (200, 220, 240)).save(b, "PNG")
        return b.getvalue()

    def _vig(self, proc, tmp):
        from app.whatsapp.watcher import Vigilante
        v = Vigilante(proc, tmp, intervalo=0.1, max_espera=8, espera_reintento=0.01)
        v.iniciar()
        return v

    def test_procesa_usa_subcarpeta_como_remitente_y_mueve(self):
        from types import SimpleNamespace
        from app.pipeline.orchestrator import ResultadoPedido
        llamadas = []
        proc = SimpleNamespace(procesar_imagen=lambda r, rem: llamadas.append((r.name, rem)) or ResultadoPedido("F1", "procesado"))
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "Tienda Lupita").mkdir()
            v = self._vig(proc, Path(tmp))
            try:
                (Path(tmp) / "Tienda Lupita" / "a.png").write_bytes(self._png())
                self.assertTrue(self._espera(lambda: (Path(tmp) / "procesados").exists() and any((Path(tmp) / "procesados").iterdir())))
            finally:
                v.detener()
            self.assertEqual(llamadas, [("a.png", "Tienda Lupita")])

    def test_espera_a_que_la_descarga_termine(self):
        import time
        from types import SimpleNamespace
        from app.pipeline.orchestrator import ResultadoPedido
        from app.whatsapp.watcher import imagen_valida
        validas = []
        proc = SimpleNamespace(procesar_imagen=lambda r, rem: validas.append(imagen_valida(r)) or ResultadoPedido("F", "procesado"))
        datos = self._png()
        with tempfile.TemporaryDirectory() as tmp:
            v = self._vig(proc, Path(tmp))
            try:
                destino = Path(tmp) / "lenta.png"
                with open(destino, "wb") as f:
                    f.write(datos[: len(datos) // 2]); f.flush()
                    time.sleep(0.8)  # descarga detenida: el tamaño no cambia, pero la imagen está incompleta
                    f.write(datos[len(datos) // 2:])
                self.assertTrue(self._espera(lambda: len(validas) > 0))
            finally:
                v.detener()
            self.assertEqual(validas, [True])  # se procesó una sola vez y ya completa

    def test_falla_persistente_va_a_errores_tras_reintentos(self):
        from types import SimpleNamespace
        intentos = []
        def siempre_falla(r, rem):
            intentos.append(1)
            raise RuntimeError("Aspel no responde")
        with tempfile.TemporaryDirectory() as tmp:
            v = self._vig(SimpleNamespace(procesar_imagen=siempre_falla), Path(tmp))
            try:
                (Path(tmp) / "b.png").write_bytes(self._png())
                self.assertTrue(self._espera(lambda: (Path(tmp) / "errores").exists() and any((Path(tmp) / "errores").iterdir())))
            finally:
                v.detener()
            self.assertEqual(len(intentos), 3)

    def test_ignora_archivos_que_no_son_imagen(self):
        from types import SimpleNamespace
        llamadas = []
        with tempfile.TemporaryDirectory() as tmp:
            v = self._vig(SimpleNamespace(procesar_imagen=lambda r, rem: llamadas.append(r)), Path(tmp))
            try:
                (Path(tmp) / "nota.txt").write_text("hola")
                import time; time.sleep(1.0)
            finally:
                v.detener()
            self.assertEqual(llamadas, [])
            self.assertTrue((Path(tmp) / "nota.txt").exists())


class TestEvaluacionYCalibracion(unittest.TestCase):
    def _regs(self, ruido=False):
        from app.pipeline.evaluacion import evaluar_imagen
        from app.pipeline.parser import parsear_lineas
        matcher = Matcher(CatalogoMemoria(CATALOGO))
        lineas = [LineaOCR("2 cajas coca cola 600", 0.9), LineaOCR("5 paleta payaso", 0.9), LineaOCR("llantas tractor", 0.8)]
        verdad = [("001", 2.0), ("004", 5.0)]
        return evaluar_imagen("a.jpg", parsear_lineas(lineas), matcher, verdad), 2

    def test_clasificar_acepta_pares_y_tripletas(self):
        from app.pipeline.matcher import clasificar
        self.assertEqual(clasificar([("p", 95), ("q", 60)], 85, 60)[0], "OK")
        self.assertEqual(clasificar([("c", "d", 95.0), ("c2", "d2", 94.0)], 85, 60)[0], "REVISAR")  # ambiguo
        self.assertEqual(clasificar([("c", "d", 30.0)], 85, 60)[0], "SIN_COINCIDENCIA")
        self.assertEqual(clasificar([], 85, 60)[0], "SIN_COINCIDENCIA")

    def test_metricas_con_referencia(self):
        from app.pipeline.evaluacion import resumen
        regs, nv = self._regs()
        r = resumen(regs, nv, 85, 60)
        self.assertEqual(r["lineas_referencia"], 2)
        self.assertEqual(r["recall_clave"], 100.0)
        self.assertEqual(r["errores_ok"], 0)
        self.assertEqual(r["cantidad_correcta"], 100.0)
        self.assertEqual(r["lineas_detectadas"], 3)

    def test_barrido_y_recomendacion(self):
        from app.pipeline.evaluacion import barrido, recomendar
        regs, nv = self._regs()
        filas = barrido(regs, nv)
        self.assertTrue(all(f["umbral_revision"] <= f["umbral_ok"] for f in filas))
        rec = recomendar(filas, 98.0)
        self.assertIsNotNone(rec)
        self.assertGreaterEqual(rec["precision_ok"], 98.0)

    def test_carga_de_referencia_con_punto_y_coma_y_coma_decimal(self):
        from app.pipeline.evaluacion import cargar_verdad, _buscar_verdad
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "v.csv"
            f.write_text("imagen;clave;cantidad\nuno.jpg;001;2,5\nuno.jpg;004;1\n", encoding="utf-8-sig")
            v = cargar_verdad(f)
            self.assertEqual(v["uno.jpg"], [("001", 2.5), ("004", 1.0)])
            self.assertEqual(_buscar_verdad(v, "UNO.JPG"), v["uno.jpg"])  # tolera mayúsculas
            self.assertIsNone(_buscar_verdad(v, "otra.jpg"))

    def test_percentil(self):
        from app.pipeline.evaluacion import percentil
        self.assertEqual(percentil([1, 2, 3, 4, 5], 50), 3)
        self.assertEqual(percentil([], 95), 0.0)


class TestSinteticoYSoloLectura(unittest.TestCase):
    def test_dataset_reproducible_y_referencia_coherente(self):
        from app.pipeline.sintetico import generar_dataset
        with tempfile.TemporaryDirectory() as tmp:
            a = generar_dataset(Path(tmp) / "a", n=3, semilla=5)
            b = generar_dataset(Path(tmp) / "b", n=3, semilla=5)
            self.assertEqual(a.read_text(encoding="utf-8-sig"), b.read_text(encoding="utf-8-sig"))
            self.assertEqual(len(list((Path(tmp) / "a" / "imagenes").glob("*.jpg"))), 3)

    def test_aspel_solo_acepta_select(self):
        from app.pipeline.matcher import CatalogoFirebird
        c = CatalogoFirebird("DSN=falso")
        for sql in ("DELETE FROM INVE01", "UPDATE INVE01 SET EXIST=0", "  drop table x"):
            with self.assertRaises(PermissionError):
                c._consultar(sql)

    def test_parser_con_ruido_de_ocr_real(self):
        # el OCR a veces pega la cantidad: "2cajas coca" no debe romper el análisis
        r = parsear_linea("2cajas coca cola 600")
        self.assertIsNotNone(r)



class TestCatalogoCSV(unittest.TestCase):
    def _csv(self, tmp, texto, nombre="c.csv", codificacion="utf-8-sig"):
        ruta = Path(tmp) / nombre
        ruta.write_bytes(texto.encode(codificacion))
        return ruta

    def test_coma_punto_y_coma_y_existencia_con_coma_decimal(self):
        from app.pipeline.catalogo import CatalogoCSV
        with tempfile.TemporaryDirectory() as tmp:
            c = CatalogoCSV(self._csv(tmp, "CVE_ART;DESCR;EXIST\nA1;COCA COLA 600 ML;12,5\nA2;SABRITAS ORIGINAL 45 G;300\n"))
            self.assertEqual(len(c), 2)
            self.assertEqual(c._cargar()[0].existencia, 12.5)
            c2 = CatalogoCSV(self._csv(tmp, "CVE_ART,DESCR,EXIST\nA1,COCA COLA 600 ML,\"1,234.50\"\n", "d.csv"))
            self.assertEqual(c2._cargar()[0].existencia, 1234.5)

    def test_numeros_con_formato_europeo_y_el_registro_real(self):
        from app.pipeline.catalogo import _num
        self.assertEqual(_num("1.234,50"), 1234.5)
        self.assertEqual(_num("75,29"), 75.29)
        self.assertEqual(_num("1,234.50"), 1234.5)
        self.assertEqual(_num("74"), 74.0)
        self.assertIsNone(_num(""))
        self.assertIsNone(_num("abc"))

    def test_registro_real_de_catinven(self):
        """Fila real de CATINVEN: HALLS MENTA 30/12, clave AD003, existencia 74."""
        from app.pipeline.catalogo import CatalogoCSV
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "c.csv"
            f.write_text("PRODUCTO,DESCRIPCIO,EXISTENCIA\nAD003,HALLS MENTA 30/12,74\nAD004,HALLS CEREZA 30/12,10\n", encoding="utf-8")
            m = Matcher(CatalogoCSV(f))
            c = m.buscar("halls menta")
            self.assertEqual((c.producto.clave, c.producto.existencia), ("AD003", 74.0))
            it = parsear_linea("3 cajas halls menta 30/12")
            self.assertEqual((it.cantidad, it.unidad), (3, "cajas"))

    def test_acentos_en_cp1252_y_columnas_alternativas(self):
        from app.pipeline.catalogo import CatalogoCSV
        with tempfile.TemporaryDirectory() as tmp:
            c = CatalogoCSV(self._csv(tmp, "Código,Descripción,Existencia\n7501,GALLETA MARÍA ÑANDÚ,5\n", codificacion="cp1252"))
            p = c._cargar()[0]
            self.assertEqual((p.clave, p.descripcion, p.existencia), ("7501", "GALLETA MARÍA ÑANDÚ", 5.0))

    def test_sin_existencia_duplicados_y_filas_vacias(self):
        from app.pipeline.catalogo import CatalogoCSV
        with tempfile.TemporaryDirectory() as tmp:
            c = CatalogoCSV(self._csv(tmp, "CLAVE,NOMBRE\nA1,PALETA PAYASO\nA1,REPETIDA\n,SIN CLAVE\nA3,\nA4,CHICLE\n"))
            self.assertEqual([p.clave for p in c._cargar()], ["A1", "A4"])
            self.assertIsNone(c._cargar()[0].existencia)

    def test_columnas_irreconocibles_dan_mensaje_util(self):
        from app.pipeline.catalogo import CatalogoCSV
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError) as ctx:
                CatalogoCSV(self._csv(tmp, "X,Y\n1,2\n"))._cargar()
            self.assertIn("CATALOGO_COL_CLAVE", str(ctx.exception))
            with self.assertRaises(FileNotFoundError):
                CatalogoCSV(Path(tmp) / "no_existe.csv")._cargar()

    def test_funciona_con_el_matcher(self):
        from app.pipeline.catalogo import CatalogoCSV
        with tempfile.TemporaryDirectory() as tmp:
            ruta = self._csv(tmp, "CVE_ART,DESCR,EXIST\n001,COCA COLA 600 ML,120\n002,SABRITAS ORIGINAL 45 G,300\n003,PALETA PAYASO,80\n")
            m = Matcher(CatalogoCSV(ruta))
            self.assertEqual(m.buscar("sabritas original 45g").producto.clave, "002")
            self.assertEqual(m.buscar("llantas tractor").estado, "SIN_COINCIDENCIA")


class TestDeteccionDeTablas(unittest.TestCase):
    def test_detectar_columnas(self):
        from app.pipeline.catalogo import detectar_columnas
        self.assertEqual(detectar_columnas(["CVE_ART", "DESCR", "EXIST", "STATUS"]), ("CVE_ART", "DESCR", "EXIST"))
        self.assertEqual(detectar_columnas(["Código", "Descripción larga", "Stock"]), ("Código", "Descripción larga", "Stock"))
        self.assertEqual(detectar_columnas(["A", "B"]), (None, None, None))
        self.assertEqual(detectar_columnas(["X", "Y", "Z"], ("X", "Y", "Z")), ("X", "Y", "Z"))

    def test_puntuar_prefiere_inventario_y_penaliza_temporales(self):
        from app.pipeline.catalogo import puntuar_tablas
        r = puntuar_tablas({
            "TMPEXIST": ["CVE_ART", "DESCR", "EXIST"],
            "CLIENTES": ["CLAVE", "NOMBRE", "RFC"],
            "INVESAE": ["CVE_ART", "DESCR", "EXIST", "LIN_PROD"],
            "FACTURAS": ["FOLIO", "TOTAL"],
        })
        self.assertEqual(r[0]["tabla"], "INVESAE")
        self.assertNotIn("FACTURAS", [c["tabla"] for c in r])

    def test_fabrica_da_prioridad_al_csv(self):
        from app import config
        from app.pipeline import catalogo
        anterior = config.CATALOGO_CSV
        try:
            config.CATALOGO_CSV = "x.csv"
            self.assertEqual(type(catalogo.catalogo_desde_config()).__name__, "CatalogoCSV")
        finally:
            config.CATALOGO_CSV = anterior



class TestCatinvenAspelCaja(unittest.TestCase):
    """Columnas reales de CATINVEN (Aspel CAJA), tomadas de la base del proyecto."""
    COLUMNAS = ["PRODUCTO", "ALTA", "TIPOART", "DESCRIPCIO", "LINEA", "DEPTO", "MONEDA", "PRECIOP", "PRECIO2", "PRECIO3",
                "PRECIO4", "PRECIOMIN", "IMPUESTO1", "IMPUESTO2", "SALIDASKIT", "ULTCOSTO", "COSTOPROM", "FACTCONVER",
                "P_ALVENDER", "EXISTENCIA", "UENTRADA", "USAR_PP", "MARGEN_DES", "ESQIMP", "STOCKMIN", "STOCKMAX",
                "USALIDA", "OBSERV", "CAMPOSTR1", "CAMPOSTR2", "CAMPOSTR3", "CAMPOINT", "CAMPODBL4", "CAMPODBL8",
                "PRECIO5", "PRECIO6", "PRECIO7", "PRECIO8", "PRECIO9", "CLVALTER1", "CLAVECATEGORIA", "IMAGEN",
                "CLAVESAT", "UNIMEDSAT", "FECHA_MODIFICACION"]

    def test_deteccion_automatica(self):
        from app.pipeline.catalogo import detectar_columnas
        self.assertEqual(detectar_columnas(self.COLUMNAS), ("PRODUCTO", "DESCRIPCIO", "EXISTENCIA"))

    def test_otros_formatos_no_se_rompen(self):
        from app.pipeline.catalogo import detectar_columnas
        self.assertEqual(detectar_columnas(["CODIGO", "PRODUCTO", "STOCK"]), ("CODIGO", "PRODUCTO", "STOCK"))
        self.assertEqual(detectar_columnas(["CLAVE", "PRODUCTO"])[:2], ("CLAVE", "PRODUCTO"))
        self.assertEqual(detectar_columnas(["PRODUCTO", "DESCRIPCION"])[:2], ("PRODUCTO", "DESCRIPCION"))

    def test_puntuacion_elige_catinven(self):
        from app.pipeline.catalogo import puntuar_tablas
        r = puntuar_tablas({"CATINVEN": self.COLUMNAS, "CLIENTES": ["CLAVE", "NOMBRE", "RFC"],
                            "TMPEXIST": ["PRODUCTO", "DESCRIPCIO", "EXISTENCIA"]})
        self.assertEqual(r[0]["tabla"], "CATINVEN")
        self.assertEqual((r[0]["clave"], r[0]["descr"], r[0]["exist"]), ("PRODUCTO", "DESCRIPCIO", "EXISTENCIA"))

    def test_csv_exportado_con_dbeaver(self):
        from app.pipeline.catalogo import CatalogoCSV
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "catalogo_aspel.csv"
            f.write_text("PRODUCTO,DESCRIPCIO,EXISTENCIA\n7501055,COCA COLA 600 ML,120.0\n7501011,SABRITAS ORIGINAL 45 G,300\n",
                         encoding="utf-8-sig")
            m = Matcher(CatalogoCSV(f))
            c = m.buscar("2 coca cola 600".split(" ", 1)[1])
            self.assertEqual((c.producto.clave, c.producto.existencia), ("7501055", 120.0))

    def test_consulta_directa_usa_la_columna_de_descripcion_correcta(self):
        from app import config
        from app.pipeline.matcher import CatalogoFirebird, columna_descripcion
        anterior = config.CATALOGO_SQL
        try:
            config.CATALOGO_SQL = "SELECT FIRST {limite} PRODUCTO, DESCRIPCIO, EXISTENCIA FROM CATINVEN WHERE ALTA = 'S'"
            self.assertEqual(columna_descripcion(config.CATALOGO_SQL), "DESCRIPCIO")
            consultas = []
            c = CatalogoFirebird("DSN=falso")
            c._consultar = lambda sql, params=(): consultas.append((sql, params)) or [Producto("1", "X", 1)]
            c.candidatos("coca cola 600")
            sql, params = consultas[0]
            self.assertIn("UPPER(DESCRIPCIO) LIKE ?", sql)
            self.assertIn("WHERE ALTA = 'S' AND (", sql)          # respeta el WHERE existente
            self.assertNotIn("DESCR)", sql)
            config.CATALOGO_SQL = "SELECT FIRST {limite} PRODUCTO, DESCRIPCIO, EXISTENCIA FROM CATINVEN"
            consultas.clear(); c.candidatos("coca cola 600")
            self.assertIn("FROM CATINVEN WHERE (UPPER(DESCRIPCIO)", consultas[0][0])   # y crea el WHERE si no existía
        finally:
            config.CATALOGO_SQL = anterior



class TestPipelineCompleto(unittest.TestCase):
    def test_imagen_a_word_sin_dms(self):
        falso_ocr = lambda ruta: [  # noqa: E731
            LineaOCR("Buenas tardes", 0.9), LineaOCR("2 cajas coca cola 600", 0.9),
            LineaOCR("5 paleta payaso", 0.8), LineaOCR("llantas tractor", 0.7), LineaOCR("10:32", 0.9)]
        with tempfile.TemporaryDirectory() as tmp:
            proc = ProcesadorPedidos(Matcher(CatalogoMemoria(CATALOGO)), dms=None, salida=Path(tmp), extractor=falso_ocr)
            r = proc.procesar_imagen(Path(tmp) / "img.jpg", remitente="Tienda Lupita")
            self.assertEqual(r.estado, "requiere_revision")  # hay una línea sin clave
            self.assertEqual(len(r.items), 3)                 # saludo y hora descartados
            self.assertTrue(r.docx.exists())
            import docx
            texto = "\n".join(c.text for t in docx.Document(str(r.docx)).tables for fila in t.rows for c in fila.cells)
            self.assertIn("COCA COLA 600 ML", texto)
            self.assertIn("SIN CLAVE", texto)

    def test_imagen_sin_texto(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = ProcesadorPedidos(Matcher(CatalogoMemoria(CATALOGO)), salida=Path(tmp), extractor=lambda r: [])
            self.assertEqual(proc.procesar_imagen(Path("x.jpg")).estado, "error")


if __name__ == "__main__":
    unittest.main()
