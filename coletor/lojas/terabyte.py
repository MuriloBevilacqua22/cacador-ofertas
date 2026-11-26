"""Terabyte: lê a grade de resultados da busca (precisa de navegador)."""
from decimal import Decimal
from urllib.parse import quote_plus

from selectolax.lexbor import LexborHTMLParser

from coletor.http import PageBlocked
from coletor.lojas import register
from coletor.modelos import RawOffer
from coletor.precos import parse_brl


class TerabyteAdapter:
    id = "terabyte"
    name = "Terabyte"
    needs_browser = True
    min_interval_s = 3.0

    def search_urls(self, term: str) -> list[str]:
        # a busca já traz até 300 produtos numa página só
        return [f"https://www.terabyteshop.com.br/busca?str={quote_plus(term)}"]

    def parse_search(self, html: str, url: str) -> list[RawOffer]:
        tree = LexborHTMLParser(html)
        items = tree.css(".product-item[data-tss-product]")
        if not items:
            if "nenhum produto encontrado" in html.lower():
                return []
            raise PageBlocked("a página da Terabyte veio sem a lista de produtos")
        return [o for o in (self._offer(it) for it in items) if o]

    def _offer(self, it) -> RawOffer | None:
        name = it.css_first(".product-item__name")
        if not name or not name.attributes.get("href"):
            return None
        title = (name.attributes.get("title") or name.text(strip=True)).strip()
        new = it.css_first(".product-item__new-price")
        cash = parse_brl(new.text()) if new else None
        price = None
        juros = it.css_first(".product-item__juros")
        if juros:
            # "12x de R$ 1.877,45 sem juros no cartão" -> preço a prazo = 12 × parcela
            txt = juros.text(strip=True)
            n, _, rest = txt.partition("x")
            parcela = parse_brl(rest)
            if n.strip().isdigit() and parcela:
                price = (parcela * Decimal(n.strip())).quantize(Decimal("0.01"))
        in_stock = it.attributes.get("data-tss-estoque") == "1"
        return RawOffer(store=self.id, title=title,
                        url=f"https://www.terabyteshop.com.br{name.attributes['href']}",
                        price=price or cash, cash_price=cash, in_stock=in_stock and cash is not None)


register(TerabyteAdapter())
