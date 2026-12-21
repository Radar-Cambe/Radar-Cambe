#!/usr/bin/env python3
"""Coleta snapshots públicos da API SAPL de Cambé para o Radar Cambé.

Este estágio preserva o payload original da API. A normalização das autorias
é feita separadamente, após validar o formato real retornado pelo SAPL.
"""
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin
from urllib.request import Request, urlopen

BASE = "https://sapl.cambe.pr.leg.br/api/"
ENDPOINTS = {
    "materias": "materia/materialegislativa/?page_size=100",
    "autorias": "materia/autoria/?page_size=100",
    "sessoes": "sessao/sessaoplenaria/?page_size=100",
    "presencas": "sessao/sessaoplenariapresenca/?page_size=100",
    "parlamentares": "parlamentares/parlamentar/?page_size=100",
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
    # Busca os detalhes dos parlamentares referenciados por matérias e autorias.
    ids = set()
    for item in snapshot["endpoints"].get("materias", []):
        ids.update(x for x in item.get("autores", []) if isinstance(x, int))
    for item in snapshot["endpoints"].get("autorias", []):
        autor = item.get("autor")
        if isinstance(autor, int):
            ids.add(autor)
    detalhes = {}
    for parlamentar_id in sorted(ids):
        try:
            detalhes[str(parlamentar_id)] = request_json(urljoin(BASE, f"parlamentares/parlamentar/{parlamentar_id}/"))
        except Exception as exc:
            print(f"Aviso: não foi possível obter parlamentar {parlamentar_id}: {exc}")
    snapshot["endpoints"]["parlamentares_por_id"] = detalhes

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
