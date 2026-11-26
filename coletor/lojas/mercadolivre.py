"""Mercado Livre pela API oficial (api.mercadolibre.com).

A página de busca do site pede login para robôs, então o caminho legítimo é a
API, com um aplicativo grátis criado pelo Murilo em developers.mercadolivre.com.br.
Segredos: ML_CLIENT_ID e ML_CLIENT_SECRET. Sem eles a loja fica desligada.

Regras (spec §6 e §11):
- Seminovo/usado só de loja oficial; usado de vendedor comum é descartado.
- Anúncio de loja oficial (official_store_id) é marcado como oficial.
"""
import json
import os
from decimal import Decimal
from urllib.parse import quote_plus

import httpx

from coletor.http import FetchError, PageBlocked, PoliteClient
from coletor.lojas import register
from coletor.modelos import RawOffer

API = "https://api.mercadolibre.com"


def _money(v) -> Decimal | None:
    if v in (None, "", 0):
        return None
    d = Decimal(str(v)).quantize(Decimal("0.01"))
    return d if d > 0 else None


def get_token(client_id: str, client_secret: str, transport: httpx.BaseTransport | None = None) -> str:
    with httpx.Client(timeout=20, transport=transport) as http:
        r = http.post(f"{API}/oauth/token", data={
            "grant_type": "client_credentials", "client_id": client_id, "client_secret": client_secret})
    if r.status_code != 200 or "access_token" not in r.text:
        raise PageBlocked(f"o Mercado Livre recusou a chave do aplicativo (HTTP {r.status_code})")
    return r.json()["access_token"]


class MercadoLivreAdapter:
    id = "mercadolivre"
    name = "Mercado Livre"
    needs_browser = False
    min_interval_s = 3.0

    def search_urls(self, term: str) -> list[str]:
        base = f"{API}/sites/MLB/search?q={quote_plus(term)}&limit=50"
        return [base, f"{base}&offset=50"]

    def make_client(self) -> PoliteClient:
        cid, secret = os.environ.get("ML_CLIENT_ID", ""), os.environ.get("ML_CLIENT_SECRET", "")
        if not cid or not secret:
            raise FetchError("faltam os segredos ML_CLIENT_ID e ML_CLIENT_SECRET (aplicativo do Mercado Livre)")
        token = get_token(cid, secret)
        return PoliteClient(min_interval_s=self.min_interval_s, headers={
            "Authorization": f"Bearer {token}", "Accept": "application/json"})

    def parse_search(self, html: str, url: str) -> list[RawOffer]:
        try:
            data = json.loads(html)
            results = data["results"]
        except (json.JSONDecodeError, KeyError, TypeError) as e:
            raise PageBlocked("a API do Mercado Livre não devolveu a lista de produtos") from e
        offers = []
        for r in results:
            o = self._offer(r)
            if o:
                offers.append(o)
        return offers

    def _offer(self, r: dict) -> RawOffer | None:
        official = bool(r.get("official_store_id"))
        title = str(r.get("title", "")).strip()
        if r.get("condition") not in (None, "new"):
            if not official:
                return None   # usado de vendedor comum: risco alto, fica de fora
            title = f"Seminovo {title}"
        price = _money(r.get("price"))
        seller = r.get("seller") or {}
        return RawOffer(
            store=self.id, title=title, url=str(r.get("permalink") or f"https://produto.mercadolivre.com.br/{r.get('id')}"),
            price=price, cash_price=None,
            in_stock=price is not None and (r.get("available_quantity") or 0) > 0,
            seller=seller.get("nickname") or None, official_store=official)


if os.environ.get("ML_CLIENT_ID"):
    register(MercadoLivreAdapter())
