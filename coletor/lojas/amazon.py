"""Amazon: lê a grade de resultados da busca (precisa de navegador)."""
import re
from urllib.parse import quote_plus

from selectolax.lexbor import LexborHTMLParser

from coletor.http import PageBlocked
from coletor.lojas import register
from coletor.modelos import RawOffer
from coletor.precos import parse_brl

_ASIN = re.compile(r"^[A-Z0-9]{10}$")


class AmazonAdapter:
    id = "amazon"
    name = "Amazon"
    needs_browser = True
    min_interval_s = 12.0   # a Amazon limita acessos seguidos: ir devagar
    max_pages = 1

    def search_urls(self, term: str) -> list[str]:
        base = f"https://www.amazon.com.br/s?k={quote_plus(term)}"
        return [base, f"{base}&page=2"][: self.max_pages]

    def parse_search(self, html: str, url: str) -> list[RawOffer]:
        tree = LexborHTMLParser(html)
        items = tree.css('div[data-component-type="s-search-result"]')
        if not items:
            if "Nenhum resultado para" in html:
                return []
            raise PageBlocked("a página da Amazon veio sem a lista de produtos")
        offers = []
        for it in items:
            asin = it.attributes.get("data-asin") or ""
            title_el = it.css_first("h2")
            if not _ASIN.match(asin) or not title_el:
                continue
            price_el = it.css_first('.a-price[data-a-color="base"] .a-offscreen')
            price = parse_brl(price_el.text()) if price_el else None
            offers.append(RawOffer(
                store=self.id, title=title_el.text(strip=True), url=f"https://www.amazon.com.br/dp/{asin}",
                price=price, cash_price=None, in_stock=price is not None))
        return offers


register(AmazonAdapter())
