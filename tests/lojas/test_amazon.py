from decimal import Decimal as D
from pathlib import Path

import pytest

from coletor.http import PageBlocked
from coletor.lojas.amazon import AmazonAdapter

FIX = Path(__file__).resolve().parent.parent / "fixtures" / "amazon"
URL = "https://www.amazon.com.br/s?k=headset+corsair"


def fixture(name):
    return (FIX / name).read_text(encoding="utf-8")


def test_parses_products():
    offers = AmazonAdapter().parse_search(fixture("busca_headset_corsair.html"), URL)
    assert len(offers) == 48
    o = offers[0]
    assert (o.title, o.url, o.price, o.cash_price, o.in_stock) == (
        "Headset Gamer Corsair HS80 RGB WIRELESS, Drivers 50mm, Preto - CA-9011235-NA",
        "https://www.amazon.com.br/dp/B09BBPTDWX", D("667.03"), None, True)


def test_main_price_not_old_or_installment():
    offers = AmazonAdapter().parse_search(fixture("busca_headset_corsair.html"), URL)
    void = next(o for o in offers if o.url.endswith("B07XF2TGGK"))
    assert void.price == D("468.11")


def test_without_price_is_out_of_stock():
    offers = AmazonAdapter().parse_search(fixture("busca_headset_corsair.html"), URL)
    sem = [o for o in offers if o.price is None]
    assert len(sem) == 8 and not any(o.in_stock for o in sem)


def test_rate_limit_page_raises():
    with pytest.raises(PageBlocked):
        AmazonAdapter().parse_search(fixture("bloqueio_algo_deu_errado.html"), URL)


def test_no_results_is_empty():
    html = '<html><body><span>Nenhum resultado para "xyzzy".</span></body></html>'
    assert AmazonAdapter().parse_search(html, URL) == []


def test_one_page_only():
    assert len(AmazonAdapter().search_urls("rtx 4070")) == 1
