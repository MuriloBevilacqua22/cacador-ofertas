from decimal import Decimal as D
from pathlib import Path

import pytest

from coletor.http import PageBlocked
from coletor.lojas.terabyte import TerabyteAdapter

FIX = Path(__file__).resolve().parent.parent / "fixtures" / "terabyte"
URL = "https://www.terabyteshop.com.br/busca?str=rtx+4070"


def fixture(name):
    return (FIX / name).read_text(encoding="utf-8")


def test_parses_products():
    offers = TerabyteAdapter().parse_search(fixture("busca_rtx_4070.html"), URL)
    assert len(offers) == 300
    o = offers[0]
    assert o.title.startswith("Placa de Vídeo PNY NVIDIA RTX PRO 4000 Blackwell")
    assert o.url == ("https://www.terabyteshop.com.br/produto/40180/placa-de-video-pny-nvidia-rtx-pro-4000"
                     "-blackwell-24gb-gddr7-dlss4-aplicacao-em-ia-vcnrtxpro4000b-pb")
    assert (o.price, o.cash_price, o.in_stock) == (D("22529.40"), D("19149.99"), True)
    assert o.comparable_price == D("19149.99")


def test_out_of_stock_flagged():
    offers = TerabyteAdapter().parse_search(fixture("busca_rtx_4070.html"), URL)
    assert sum(1 for o in offers if not o.in_stock) == 273


def test_headset_page():
    offers = TerabyteAdapter().parse_search(fixture("busca_headset_corsair.html"), URL)
    assert offers[0].title.startswith("Headset Gamer Corsair 7.1 VOID RGB ELITE")
    assert offers[0].cash_price == D("444.99")


def test_block_page_raises():
    with pytest.raises(PageBlocked):
        TerabyteAdapter().parse_search("<html><body>Verifique se você é humano</body></html>", URL)


def test_single_search_page():
    assert len(TerabyteAdapter().search_urls("rtx 4070")) == 1
