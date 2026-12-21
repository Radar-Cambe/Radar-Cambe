#!/usr/bin/env python3
"""Coleta snapshots públicos da API SAPL de Cambé para o Radar Cambé.

Este estágio preserva o payload original da API. A normalização das autorias
é feita separadamente, após validar o formato real retornado pelo SAPL.
"""
import json
import os
import sys
import time
from urllib.parse import urlencode
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin
from urllib.request import Request, urlopen

BASE = "https://sapl.cambe.pr.leg.br/api/"
ENDPOINTS = {
    "materias": "materia/materialegislativa/?page_size=100",
    "sessoes": "sessao/sessaoplenaria/?page_size=100",
    "presencas": "sessao/sessaoplenariapresenca/?page_size=100",
    "parlamentares": "parlamentares/parlamentar/?page_size=100",
    "base_autores": "base/autor/?page_size=100",
    "contenttypes": "contenttypes/contenttype/?page_size=100",
}
YEARS = ("2025", "2026", "2027", "2028")
MAX_PAGES = 200


def request_json(url):
    req = Request(url, headers={
        "Accept": "application/json",
        "User-Agent": "Radar-Cambe/1.0 (public-data collection)",
    })
    with urlopen(req, timeout=45) as response:
        return json.loads(response.read().decode("utf-8"))


def records(payload):
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        rows = payload.get("results")
        if isinstance(rows, list):
            return rows
        rows = payload.get("data")
        if isinstance(rows, list):
            return rows
    raise ValueError("Formato de resposta não reconhecido: esperado lista ou objeto com results/data")


def collect(endpoint):
    url = urljoin(BASE, endpoint)
    output = []
    pages = 0
    while url:
        pages += 1
        if pages > MAX_PAGES:
            raise RuntimeError(f"Paginação excedeu {MAX_PAGES} páginas em {endpoint}")
        payload = request_json(url)
        output.extend(records(payload))
        next_url = payload.get("next") if isinstance(payload, dict) else None
        url = urljoin(url, next_url) if next_url else None
        time.sleep(0.15)
    return output


def date_of(item):
    for key in ("data_apresentacao", "data", "data_inicio", "data_publicacao"):
        value = item.get(key)
        if value:
            return str(value)[:10]
    return ""


def main():
    snapshot = {
        "source": "https://sapl.cambe.pr.leg.br/api/",
        "collected_at": datetime.now(timezone.utc).isoformat(),
        "period": "2025-2028",
        "endpoints": {},
    }
    for name, endpoint in ENDPOINTS.items():
        print(f"Coletando {name}: {endpoint}")
        rows = collect(endpoint)
        if name in ("materias", "sessoes", "presencas"):
            # Mantém o conjunto completo no snapshot; o filtro temporal é aplicado
            # na camada de apresentação, evitando descartar registros sem data.
            snapshot["endpoints"][name] = rows
        else:
            snapshot["endpoints"][name] = rows
        print(f"{name}: {len(rows)} registros")
    # Autoria usa IDs da tabela base/autor, não IDs diretos de Parlamentar.
    # Coletamos a tabela de vínculo genérico e os tipos de conteúdo para
    # resolver autor.object_id apenas quando apontar para Parlamentar.
    autorias = collect("materia/autoria/?page_size=100")
    snapshot["endpoints"]["autorias"] = autorias
    print(f"Autorias coletadas: {len(autorias)}")

    base_autores = snapshot["endpoints"].get("base_autores", [])
    contenttypes = snapshot["endpoints"].get("contenttypes", [])
    tipos_por_id = {str(x.get("id")): x for x in contenttypes}
    parlamentares = snapshot["endpoints"].get("parlamentares", [])
    ativos = [p for p in parlamentares if p.get("ativo") is True]
    snapshot["endpoints"]["parlamentares_ativos"] = ativos

    # Mapeia somente autores genéricos cujo ContentType seja
    # parlamentares.parlamentar; object_id é então o ID real do parlamentar.
    autores_parlamentares = {}
    for autor in base_autores:
        tipo = tipos_por_id.get(str(autor.get("content_type")))
        if not tipo:
            continue
        if tipo.get("app_label") == "parlamentares" and tipo.get("model") == "parlamentar":
            autores_parlamentares[str(autor.get("id"))] = {
                "autor_id": autor.get("id"),
                "parlamentar_id": autor.get("object_id"),
                "nome": autor.get("nome"),
                "content_type": autor.get("content_type"),
            }
    snapshot["endpoints"]["autores_parlamentares"] = autores_parlamentares

    ids = {str(x.get("parlamentar_id")) for x in autores_parlamentares.values()}
    detalhes = {}
    for parlamentar_id in sorted(ids):
        match = next((p for p in parlamentares if str(p.get("id")) == parlamentar_id), None)
        if match:
            detalhes[parlamentar_id] = match
        else:
            try:
                detalhes[parlamentar_id] = request_json(
                    urljoin(BASE, f"parlamentares/parlamentar/{parlamentar_id}/")
                )
            except Exception as exc:
                print(f"Aviso: não foi possível obter parlamentar {parlamentar_id}: {exc}")
    snapshot["endpoints"]["parlamentares_por_id"] = detalhes
    print(f"Autores parlamentares resolvidos: {len(autores_parlamentares)}")
    snapshot["counts"] = {
        name: len(rows) for name, rows in snapshot["endpoints"].items()
    }
    Path("data").mkdir(exist_ok=True)
    Path("data/sapl_snapshot.json").write_text(
        json.dumps(snapshot, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    print("Snapshot gravado em data/sapl_snapshot.json")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERRO na coleta SAPL: {exc}", file=sys.stderr)
        sys.exit(1)
