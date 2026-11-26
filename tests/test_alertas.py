from datetime import datetime, timedelta
from decimal import Decimal as D
from zoneinfo import ZoneInfo

from coletor import alertas
from coletor.alertas import LastAlert, evaluate, format_alert, process_alerts
from coletor.banco import save_offers, start_run
from coletor.estatisticas import PriceStats
from coletor.modelos import Condition, Match, RawOffer

SP = ZoneInfo("America/Sao_Paulo")
NOW = datetime(2026, 11, 18, 15, 0, tzinfo=SP)


def stats(best="3500", avg="4000", low="3600", change=-2.0, days=30):
    return PriceStats("rtx-4070", D(best) if best else None, "kabum", "https://k/1",
                      D(avg) if avg else None, D(low) if low else None, change, days)


# --- critérios (spec §6) ----------------------------------------------------

def test_target_price_reached():
    r = evaluate(stats(best="3500", low="3400"), target=D("3600"), last=None, now=NOW, used=False)
    assert r and r.code == "alvo" and "preço-alvo" in r.text


def test_lowest_90d_and_10pct_below_avg():
    r = evaluate(stats(best="3500", avg="4000", low="3600"), None, None, NOW, False)
    assert r and r.code == "minimo_90d" and "12%" in r.text


def test_lowest_90d_but_less_than_10pct_below_avg_no_alert():
    assert evaluate(stats(best="3700", avg="4000", low="3800"), None, None, NOW, False) is None


def test_flash_drop_15pct():
    r = evaluate(stats(best="3800", avg="4000", low="3000", change=-16.0), None, None, NOW, False)
    assert r and r.code == "relampago" and "16%" in r.text


def test_no_history_only_target_counts():
    s = stats(best="3500", avg="4000", low="3600", change=-20.0, days=1)
    assert evaluate(s, None, None, NOW, False) is None
    assert evaluate(s, D("3600"), None, NOW, False).code == "alvo"


def test_used_never_by_flash_drop():
    s = stats(best="3800", avg="4000", low="3000", change=-20.0)
    assert evaluate(s, None, None, NOW, used=True) is None


def test_no_current_price_no_alert():
    assert evaluate(stats(best=None), D("9999"), None, NOW, False) is None


def test_suspicious_price_never_alerts():
    # 45% abaixo da média: erro de cadastro ou golpe, nunca vira alerta
    assert evaluate(stats(best="2200", avg="4000", low="3600"), D("3000"), None, NOW, False) is None


# --- anti-spam --------------------------------------------------------------

def test_same_price_within_12h_suppressed():
    last = LastAlert(NOW - timedelta(hours=3), D("3500"))
    assert evaluate(stats(best="3500"), D("3600"), last, NOW, False) is None


def test_lower_price_within_12h_allowed():
    last = LastAlert(NOW - timedelta(hours=3), D("3500"))
    assert evaluate(stats(best="3450", low="3600"), D("3600"), last, NOW, False) is not None


def test_after_12h_allowed_again():
    last = LastAlert(NOW - timedelta(hours=13), D("3500"))
    assert evaluate(stats(best="3500"), D("3600"), last, NOW, False) is not None


# --- mensagem ---------------------------------------------------------------

def test_format_alert():
    r = evaluate(stats(), D("3600"), None, NOW, False)
    msg = format_alert("RTX 4070", "Kabum", stats(), r)
    assert "RTX 4070" in msg and "R$ 3.500,00" in msg and "Kabum" in msg and "https://k/1" in msg


# --- ponta a ponta com o banco ---------------------------------------------

M = Match("rtx-4070", "RTX 4070", "gpu", Condition.NEW, "alta")


def put(conn, price, at, url="https://k/1"):
    run = start_run(conn, at)
    save_offers(conn, run, "kabum", [(RawOffer("kabum", "RTX 4070 12GB", url, D(price), None, True), M)], at)


class FakeNotifier:
    def __init__(self):
        self.sent = []

    def send(self, text):
        self.sent.append(text)


def test_process_alerts_sends_once_and_records(conn):
    for d in range(1, 31):
        put(conn, "4000", NOW - timedelta(days=d))
    put(conn, "3500", NOW - timedelta(minutes=5))
    n = FakeNotifier()
    assert process_alerts(conn, NOW, n) == 1
    assert "RTX 4070" in n.sent[0]
    # mesma execução de novo: já alertado nas últimas 12 h pelo mesmo preço
    assert process_alerts(conn, NOW + timedelta(minutes=30), n) == 0
    row = conn.execute("select model_id, reason, price from alerts").fetchone()
    assert row[0] == "rtx-4070" and row[1] == "minimo_90d" and row[2] == D("3500")


def test_target_from_table_and_toggle(conn):
    put(conn, "4000", NOW - timedelta(minutes=5))
    conn.execute("insert into targets (model_id, target_price) values ('rtx-4070', 4100)")
    conn.execute("update targets set alerts_enabled = false")
    n = FakeNotifier()
    assert process_alerts(conn, NOW, n) == 0
    conn.execute("update targets set alerts_enabled = true")
    assert process_alerts(conn, NOW, n) == 1


def test_category_disabled_in_settings(conn):
    put(conn, "4000", NOW - timedelta(minutes=5))
    conn.execute("insert into targets (model_id, target_price) values ('rtx-4070', 4100)")
    alertas.set_setting(conn, "categorias_sem_alerta", ["gpu"])
    assert process_alerts(conn, NOW, FakeNotifier()) == 0


def test_notifier_failure_does_not_record(conn):
    put(conn, "4000", NOW - timedelta(minutes=5))
    conn.execute("insert into targets (model_id, target_price) values ('rtx-4070', 4100)")

    class Broken:
        def send(self, text):
            raise RuntimeError("telegram fora do ar")

    assert process_alerts(conn, NOW, Broken()) == 0
    assert conn.execute("select count(*) from alerts").fetchone()[0] == 0
