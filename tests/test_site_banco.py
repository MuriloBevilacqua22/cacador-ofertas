from datetime import datetime, timedelta, timezone
from decimal import Decimal as D

import psycopg
import pytest

from coletor import executar
from coletor.banco import save_offers, start_run
from coletor.modelos import Condition, Match, RawOffer

NOW = datetime.now(timezone.utc)
M = Match("rtx-4070", "RTX 4070", "gpu", Condition.NEW, "alta")


def put(conn, store, url, price, at):
    run = start_run(conn, at)
    save_offers(conn, run, store, [(RawOffer(store, "RTX 4070 12GB", url, D(price), None, True), M)], at)


@pytest.fixture
def site(conn, monkeypatch):
    monkeypatch.setenv("SITE_SENHA", "segredo")
    executar._sync_site_password(conn)
    for d in range(1, 11):
        put(conn, "kabum", "https://k/1", "4000", NOW - timedelta(days=d))
    put(conn, "kabum", "https://k/1", "3800", NOW - timedelta(minutes=10))
    put(conn, "pichau", "https://p/1", "3900", NOW - timedelta(minutes=10))
    return conn


def test_password_is_hashed_not_stored(site):
    stored = site.execute("select value #>> '{}' from settings where key='site_senha'").fetchone()[0]
    assert stored != "segredo" and stored.startswith("$2")


def test_password_resync_keeps_hash_when_same(site, monkeypatch):
    before = site.execute("select value from settings where key='site_senha'").fetchone()[0]
    executar._sync_site_password(site)
    assert site.execute("select value from settings where key='site_senha'").fetchone()[0] == before


def test_wrong_password_rejected(site):
    with pytest.raises(psycopg.errors.InvalidPassword):
        site.execute("select painel('errada')")


def test_painel_lists_model_with_best_store(site):
    p = site.execute("select painel('segredo')").fetchone()[0]
    m = next(x for x in p["modelos"] if x["model_id"] == "rtx-4070")
    assert D(str(m["preco"])) == D("3800") and m["loja"] == "kabum"
    assert D(str(m["media_30d"])) == D("4000") and m["dias_historico"] >= 9
    assert {s["id"] for s in p["lojas"]} == {"kabum", "pichau"}


def test_historico_has_days_and_listings(site):
    h = site.execute("select historico('segredo', 'rtx-4070')").fetchone()[0]
    assert len(h["dias"]) >= 10
    assert [a["loja"] for a in h["anuncios"]] == ["kabum", "pichau"]


def test_definir_alvo_and_categories(site):
    site.execute("select definir_alvo('segredo', 'rtx-4070', 3500, true)")
    assert site.execute("select target_price from targets").fetchone()[0] == D("3500")
    site.execute("select definir_alvo('segredo', 'rtx-4070', null, false)")
    assert site.execute("select target_price, alerts_enabled from targets").fetchone() == (None, False)
    site.execute("select definir_categorias_sem_alerta('segredo', array['ram'])")
    p = site.execute("select painel('segredo')").fetchone()[0]
    assert p["ajustes"]["categorias_sem_alerta"] == ["ram"]


def test_definir_alvo_wrong_password(site):
    with pytest.raises(psycopg.errors.InvalidPassword):
        site.execute("select definir_alvo('x', 'rtx-4070', 3500, true)")
