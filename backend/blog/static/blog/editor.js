/* Editor do blog (painel). Sem JavaScript, o formulário mostra o texto com
 * HTML num campo comum. Com ele, vira uma área editável com uma barra de
 * formatação. O HTML que sai daqui é limpo de novo no servidor
 * (blog/html.py), então nada do que o navegador manda é confiado.
 */
(function () {
  "use strict";

  var form = document.querySelector("[data-editor]");
  if (!form) return;

  var area = form.querySelector("[data-editor-area]");
  var campo = form.querySelector("[data-editor-campo]");
  var barra = form.querySelector("[data-editor-barra]");
  var status = form.querySelector("[data-editor-status]");
  var painelLink = form.querySelector("[data-link-painel]");
  var painelImagem = form.querySelector("[data-imagem-painel]");
  var csrf = form.querySelector("[name=csrfmiddlewaretoken]").value;
  var textoAjuda = status.textContent;
  var selecaoGuardada = null;

  // A área já chega preenchida pelo servidor com o HTML limpo (filtro
  // html_limpo); o texto do campo nunca é reinterpretado como HTML aqui.
  campo.hidden = true;
  area.hidden = false;
  barra.hidden = false;
  document.execCommand("defaultParagraphSeparator", false, "p");

  function avisar(mensagem) {
    status.textContent = mensagem || textoAjuda;
  }

  function guardarSelecao() {
    var sel = window.getSelection();
    if (sel.rangeCount && area.contains(sel.anchorNode)) {
      selecaoGuardada = sel.getRangeAt(0).cloneRange();
    } else {
      selecaoGuardada = null;
    }
  }

  function restaurarSelecao() {
    area.focus();
    if (!selecaoGuardada) return;
    var sel = window.getSelection();
    sel.removeAllRanges();
    sel.addRange(selecaoGuardada);
  }

  function escapar(texto) {
    var div = document.createElement("div");
    div.textContent = texto;
    return div.innerHTML.replace(/"/g, "&quot;");
  }

  // Clicar num botão da barra não pode tirar o foco do texto, senão a
  // formatação perde a seleção.
  barra.addEventListener("mousedown", function (evento) {
    if (evento.target.closest("button")) evento.preventDefault();
  });

  barra.addEventListener("click", function (evento) {
    var botao = evento.target.closest("button");
    if (!botao) return;
    area.focus();
    if (botao.hasAttribute("data-comando")) {
      document.execCommand(botao.getAttribute("data-comando"), false, null);
    } else if (botao.hasAttribute("data-bloco")) {
      document.execCommand("formatBlock", false, "<" + botao.getAttribute("data-bloco") + ">");
    } else if (botao.hasAttribute("data-link")) {
      guardarSelecao();
      painelImagem.hidden = true;
      painelLink.hidden = false;
      painelLink.querySelector("[data-link-endereco]").focus();
    } else if (botao.hasAttribute("data-imagem")) {
      guardarSelecao();
      painelLink.hidden = true;
      painelImagem.hidden = false;
      painelImagem.querySelector("[data-imagem-descricao]").focus();
    }
  });

  // --- Link -------------------------------------------------------------------
  function fecharLink() {
    painelLink.hidden = true;
    painelLink.querySelector("[data-link-endereco]").value = "";
  }

  function inserirLink() {
    var endereco = painelLink.querySelector("[data-link-endereco]").value.trim();
    if (!/^(https?:\/\/|mailto:)/i.test(endereco)) {
      avisar("O link precisa começar com https:// ou http://.");
      return;
    }
    restaurarSelecao();
    var sel = window.getSelection();
    if (sel.isCollapsed) {
      // Sem texto selecionado, o próprio endereço vira o texto do link.
      document.execCommand("insertHTML", false, '<a href="' + escapar(endereco) + '">' + escapar(endereco) + "</a>");
    } else {
      document.execCommand("createLink", false, endereco);
    }
    fecharLink();
    avisar();
  }

  painelLink.querySelector("[data-link-inserir]").addEventListener("click", inserirLink);
  painelLink.querySelector("[data-link-cancelar]").addEventListener("click", function () {
    fecharLink();
    restaurarSelecao();
  });
  painelLink.querySelector("[data-link-endereco]").addEventListener("keydown", function (evento) {
    if (evento.key === "Enter") { evento.preventDefault(); inserirLink(); }
    if (evento.key === "Escape") { fecharLink(); restaurarSelecao(); }
  });

  // --- Imagem -----------------------------------------------------------------
  var arquivo = painelImagem.querySelector("[data-imagem-arquivo]");
  var descricao = painelImagem.querySelector("[data-imagem-descricao]");

  function fecharImagem() {
    painelImagem.hidden = true;
    descricao.value = "";
    arquivo.value = "";
  }

  painelImagem.querySelector("[data-imagem-cancelar]").addEventListener("click", function () {
    fecharImagem();
    restaurarSelecao();
  });

  arquivo.addEventListener("change", function () {
    if (!arquivo.files.length) return;
    var dados = new FormData();
    dados.append("imagem", arquivo.files[0]);
    var alt = descricao.value.trim();
    avisar("Enviando a imagem…");
    fetch(form.getAttribute("data-url-imagem"), {
      method: "POST",
      headers: { "X-CSRFToken": csrf, "Accept": "application/json" },
      body: dados,
      credentials: "same-origin",
    })
      .then(function (resposta) {
        return resposta.json().then(function (json) {
          if (!resposta.ok) throw new Error(json.detail || "Não foi possível enviar a imagem.");
          return json;
        });
      })
      .then(function (json) {
        restaurarSelecao();
        document.execCommand("insertHTML", false, '<p><img src="' + escapar(json.url) + '" alt="' + escapar(alt) + '"></p>');
        fecharImagem();
        avisar("Imagem inserida.");
      })
      .catch(function (erro) {
        avisar(erro.message || "Não foi possível enviar a imagem.");
      });
  });

  // --- Envio ------------------------------------------------------------------
  form.addEventListener("submit", function () {
    campo.value = area.innerHTML;
  });
})();
