"""Envio de mensagens pelo bot do Telegram.

O Murilo só precisa criar o bot e mandar /start para ele: o robô descobre o
número da conversa (chat id) sozinho e guarda em settings.
"""
import httpx

API = "https://api.telegram.org/bot{token}/{method}"


class TelegramError(Exception):
    pass


class TelegramNotifier:
    def __init__(self, token: str, chat_id: str | int, transport: httpx.BaseTransport | None = None):
        self.token, self.chat_id = token, chat_id
        self._http = httpx.Client(timeout=20, transport=transport)

    def send(self, text: str) -> None:
        r = self._http.post(API.format(token=self.token, method="sendMessage"),
                            json={"chat_id": self.chat_id, "text": text, "parse_mode": "HTML",
                                  "disable_web_page_preview": False})
        if r.status_code != 200 or not r.json().get("ok"):
            raise TelegramError(f"Telegram recusou a mensagem (HTTP {r.status_code}): {r.text[:200]}")

    def close(self) -> None:
        self._http.close()


def discover_chat_id(token: str, transport: httpx.BaseTransport | None = None) -> int | None:
    """Conversa privada mais recente em que alguém mandou mensagem para o bot."""
    with httpx.Client(timeout=20, transport=transport) as http:
        r = http.get(API.format(token=token, method="getUpdates"))
    if r.status_code != 200:
        raise TelegramError(f"token do Telegram inválido (HTTP {r.status_code})")
    for update in reversed(r.json().get("result", [])):
        chat = (update.get("message") or {}).get("chat") or {}
        if chat.get("type") == "private":
            return chat["id"]
    return None
