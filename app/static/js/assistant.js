/* ───────────────────────────────────────────────────────────────────────────
   Nova — Assistente de IA (motor reutilizável)
   API global: window.AIAssistant
     .start(feature)          inicia o roteiro de boas-vindas de uma aba
     .say(text, {accent})     enfileira uma mensagem (com efeito de digitação)
     .think(bool)             liga/desliga o estado "pensando" do orb
     .actions([{label,target}]) renderiza chips de ação (target = seletor p/ rolar)
     .open() / .minimize() / .toggle()
   Cada aba só precisa: incluir _assistant.html e chamar AIAssistant.start('reel').
   ─────────────────────────────────────────────────────────────────────────── */
(function () {
  "use strict";

  if (window.AIAssistant) return;   // blinda contra dupla inicialização (se incluído 2x)

  // ── Roteiros por funcionalidade ──────────────────────────────────────────
  var SCRIPTS = {
    reel: {
      name: "Nova", tag: "Editora de IA",
      intro: [
        "👋 Opa! Eu sou a <strong>Nova</strong>, sua editora de IA.",
        "✂️ Aqui eu pego seus clipes crus e monto um corte <strong>vertical (9:16)</strong> que prende a audiência.",
        "🔇 Eu corto as pausas, ⚡ acelero o ritmo e 💬 legendo a sua fala — tudo sozinha.",
        "📁 Arrasta seus vídeos pra cá, escolhe o look e manda ver. Bora? 🚀"
      ],
      actions: [{ label: "📁 Adicionar clipes", target: "#drop" }]
    },
    documentary: {
      name: "Nova", tag: "Diretora de IA",
      intro: [
        "👋 E aí! <strong>Nova</strong> na área. 🎬",
        "🎞️ Aqui eu transformo suas fotos e vídeos num <strong>documentário narrado</strong> — eu escrevo o roteiro, narro e edito.",
        "👀 Eu <em>olho</em> o seu material, leio as faixas e datas, e te mostro o que entendi antes de gerar.",
        "📸 Sobe seu material e me conta o tema. O resto é comigo. ✨"
      ],
      actions: [{ label: "📁 Enviar material", target: "#drop" }]
    },
    studio: {
      name: "Nova", tag: "Criadora de IA",
      intro: [
        "👋 Oi! Eu sou a <strong>Nova</strong>. 🎬",
        "✨ Esse é o <strong>Studio</strong>: me dá um tema e eu crio o roteiro, a voz e o vídeo pra você.",
        "Escreve o tema aí e bora criar! 🚀"
      ]
    },
    factory: {
      name: "Nova", tag: "Gerente de Canal",
      intro: [
        "👋 <strong>Nova</strong> aqui! 🏭",
        "🏭 No <strong>Channel Factory</strong> eu produzo vídeos em série, no piloto automático, pro seu canal.",
        "Configura a série e deixa comigo. ⚙️"
      ]
    },
    pipeline: {
      name: "Nova", tag: "Piloto Automático",
      intro: [
        "👋 Oi! 🤖",
        "🤖 O <strong>Pipeline Autônomo</strong> faz tudo sozinho: acha a tendência → cria → publica → aprende.",
        "É só ligar e acompanhar os resultados. 📈"
      ]
    },
    dashboard: {
      name: "Nova", tag: "Analista de IA",
      intro: [
        "👋 <strong>Nova</strong> na área. 📊",
        "📊 Aqui você vê como seus vídeos estão performando — eu destaco o que realmente importa."
      ]
    },
    channel: {
      name: "Nova", tag: "Estrategista de IA",
      intro: [
        "👋 Oi! 🧠",
        "🧠 No <strong>Channel Intelligence</strong> eu analiso seu canal e sugiro o que postar pra crescer mais rápido."
      ]
    },
    gallery: {
      name: "Nova", tag: "Sua Biblioteca",
      intro: [
        "👋 <strong>Nova</strong>! 🖼️",
        "🖼️ Aqui ficam todos os seus vídeos. Baixa, publica ou reaproveita quando quiser. ♻️"
      ]
    },
    billing: {
      name: "Nova", tag: "Planos & Conta",
      intro: [
        "👋 Oi! 💳",
        "💳 Aqui você gerencia seu plano. Qualquer dúvida sobre o que cada um inclui, é só me chamar. 😉"
      ]
    },
    developer: {
      name: "Nova", tag: "Portal Dev",
      intro: [
        "👋 <strong>Nova</strong> aqui! 🔑",
        "🔑 Portal do desenvolvedor: suas chaves de API pra integrar o Video AI no seu próprio sistema. 🧩"
      ]
    },
    admin: {
      name: "Nova", tag: "Painel Admin",
      intro: [
        "👋 Oi, chefe. 🛡️",
        "🛡️ Painel de administração: usuários, métricas e controles. Cuidado com os botões. 😅"
      ]
    },
    onboarding: {
      name: "Nova", tag: "Boas-vindas",
      intro: [
        "👋 Seja bem-vindo! Eu sou a <strong>Nova</strong>. 🎉",
        "🎉 Vou te ajudar a dar os primeiros passos por aqui. Vamos juntos!"
      ]
    },
    acquisition: {
      name: "Nova", tag: "Crescimento",
      intro: [
        "👋 <strong>Nova</strong>! 🚀",
        "🚀 Aqui você acompanha o crescimento e a aquisição de usuários. Bora atrair mais gente."
      ]
    },
    generic: {
      name: "Nova", tag: "Assistente de IA",
      intro: ["👋 Oi! Sou a <strong>Nova</strong>. Tô aqui pra te ajudar nessa etapa. 🤖"]
    }
  };

  // mapeia a URL → funcionalidade (prefixo mais longo vence)
  var PATH_FEATURE = {
    "/app": "studio",
    "/documentario": "documentary",
    "/reel": "reel",
    "/factory": "factory",
    "/pipeline": "pipeline",
    "/dashboard": "dashboard",
    "/channel-intelligence": "channel",
    "/video/gallery": "gallery",
    "/billing": "billing",
    "/developer": "developer",
    "/admin": "admin",
    "/onboarding": "onboarding",
    "/acquisition": "acquisition"
  };

  function featureForPath(path) {
    path = (path || "/").replace(/\/+$/, "") || "/";
    if (PATH_FEATURE[path]) return PATH_FEATURE[path];
    var best = null;
    Object.keys(PATH_FEATURE).forEach(function (k) {
      if (k !== "/app" && path.indexOf(k) === 0 && (!best || k.length > best.length)) best = k;
    });
    return best ? PATH_FEATURE[best] : null;
  }

  var el = {}, queue = [], busy = false, started = false;

  // ── Construção do DOM (uma vez) ────────────────────────────────────────────
  function orbMarkup() {
    return '<div class="ai-orb__stage">' +
             '<div class="ai-orb__ring ai-orb__ring--a"></div>' +
             '<div class="ai-orb__ring ai-orb__ring--b"></div>' +
             '<div class="ai-orb__ring ai-orb__ring--c"></div>' +
             '<div class="ai-orb__core"></div>' +
           '</div>';
  }

  function build() {
    if (el.root) return;
    var root = document.createElement("div");
    root.className = "ai-asst is-min";
    root.innerHTML =
      '<div class="ai-panel" role="dialog" aria-label="Assistente Nova">' +
        '<div class="ai-panel__head">' +
          '<div class="ai-panel__avatar ai-orb" style="width:30px;height:30px">' + orbMarkup() + '</div>' +
          '<div>' +
            '<div class="ai-panel__name" data-ai="name">Nova</div>' +
            '<div class="ai-panel__tag" data-ai="tag">Assistente de IA</div>' +
          '</div>' +
          '<div class="ai-panel__status">online</div>' +
          '<button class="ai-panel__close" aria-label="Minimizar" data-ai="close">✕</button>' +
        '</div>' +
        '<div class="ai-panel__body" data-ai="body"></div>' +
        '<div class="ai-panel__actions" data-ai="actions"></div>' +
      '</div>' +
      '<div class="ai-orb" data-ai="orb" role="button" tabindex="0" aria-label="Abrir assistente">' +
        orbMarkup() +
        '<span class="ai-orb__dot"></span>' +
      '</div>';
    document.body.appendChild(root);

    el.root = root;
    el.panel = root.querySelector(".ai-panel");
    el.body = root.querySelector('[data-ai="body"]');
    el.actions = root.querySelector('[data-ai="actions"]');
    el.name = root.querySelector('[data-ai="name"]');
    el.tag = root.querySelector('[data-ai="tag"]');
    el.orb = root.querySelector('[data-ai="orb"]');
    el.close = root.querySelector('[data-ai="close"]');

    el.orb.addEventListener("click", open);
    el.orb.addEventListener("keydown", function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(); } });
    el.close.addEventListener("click", minimize);
  }

  // ── Estados ────────────────────────────────────────────────────────────────
  function open() {
    el.root.classList.remove("is-min", "has-unread");
    el.body.scrollTop = el.body.scrollHeight;
  }
  function minimize() { el.root.classList.add("is-min"); }
  function toggle() { el.root.classList.contains("is-min") ? open() : minimize(); }
  function think(on) { el.root.classList.toggle("is-thinking", !!on); }

  function notifyIfMin() {
    if (el.root.classList.contains("is-min")) el.root.classList.add("has-unread");
  }

  // ── Fila de mensagens com efeito de digitação ────────────────────────────────
  function enqueue(job) { queue.push(job); if (!busy) drain(); }

  function drain() {
    if (!queue.length) { busy = false; think(false); return; }
    busy = true;
    var job = queue.shift();
    think(true);
    showTyping().then(function () {
      return typeMessage(job.text, job.accent);
    }).then(function () {
      notifyIfMin();
      drain();
    });
  }

  function showTyping() {
    var wait = 480 + Math.random() * 420;
    var t = document.createElement("div");
    t.className = "ai-msg";
    t.innerHTML = '<span class="ai-typing"><span></span><span></span><span></span></span>';
    el.body.appendChild(t);
    el.body.scrollTop = el.body.scrollHeight;
    return new Promise(function (res) {
      setTimeout(function () { t.remove(); res(); }, wait);
    });
  }

  // Digita caractere a caractere (Array.from = seguro p/ emoji multi-byte).
  // Suporta tags simples (<strong>/<em>): a string é dividida em tokens e os
  // caracteres de texto entram um a um; as tags entram inteiras.
  function typeMessage(html, accent) {
    var bubble = document.createElement("div");
    bubble.className = "ai-msg" + (accent ? " ai-msg--accent" : "");
    el.body.appendChild(bubble);
    el.body.scrollTop = el.body.scrollHeight;

    var tokens = tokenize(html);
    var i = 0;
    think(false);
    return new Promise(function (res) {
      (function step() {
        if (i >= tokens.length) { res(); return; }
        bubble.innerHTML += tokens[i++];
        el.body.scrollTop = el.body.scrollHeight;
        setTimeout(step, 16);
      })();
    });
  }

  // quebra em tokens: tags HTML inteiras + caracteres (code points) de texto
  function tokenize(html) {
    var out = [], i = 0;
    while (i < html.length) {
      if (html[i] === "<") {
        var end = html.indexOf(">", i);
        if (end === -1) { out.push(html.slice(i)); break; }
        out.push(html.slice(i, end + 1));
        i = end + 1;
      } else {
        var next = html.indexOf("<", i);
        if (next === -1) next = html.length;
        var chunk = html.slice(i, next);
        Array.from(chunk).forEach(function (ch) { out.push(ch); });
        i = next;
      }
    }
    return out;
  }

  // ── Ações (chips) ────────────────────────────────────────────────────────────
  function renderActions(list) {
    el.actions.innerHTML = "";
    (list || []).forEach(function (a) {
      var chip = document.createElement("button");
      chip.type = "button";
      chip.className = "ai-chip";
      chip.innerHTML = a.label;
      chip.addEventListener("click", function () {
        if (typeof a.onClick === "function") a.onClick();
        if (a.target) {
          var node = document.querySelector(a.target);
          if (node) {
            node.scrollIntoView({ behavior: "smooth", block: "center" });
            node.classList.add("ai-flash");
            setTimeout(function () { node.classList.remove("ai-flash"); }, 900);
          }
        }
      });
      el.actions.appendChild(chip);
    });
  }

  // ── API pública ───────────────────────────────────────────────────────────────
  var API = {
    start: function (feature) {
      build();
      var s = SCRIPTS[feature] || SCRIPTS.generic;
      el.name.textContent = s.name;
      el.tag.textContent = s.tag;
      // abre na 1ª vez por funcionalidade nesta sessão; senão começa minimizado
      var seen = false;
      try { seen = sessionStorage.getItem("ai_seen_" + feature) === "1"; } catch (e) {}
      if (seen) { minimize(); } else { open(); try { sessionStorage.setItem("ai_seen_" + feature, "1"); } catch (e) {} }
      if (!started) {
        started = true;
        (s.intro || []).forEach(function (m, idx) { enqueue({ text: m, accent: idx === 0 }); });
        if (s.actions) {
          // mostra os chips só depois que as mensagens terminam
          var check = setInterval(function () {
            if (!busy && !queue.length) { clearInterval(check); renderActions(s.actions); }
          }, 200);
        }
      }
      return API;
    },
    say: function (text, opts) { build(); enqueue({ text: text, accent: opts && opts.accent }); notifyIfMin(); return API; },
    think: function (on) { build(); think(on); return API; },
    actions: function (list) { build(); renderActions(list); return API; },
    open: function () { build(); open(); return API; },
    minimize: function () { build(); minimize(); return API; },
    toggle: function () { build(); toggle(); return API; },
    // inicia automaticamente o roteiro da aba conforme a URL atual
    autostart: function () {
      var f = featureForPath(location.pathname);
      if (f) API.start(f);
      return API;
    }
  };

  window.AIAssistant = API;

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", build);
  } else {
    build();
  }
})();
