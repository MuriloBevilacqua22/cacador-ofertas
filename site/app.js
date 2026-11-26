/* Caçador de Ofertas — site. Lê o banco pelas funções do Supabase protegidas por senha. */
(() => {
  "use strict";
  const CFG = window.CACADOR || {};
  const $ = (s, el = document) => el.querySelector(s);
  let main = $("#conteudo");

  const CATEGORIAS = [
    ["gpu", "Placas de vídeo"], ["iphone", "iPhone"], ["perifericos", "Periféricos"],
    ["cpu", "Processadores"], ["placa_mae", "Placas-mãe"], ["ram", "Memória RAM"], ["controles", "Controles"],
  ];
  const NOME_CAT = Object.fromEntries(CATEGORIAS);
  const LOJAS = { kabum: "Kabum", pichau: "Pichau", terabyte: "Terabyte", amazon: "Amazon", mercadolivre: "Mercado Livre" };
  const MOTIVOS = { alvo: "preço-alvo", minimo_90d: "menor em 90 dias", relampago: "relâmpago" };

  let senha = lerSenha();
  let painel = null;

  // ---------- utilidades ----------
  function lerSenha() { try { return localStorage.getItem("cacador_senha") || ""; } catch { return ""; } }
  function gravarSenha(v) { try { v ? localStorage.setItem("cacador_senha", v) : localStorage.removeItem("cacador_senha"); } catch {} }
  const brl = (v) => v == null ? "—" : Number(v).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
  const brlCurto = (v) => v == null ? "—" : "R$ " + Math.round(Number(v)).toLocaleString("pt-BR");
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const loja = (id) => LOJAS[id] || id || "—";
  function quando(iso) {
    if (!iso) return "nunca";
    const min = Math.round((Date.now() - new Date(iso)) / 60000);
    if (min < 1) return "agora";
    if (min < 60) return `há ${min} min`;
    const h = Math.round(min / 60);
    if (h < 48) return `há ${h} h`;
    return new Date(iso).toLocaleDateString("pt-BR", { day: "2-digit", month: "short" });
  }
  function abaixoMedia(m) {
    if (m.preco == null || !m.media_30d) return null;
    return Math.round((1 - m.preco / m.media_30d) * 100);
  }
  const noChao = (m) => m.preco != null && m.minimo_90d != null && m.dias_historico >= 7 && m.preco <= m.minimo_90d;

  async function rpc(fn, args) {
    if (!CFG.url || !CFG.chave) throw new Error("Site sem configuração do Supabase (arquivo config.js).");
    const r = await fetch(`${CFG.url}/rest/v1/rpc/${fn}`, {
      method: "POST",
      headers: { apikey: CFG.chave, "Content-Type": "application/json" },
      body: JSON.stringify({ senha, ...args }),
    });
    const corpo = await r.json().catch(() => null);
    if (!r.ok) {
      const msg = corpo?.message || `Erro ${r.status}`;
      if (corpo?.code === "28P01" || corpo?.code === "28000") { senha = ""; gravarSenha(""); }
      const e = new Error(msg); e.code = corpo?.code; throw e;
    }
    return corpo;
  }

  async function carregarPainel(forcar) {
    if (!painel || forcar) painel = await rpc("painel", {});
    return painel;
  }

  // ---------- abas ----------
  function desenharAbas(rota) {
    const itens = [["#/", "Início"], ...CATEGORIAS.map(([id, n]) => [`#/c/${id}`, n]), ["#/ajustes", "Ajustes"]];
    $("#abas").innerHTML = itens.map(([h, n]) =>
      `<a href="${h}"${rota === h ? ' aria-current="page"' : ""}>${esc(n)}</a>`).join("");
  }

  // ---------- telas ----------
  function telaLogin(msg) {
    desenharAbas("");
    const novo = main.cloneNode(false); main.replaceWith(novo); main = novo;
    main.innerHTML = $("#tpl-login").innerHTML;
    $("#erro-login").textContent = msg || "";
    $("#senha").focus();
    $("#form-login").addEventListener("submit", async (ev) => {
      ev.preventDefault();
      senha = $("#senha").value;
      try {
        await carregarPainel(true);
        gravarSenha(senha);
        rotear();
      } catch (e) { $("#erro-login").textContent = e.message; }
    });
  }

  function statusLojas(p) {
    const horas = (iso) => iso ? (Date.now() - new Date(iso)) / 3.6e6 : Infinity;
    const chips = p.lojas.map((s) => {
      const ruim = s.last_error || horas(s.last_success_at) > 6;
      const txt = !ruim ? `${loja(s.id)} ${quando(s.last_success_at)}`
        : s.last_success_at ? `${loja(s.id)}: sem atualização desde ${quando(s.last_success_at)}`
        : `${loja(s.id)}: bloqueando o robô`;
      return `<span class="chip${ruim ? " ruim" : ""}" title="${esc(s.last_error || "")}">${esc(txt)}</span>`;
    });
    return `<div class="status" aria-label="Status das lojas">${chips.join("") || '<span class="chip ruim">Robô ainda não rodou</span>'}</div>`;
  }

  async function telaInicio() {
    const p = await carregarPainel();
    const quedas = p.modelos
      .filter((m) => abaixoMedia(m) > 0)
      .sort((a, b) => abaixoMedia(b) - abaixoMedia(a))
      .slice(0, 6);
    const n = quedas.length;
    const esferas = quedas.map((m, i) => {
      const faixa = (m.media_30d - (m.minimo_90d ?? m.preco));
      let pos = faixa > 0 ? (m.preco - (m.minimo_90d ?? m.preco)) / faixa : 0;
      pos = Math.max(0, Math.min(1, pos));
      const chao = noChao(m);
      if (chao) pos = 0;
      const d = 52 + (m.prioridade === "alta" ? 14 : 0);
      return `<a class="esfera${chao ? " chao" : ""}" href="#/p/${encodeURIComponent(m.model_id)}"
          style="left:${((i + 0.5) / n) * 100}%;--d:${d}px;--altura:${Math.round(pos * 190)}px;--s:${(1 - pos * 0.7).toFixed(2)};--atraso:${(i * 0.18).toFixed(2)}s"
          aria-label="${esc(m.nome)}: ${brl(m.preco)}, ${abaixoMedia(m)}% abaixo da média">
          <span class="rotulo"><b>${brlCurto(m.preco)}</b>${esc(m.nome.length > 22 ? m.nome.slice(0, 21) + "…" : m.nome)}<br><small>−${abaixoMedia(m)}%${chao ? " · no chão" : ""}</small></span>
          <span class="bola"></span><span class="sombra"></span></a>`;
    }).join("");
    main.innerHTML = `
      <h1 class="titulo-grande">Quedas<br>do momento</h1>
      <p class="sub">Cada esfera é um produto. Quanto mais perto do chão, mais perto do menor preço dos últimos 90 dias. Esfera acesa: encostou no chão.</p>
      ${statusLojas(p)}
      <div class="cena" role="img" aria-label="Produtos com maior queda em relação à média de 30 dias">
        <div class="piso"></div>
        <span class="teto-rotulo">média de 30 dias</span>
        <span class="piso-rotulo">menor em 90 dias</span>
        ${esferas || '<div class="vazio">Nenhum produto abaixo da média de 30 dias agora.<br>O histórico se forma nos primeiros dias de coleta.</div>'}
      </div>
      ${quedas.length ? `<div class="grade">${quedas.map(cartao).join("")}</div>` : ""}
      ${alertasRecentes(p)}`;
  }

  function alertasRecentes(p) {
    if (!p.alertas_recentes.length) return "";
    return `<h2 class="titulo" style="margin-top:36px">Últimos alertas</h2>
      <ul class="anuncios">${p.alertas_recentes.map((a) => `<li><a href="#/p/${encodeURIComponent(a.model_id)}">
        <span class="loja">${esc(a.nome)}</span><span class="p">${brlCurto(a.price)}</span>
        <span class="tit">${esc(MOTIVOS[a.reason] || a.reason)} · ${esc(loja(a.store_id))} · ${quando(a.sent_at)}</span></a></li>`).join("")}</ul>`;
  }

  function cartao(m) {
    const pct = abaixoMedia(m);
    const v = m.variacao_1d;
    const selos = [
      noChao(m) ? '<span class="selo coral">menor em 90 dias</span>' : "",
      m.alvo != null ? `<span class="selo">alvo ${brlCurto(m.alvo)}</span>` : "",
      m.condicao === "seminovo" ? '<span class="selo">seminovo</span>' : "",
    ].join(" ");
    return `<a class="cartao" href="#/p/${encodeURIComponent(m.model_id)}">
      <span class="nome">${esc(m.nome)}</span>
      <span class="preco">${brl(m.preco)}</span>
      <span>${selos}</span>
      <span class="meta">
        <span>${esc(loja(m.loja))}</span>
        ${v != null ? `<span class="${v < 0 ? "queda" : "alta"}">${v > 0 ? "+" : ""}${v}% hoje</span>` : ""}
        ${pct != null ? `<span class="${pct > 0 ? "queda" : "alta"}">${pct > 0 ? `${pct}% abaixo` : `${-pct}% acima`} da média</span>` : '<span>sem histórico ainda</span>'}
        ${m.minimo_90d != null ? `<span>menor 90d ${brlCurto(m.minimo_90d)}</span>` : ""}
      </span></a>`;
  }

  async function telaCategoria(cat) {
    const p = await carregarPainel();
    const todos = p.modelos.filter((m) => m.categoria === cat);
    const temSeminovo = todos.some((m) => m.condicao === "seminovo");
    let cond = "novo", ordem = "queda", busca = "";
    main.innerHTML = `
      <h1 class="titulo-grande">${esc(NOME_CAT[cat] || cat)}</h1>
      <div class="ferramentas">
        <label class="sr" for="busca">Buscar</label>
        <input id="busca" type="text" placeholder="Buscar modelo" autocomplete="off">
        ${temSeminovo ? `<div class="segmentos" role="group" aria-label="Condição">
          <button data-cond="novo" aria-pressed="true">Novos</button><button data-cond="seminovo" aria-pressed="false">Seminovos</button></div>` : ""}
        <div class="segmentos" role="group" aria-label="Ordenar">
          <button data-ordem="queda" aria-pressed="true">Maior queda</button><button data-ordem="preco" aria-pressed="false">Menor preço</button></div>
      </div>
      <div id="lista" class="grade"></div>`;
    const desenhar = () => {
      let lista = todos.filter((m) => (!temSeminovo || m.condicao === cond) && m.nome.toLowerCase().includes(busca));
      lista.sort(ordem === "preco"
        ? (a, b) => (a.preco ?? Infinity) - (b.preco ?? Infinity)
        : (a, b) => (abaixoMedia(b) ?? -999) - (abaixoMedia(a) ?? -999));
      $("#lista").innerHTML = lista.map(cartao).join("") ||
        '<p class="discreto">Nada aqui ainda. O robô confere esta categoria a cada poucas horas.</p>';
    };
    main.addEventListener("click", (ev) => {
      const b = ev.target.closest("button[data-cond],button[data-ordem]");
      if (!b) return;
      b.parentElement.querySelectorAll("button").forEach((x) => x.setAttribute("aria-pressed", x === b));
      if (b.dataset.cond) cond = b.dataset.cond; else ordem = b.dataset.ordem;
      desenhar();
    });
    $("#busca").addEventListener("input", (ev) => { busca = ev.target.value.toLowerCase(); desenhar(); });
    desenhar();
  }

  function grafico(dias, media, minimo, alvo) {
    if (dias.length < 2) return '<p class="discreto">O gráfico aparece depois de dois dias de coleta.</p>';
    const W = 640, H = 240, P = 36;
    const vals = dias.map((d) => d.menor);
    const extras = [media, minimo, alvo].filter((v) => v != null);
    const lo = Math.min(...vals, ...extras) * 0.97, hi = Math.max(...vals, ...extras) * 1.02;
    const x = (i) => P + (i / (dias.length - 1)) * (W - P * 1.5);
    const y = (v) => H - P - ((v - lo) / (hi - lo || 1)) * (H - P * 1.6);
    const pts = vals.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
    const linha = (v, cor, rot, tra) => v == null ? "" :
      `<line x1="${P}" x2="${W - P / 2}" y1="${y(v)}" y2="${y(v)}" stroke="${cor}" stroke-width="1.5" ${tra ? 'stroke-dasharray="5 5"' : ""}/>
       <text x="${W - P / 2}" y="${y(v) - 6}" text-anchor="end" font-size="12" fill="${cor}" font-weight="600">${rot} ${brlCurto(v)}</text>`;
    const ult = vals.length - 1;
    const fmt = (d) => new Date(d + "T12:00").toLocaleDateString("pt-BR", { day: "2-digit", month: "2-digit" });
    return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Menor preço por dia nos últimos 90 dias">
      ${linha(media, "#5E5A55", "média 30d", true)}
      ${linha(minimo, "#2B2B2B", "menor 90d", false)}
      ${linha(alvo, "#C62828", "seu alvo", true)}
      <polyline points="${pts}" fill="none" stroke="#FF4D4D" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/>
      <circle cx="${x(ult)}" cy="${y(vals[ult])}" r="7" fill="#FF4D4D"/>
      <text x="${P}" y="${H - 10}" font-size="12" fill="#5E5A55">${fmt(dias[0].dia)}</text>
      <text x="${W - P / 2}" y="${H - 10}" font-size="12" fill="#5E5A55" text-anchor="end">${fmt(dias[ult].dia)}</text>
    </svg>`;
  }

  async function telaProduto(id) {
    const h = await rpc("historico", { modelo: id });
    const info = h.info;
    if (!info) { main.innerHTML = '<p>Produto não encontrado.</p>'; return; }
    const m = h.modelo || { preco: null, alvo: null, alertas: true, dias_historico: 0 };
    const pct = abaixoMedia(m);
    main.innerHTML = `
      <p class="discreto"><a href="#/c/${esc(info.category)}">${esc(NOME_CAT[info.category] || info.category)}</a>${info.condition === "seminovo" ? " · seminovo" : ""}</p>
      <h1 class="titulo">${esc(info.name)}</h1>
      <div class="produto">
        <div>
          <div class="preco-grande">${m.preco != null ? brl(m.preco) : '<span style="color:var(--tinta-2)">Esgotado</span>'}</div>
          <p class="discreto">${m.preco != null ? `melhor preço agora, na ${esc(loja(m.loja))}${pct != null ? ` · <span class="${pct > 0 ? "queda" : ""}">${pct > 0 ? pct + "% abaixo" : -pct + "% acima"} da média de 30 dias</span>` : ""}` : "nenhuma loja com estoque nas últimas 6 horas"}</p>
          <div class="numeros">
            <div><small>Média 30 dias</small><strong>${brlCurto(m.media_30d)}</strong></div>
            <div><small>Menor em 90 dias</small><strong>${brlCurto(m.minimo_90d)}</strong></div>
            <div><small>Variação hoje</small><strong>${m.variacao_1d != null ? (m.variacao_1d > 0 ? "+" : "") + m.variacao_1d + "%" : "—"}</strong></div>
          </div>
          <div class="grafico">${grafico(h.dias, m.media_30d, m.minimo_90d, m.alvo)}</div>
          <h2 class="titulo" style="margin-top:24px;font-size:26px">Em cada loja</h2>
          <ul class="anuncios">${h.anuncios.map((a) => `<li><a href="${esc(a.url)}" target="_blank" rel="noopener" class="${a.em_estoque ? "" : "esgotado"}">
            <span class="loja">${esc(loja(a.loja))}${a.vendedor ? ` <span class="discreto">· ${esc(a.vendedor)}</span>` : ""}</span>
            <span class="p">${a.em_estoque ? brl(a.preco) : "esgotado"}</span>
            <span class="tit">${esc(a.titulo)} · visto ${quando(a.visto_em)}</span></a></li>`).join("") || '<li class="discreto">Nenhum anúncio nos últimos 3 dias.</li>'}</ul>
        </div>
        <aside class="painel-lateral">
          <form class="caixa" id="form-alvo">
            <h2>Avisar se ficar abaixo de</h2>
            <div class="linha-form">
              <label class="sr" for="alvo">Preço-alvo em reais</label>
              <input id="alvo" type="number" inputmode="decimal" min="1" step="0.01" placeholder="R$" value="${m.alvo ?? ""}">
              <button class="botao" type="submit">Salvar</button>
            </div>
            <label class="interruptor" style="margin-top:10px">
              <span>Alertas deste produto</span>
              <input type="checkbox" id="ligado" ${m.alertas !== false ? "checked" : ""}>
            </label>
            <p class="aviso" id="msg-alvo" role="status">Deixe vazio para alertar só pelos critérios automáticos (menor em 90 dias, queda relâmpago).</p>
          </form>
        </aside>
      </div>`;
    const salvar = async () => {
      const v = $("#alvo").value.trim();
      try {
        await rpc("definir_alvo", { modelo: id, preco: v ? Number(v) : null, ligado: $("#ligado").checked });
        $("#msg-alvo").innerHTML = '<span class="ok">Salvo.</span> O robô usa isso na próxima conferência.';
        painel = null;
      } catch (e) { $("#msg-alvo").innerHTML = `<span class="erro">${esc(e.message)}</span>`; }
    };
    $("#form-alvo").addEventListener("submit", (ev) => { ev.preventDefault(); salvar(); });
    $("#ligado").addEventListener("change", salvar);
  }

  async function telaAjustes() {
    const p = await carregarPainel(true);
    const mudas = new Set(p.ajustes.categorias_sem_alerta || []);
    main.innerHTML = `
      <h1 class="titulo-grande">Ajustes</h1>
      <div class="produto">
        <section class="caixa">
          <h2>Alertas por categoria</h2>
          ${CATEGORIAS.map(([id, n]) => `<label class="interruptor"><span>${esc(n)}</span>
            <input type="checkbox" data-cat="${id}" ${mudas.has(id) ? "" : "checked"}></label>`).join("")}
          <p class="aviso" id="msg-cat" role="status">${p.ajustes.telegram_ligado ? '<span class="ok">Telegram conectado.</span>' : "Telegram ainda não conectado: veja o passo a passo no README."}</p>
        </section>
        <section class="caixa">
          <h2>Lojas</h2>
          <ul class="anuncios">${p.lojas.map((s) => `<li><a href="#/ajustes" onclick="return false">
            <span class="loja">${esc(loja(s.id))}</span>
            <span class="${s.last_error ? "queda" : "ok"}">${s.last_error ? "com problema" : "funcionando"}</span>
            <span class="tit">Última leitura: ${quando(s.last_success_at)}${s.last_error ? ` · ${esc(s.last_error)}` : ""}</span></a></li>`).join("")}</ul>
          <p class="aviso">Última execução do robô: ${quando(p.atualizado_em)}.</p>
          <button class="botao leve" id="sair" type="button" style="margin-top:12px">Sair deste aparelho</button>
        </section>
      </div>`;
    main.addEventListener("change", async (ev) => {
      if (!ev.target.dataset.cat) return;
      const off = [...main.querySelectorAll("input[data-cat]")].filter((i) => !i.checked).map((i) => i.dataset.cat);
      try { await rpc("definir_categorias_sem_alerta", { categorias: off }); $("#msg-cat").innerHTML = '<span class="ok">Salvo.</span>'; }
      catch (e) { $("#msg-cat").innerHTML = `<span class="erro">${esc(e.message)}</span>`; }
    });
    $("#sair").addEventListener("click", () => { senha = ""; gravarSenha(""); painel = null; telaLogin(); });
  }

  // ---------- roteamento ----------
  async function rotear() {
    if (!senha) return telaLogin();
    const h = location.hash || "#/";
    const novo = main.cloneNode(false); main.replaceWith(novo); main = novo;  // limpa ouvintes da tela anterior
    let m;
    try {
      if ((m = h.match(/^#\/c\/(\w+)/))) { desenharAbas(`#/c/${m[1]}`); await telaCategoria(m[1]); }
      else if ((m = h.match(/^#\/p\/(.+)/))) { desenharAbas(""); await telaProduto(decodeURIComponent(m[1])); }
      else if (h.startsWith("#/ajustes")) { desenharAbas("#/ajustes"); await telaAjustes(); }
      else { desenharAbas("#/"); await telaInicio(); }
      window.scrollTo(0, 0);
    } catch (e) {
      if (!senha) return telaLogin(e.message);
      main.innerHTML = `<p class="erro">${esc(e.message)}</p>`;
    }
  }
  window.addEventListener("hashchange", rotear);
  rotear();
})();
