# Caçador de Ofertas

Robô que confere sozinho, de hora em hora, os preços de placas de vídeo, iPhones,
periféricos Corsair/Logitech, processadores, placas-mãe, memória RAM e controles.
Ele guarda o histórico, mostra tudo num site protegido por senha e avisa no
Telegram quando aparece uma promoção de verdade.

## Como funciona

```
GitHub Actions (de hora em hora)  ──►  lojas  ──►  Supabase (banco)  ──►  site (GitHub Pages)
            │                                                     └──►  alerta no Telegram
```

- **Placas de vídeo e iPhones:** toda hora. **Demais categorias:** a cada 3 horas.
- **Alerta sai quando:** o preço fica abaixo do seu preço-alvo; ou é o menor preço
  em 90 dias e está 10% abaixo da média de 30 dias; ou cai 15% de um dia para o outro.
  No máximo 1 alerta por produto a cada 12 h (a não ser que caia de novo).
- **Preço suspeito** (mais de 40% abaixo da média) nunca vira alerta: costuma ser
  erro de cadastro ou golpe.

## Lojas

| Loja | Situação | Como é lida |
|---|---|---|
| Kabum | ✅ funcionando | página de busca |
| Terabyte | ✅ funcionando (às vezes a loja bloqueia uma leitura) | navegador automático |
| Amazon | ⚠ funciona em parte: a Amazon limita acessos seguidos, então o robô lê devagar e para quando ela bloqueia | navegador automático |
| Mercado Livre | 🔑 precisa da chave do aplicativo (passo 5) | API oficial |
| Pichau | ⛔ bloqueia acessos vindos de servidores (Cloudflare) | — |

Loja que bloquear aparece em vermelho no site ("bloqueando o robô" ou "sem
atualização desde…"). O robô não tenta disfarçar nem contornar bloqueios.

## Passo a passo (uma vez só)

Todos os segredos ficam em **GitHub → repositório → Settings → Secrets and
variables → Actions → New repository secret**. Nada disso vai para o código.

### 1. Banco de dados (`DATABASE_URL`)
1. Entre no [Supabase](https://supabase.com/dashboard), abra o projeto **cacador-ofertas**.
2. Clique em **Connect** (no topo) → aba **Connection string** → escolha **Session pooler**.
3. Copie o endereço e troque `[YOUR-PASSWORD]` pela senha do banco
   (se não lembrar: **Project Settings → Database → Reset database password**).
4. Salve no GitHub como segredo **`DATABASE_URL`**.

> O plano grátis do Supabase pausa o projeto depois de 7 dias sem uso. Com o
> robô rodando de hora em hora ele fica sempre ativo.

### 2. Senha do site (`SITE_SENHA`)
Invente uma senha forte e salve como segredo **`SITE_SENHA`**. O banco guarda só
uma versão embaralhada (hash), nunca a senha em si.

### 3. Alertas no Telegram (`TELEGRAM_TOKEN`)
1. No Telegram, abra o **@BotFather**, mande `/newbot` e escolha um nome.
2. Ele responde com um token (parece `123456:ABC-...`). Salve como segredo **`TELEGRAM_TOKEN`**.
3. Abra o seu bot novo e mande **/start**. Na próxima execução o robô descobre
   a conversa sozinho e manda "✅ Caçador de Ofertas ligado".

### 4. Publicar o site
1. **Settings → Pages → Build and deployment → Source: GitHub Actions**.
2. Em **Actions → publicar site → Run workflow**.
3. O endereço aparece no fim da execução (algo como
   `https://murilobevilacqua22.github.io/cacador-ofertas/`). Funciona no celular.

### 5. Mercado Livre (opcional, `ML_CLIENT_ID` e `ML_CLIENT_SECRET`)
1. Entre em [developers.mercadolivre.com.br](https://developers.mercadolivre.com.br) com sua conta do Mercado Livre.
2. **Criar aplicação**: qualquer nome; em "URI de redirect" pode usar o endereço do site.
3. Copie o **App ID** (segredo `ML_CLIENT_ID`) e a **Secret Key** (segredo `ML_CLIENT_SECRET`).

### 6. Ligar
**Actions → coletar preços → Run workflow.** Em 5 a 10 minutos o site mostra os
primeiros preços. As quedas e alertas automáticos começam depois de uma semana de
histórico; o preço-alvo funciona desde o primeiro dia.

## Dia a dia (sem mexer em código)

- **Preço-alvo:** abra o produto no site → "Avisar se ficar abaixo de".
- **Desligar alertas de um produto:** chave "Alertas deste produto".
- **Desligar uma categoria inteira:** aba **Ajustes**.
- **O robô está rodando?** Topo da página inicial (status de cada loja) ou aba **Actions** no GitHub.

## Para quem for mexer no código

- `coletor/` robô (Python 3.12): `lojas/` um adaptador por loja, `catalogo.py` +
  `catalogo.yaml` reconhecem o modelo, `alertas.py` critérios, `telegram.py` envio.
- `migracoes/` banco. `004_site.sql` são as funções que o site chama (todas pedem a senha).
- `site/` HTML/CSS/JS puro, sem build.
- Testes: `pip install -e '.[dev]'` e `pytest` (precisa de um Postgres local; ver `tests/conftest.py`).
- `capturar.yml` salva páginas reais das lojas no ramo `capturas`, para criar testes.
