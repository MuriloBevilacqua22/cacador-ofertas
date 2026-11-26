"""Quando uma oferta vira alerta no celular (spec §6) e o envio pelo Telegram.

Critérios (basta um):
1. preço atual ≤ preço-alvo definido pelo Murilo;
2. menor preço em 90 dias e pelo menos 10% abaixo da média de 30 dias;
3. queda de 15% ou mais em relação a ontem (relâmpago).

Contra excesso de alertas: no máximo 1 por modelo a cada 12 h, a não ser que o
preço caia de novo. Sem histórico (primeiros dias) só o critério 1 vale.
Seminovo nunca alerta pelo critério 3. Preço mais de 40% abaixo da média de
30 dias é tratado como erro de cadastro ou golpe e nunca alerta.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from html import escape

import psycopg
from psycopg.types.json import Jsonb

from coletor.estatisticas import PriceStats, price_stats

COOLDOWN = timedelta(hours=12)
MIN_DAYS_LOW = 7       # critério 2 só com uma semana de histórico
MIN_DAYS_FLASH = 2     # critério 3 só com ontem conhecido
SUSPICIOUS = Decimal("0.60")

STORE_NAMES = {"kabum": "Kabum", "pichau": "Pichau", "terabyte": "Terabyte",
               "amazon": "Amazon", "mercadolivre": "Mercado Livre"}


@dataclass(frozen=True)
class LastAlert:
    sent_at: datetime
    price: Decimal


@dataclass(frozen=True)
class Reason:
    code: str   # alvo | minimo_90d | relampago
    text: str


def brl(v: Decimal | None) -> str:
    if v is None:
        return "—"
    s = f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {s}"


def _pct_below(price: Decimal, ref: Decimal) -> int:
    return int(((ref - price) / ref * 100).to_integral_value())


def evaluate(s: PriceStats, target: Decimal | None, last: LastAlert | None,
             now: datetime, used: bool) -> Reason | None:
    p = s.current_best
    if p is None:
        return None
    if s.avg_30d and p < s.avg_30d * SUSPICIOUS:
        return None
    if last and now - last.sent_at < COOLDOWN and p >= last.price:
        return None
    if target is not None and p <= target:
        return Reason("alvo", f"abaixo do seu preço-alvo de {brl(target)}")
    if (s.history_days >= MIN_DAYS_LOW and s.min_90d is not None and s.avg_30d
            and p <= s.min_90d and p <= s.avg_30d * Decimal("0.90")):
        return Reason("minimo_90d",
                      f"menor preço em 90 dias, {_pct_below(p, s.avg_30d)}% abaixo da média de 30 dias")
    if (not used and s.history_days >= MIN_DAYS_FLASH and s.change_1d_pct is not None
            and s.change_1d_pct <= -15):
        return Reason("relampago", f"caiu {abs(round(s.change_1d_pct))}% desde ontem (relâmpago)")
    return None


def format_alert(model_name: str, store_name: str, s: PriceStats, r: Reason) -> str:
    lines = [f"🔻 <b>{escape(model_name)}</b>",
             f"<b>{brl(s.current_best)}</b> na {escape(store_name)}",
             f"Motivo: {escape(r.text)}",
             f"Média 30 dias: {brl(s.avg_30d)} · Menor em 90 dias: {brl(s.min_90d)}"]
    if s.current_url:
        lines.append(f'<a href="{escape(s.current_url, quote=True)}">Abrir a oferta</a>')
    return "\n".join(lines)


# --- ajustes ----------------------------------------------------------------

def get_setting(conn: psycopg.Connection, key: str, default=None):
    row = conn.execute("select value from settings where key = %s", (key,)).fetchone()
    return row[0] if row else default


def set_setting(conn: psycopg.Connection, key: str, value) -> None:
    conn.execute("insert into settings (key, value) values (%s, %s) "
                 "on conflict (key) do update set value = excluded.value", (key, Jsonb(value)))


# --- execução ---------------------------------------------------------------

_CANDIDATES = """
    select m.id, m.name, m.category, m.condition, t.target_price, coalesce(t.alerts_enabled, true),
           a.sent_at, a.price
    from models m
    left join targets t on t.model_id = m.id
    left join lateral (select sent_at, price from alerts where model_id = m.id
                       order by sent_at desc limit 1) a on true
    where exists (select 1 from listings l join prices p on p.listing_id = l.id
                  where l.model_id = m.id and p.in_stock and p.collected_at > %s)
"""


def process_alerts(conn: psycopg.Connection, now: datetime, notifier) -> int:
    """Avalia os modelos com preço recente e envia os alertas. Retorna quantos foram enviados."""
    muted = set(get_setting(conn, "categorias_sem_alerta", []) or [])
    sent = 0
    for (mid, name, cat, cond, target, enabled, last_at, last_price) in conn.execute(
            _CANDIDATES, (now - timedelta(hours=6),)).fetchall():
        if not enabled or cat in muted:
            continue
        s = price_stats(conn, mid, now)
        last = LastAlert(last_at, last_price) if last_at else None
        r = evaluate(s, target, last, now, used=(cond == "seminovo"))
        if not r:
            continue
        try:
            notifier.send(format_alert(name, STORE_NAMES.get(s.current_store, s.current_store), s, r))
        except Exception as e:  # noqa: BLE001 — falha no envio não derruba a coleta
            print(f"  ⚠ alerta de {mid} não enviado: {e}")
            continue
        conn.execute("insert into alerts (model_id, sent_at, price, reason, store_id, url) "
                     "values (%s,%s,%s,%s,%s,%s)", (mid, now, s.current_best, r.code,
                                                    s.current_store, s.current_url))
        sent += 1
    return sent
