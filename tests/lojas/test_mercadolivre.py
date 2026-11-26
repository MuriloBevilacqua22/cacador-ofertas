"""Formato da resposta conforme a documentação da API de busca do Mercado Livre.
Ainda não conferido contra uma resposta real (falta a chave do aplicativo)."""
import json
from decimal import Decimal as D

import httpx
import pytest

from coletor.http import FetchError, PageBlocked
from coletor.lojas.mercadolivre import MercadoLivreAdapter, get_token

URL = "https://api.mercadolibre.com/sites/MLB/search?q=rtx+4070"


def resp(*results):
    return json.dumps({"site_id": "MLB", "results": list(results)})


def item(**kw):
    base = {"id": "MLB1", "title": "Placa De Vídeo Rtx 4070 12gb Asus Dual", "price": 3899.9,
            "condition": "new", "permalink": "https://produto.mercadolivre.com.br/MLB-1-placa",
            "available_quantity": 5, "official_store_id": None, "seller": {"id": 9, "nickname": "LOJA X"}}
    return {**base, **kw}


def test_parses_new_item():
    [o] = MercadoLivreAdapter().parse_search(resp(item()), URL)
    assert (o.store, o.title, o.price, o.in_stock, o.seller, o.official_store) == (
        "mercadolivre", "Placa De Vídeo Rtx 4070 12gb Asus Dual", D("3899.90"), True, "LOJA X", False)
    assert o.url == "https://produto.mercadolivre.com.br/MLB-1-placa"


def test_used_from_common_seller_dropped():
    assert MercadoLivreAdapter().parse_search(resp(item(condition="used")), URL) == []


def test_used_from_official_store_is_seminovo():
    [o] = MercadoLivreAdapter().parse_search(resp(item(condition="used", official_store_id=123,
                                                       title="Apple iPhone 15 Pro 256 GB")), URL)
    assert o.title == "Seminovo Apple iPhone 15 Pro 256 GB" and o.official_store


def test_no_stock():
    [o] = MercadoLivreAdapter().parse_search(resp(item(available_quantity=0)), URL)
    assert not o.in_stock


def test_error_body_raises():
    with pytest.raises(PageBlocked):
        MercadoLivreAdapter().parse_search('{"message":"forbidden","status":403}', URL)


def test_two_pages():
    urls = MercadoLivreAdapter().search_urls("rtx 4070")
    assert len(urls) == 2 and "offset=50" in urls[1]


def test_missing_secrets(monkeypatch):
    monkeypatch.delenv("ML_CLIENT_ID", raising=False)
    with pytest.raises(FetchError):
        MercadoLivreAdapter().make_client()


def test_get_token():
    t = httpx.MockTransport(lambda r: httpx.Response(200, json={"access_token": "APP-1", "expires_in": 21600}))
    assert get_token("id", "s", t) == "APP-1"
    bad = httpx.MockTransport(lambda r: httpx.Response(401, json={"error": "invalid_client"}))
    with pytest.raises(PageBlocked):
        get_token("id", "s", bad)
