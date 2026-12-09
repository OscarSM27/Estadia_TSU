from __future__ import annotations

from app import config

INDICE = "documentos"

AJUSTES = {
    "analysis": {
        "filter": {
            "es_stop": {"type": "stop", "stopwords": "_spanish_"},
            "es_stem": {"type": "stemmer", "language": "light_spanish"},
        },
        "analyzer": {
            "es_busqueda": {
                "tokenizer": "standard",
                "filter": ["lowercase", "asciifolding", "es_stop", "es_stem"],
            }
        },
    }
}

MAPEO = {
    "properties": {
        "titulo": {"type": "text", "analyzer": "es_busqueda"},
        "nombre_archivo": {"type": "text", "analyzer": "es_busqueda"},
        "contenido": {"type": "text", "analyzer": "es_busqueda"},
        "metadatos_texto": {"type": "text", "analyzer": "es_busqueda"},
        "categoria": {"type": "keyword"},
        "estado": {"type": "keyword"},
        "es_ultima": {"type": "boolean"},
        "version": {"type": "integer"},
        "creado_en": {"type": "date"},
    }
}


class Buscador:
    def __init__(self, url: str | None = None):
        from elasticsearch import Elasticsearch

        self.es = Elasticsearch(url or config.ES_URL)
        if not self.es.indices.exists(index=INDICE):
            self.es.indices.create(index=INDICE, settings=AJUSTES, mappings=MAPEO)

    def indexar(self, doc_id: int, cuerpo: dict) -> None:
        self.es.index(index=INDICE, id=str(doc_id), document=cuerpo, refresh="wait_for")

    def actualizar(self, doc_id: int, campos: dict) -> None:
        self.es.update(index=INDICE, id=str(doc_id), doc=campos, refresh="wait_for")

    @staticmethod
    def construir_consulta(q: str, categoria=None, desde=None, hasta=None, solo_activos=True) -> dict:
        filtros: list[dict] = [{"term": {"es_ultima": True}}]
        if solo_activos:
            filtros.append({"term": {"estado": "activo"}})
        if categoria:
            filtros.append({"term": {"categoria": categoria}})
        if desde or hasta:
            filtros.append({"range": {"creado_en": {k: v for k, v in (("gte", desde), ("lte", hasta)) if v}}})
        if q and q.strip():
            principal = {
                "multi_match": {
                    "query": q,
                    "fields": ["titulo^3", "nombre_archivo^2", "metadatos_texto^2", "contenido"],
                    "fuzziness": "AUTO",
                    "minimum_should_match": "75%",
                }
            }
        else:
            principal = {"match_all": {}}
        return {"bool": {"must": [principal], "filter": filtros}}

    def buscar(self, q: str, categoria=None, desde=None, hasta=None, limite: int = 20) -> list[dict]:
        r = self.es.search(
            index=INDICE,
            query=self.construir_consulta(q, categoria, desde, hasta),
            highlight={"fields": {"contenido": {"fragment_size": 160, "number_of_fragments": 2}}},
            size=limite,
        )
        salida = []
        for h in r["hits"]["hits"]:
            f = h["_source"]
            salida.append({
                "id": int(h["_id"]),
                "score": h["_score"],
                "titulo": f.get("titulo"),
                "categoria": f.get("categoria"),
                "nombre_archivo": f.get("nombre_archivo"),
                "version": f.get("version"),
                "creado_en": f.get("creado_en"),
                "fragmentos": h.get("highlight", {}).get("contenido", []),
            })
        return salida