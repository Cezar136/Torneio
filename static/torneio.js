"use strict";

async function lerEstado(url, opcoes) {
    const resposta = await fetch(url, { ...opcoes, cache: "no-store" });
    if (!resposta.ok && resposta.status !== 409) {
        throw new Error("Não foi possível carregar a votação.");
    }
    return resposta.json();
}

function acompanharEspera(tela) {
    const erro = tela.querySelector("[data-erro]");
    async function consultar() {
        try {
            const estado = await lerEstado(tela.dataset.status);
            if (estado.estado !== "aguardando") {
                location.replace(estado.estado === "campeao" ? tela.dataset.campeao : tela.dataset.votacao);
                return;
            }
            erro.hidden = true;
        } catch {
            erro.textContent = "Conexão interrompida. Tentando novamente…";
            erro.hidden = false;
        }
        setTimeout(consultar, 1200);
    }
    consultar();
}

function prepararChave(dialogo) {
    const abrir = document.querySelector("[data-abrir-chave]");
    const conteudo = dialogo.querySelector("[data-conteudo-chave]");
    const mensagem = dialogo.querySelector("[data-estado-chave]");
    let controle;
    let htmlAtual = "";

    async function atualizar(sinal) {
        try {
            const resposta = await fetch(dialogo.dataset.chave, { signal: sinal, cache: "no-store" });
            if (!resposta.ok) throw new Error("Não foi possível carregar a chave.");
            const html = await resposta.text();
            if (sinal.aborted) return;
            if (html !== htmlAtual) {
                conteudo.innerHTML = html;
                htmlAtual = html;
            }
            mensagem.hidden = true;
        } catch {
            if (sinal.aborted) return;
            mensagem.textContent = "Não foi possível atualizar a chave. Tentando novamente…";
            mensagem.hidden = false;
        }
        if (!sinal.aborted) setTimeout(() => {
            if (!sinal.aborted) atualizar(sinal);
        }, 1600);
    }

    abrir.addEventListener("click", () => {
        dialogo.showModal();
        controle = new AbortController();
        atualizar(controle.signal);
    });
    dialogo.addEventListener("close", () => controle?.abort());
}

function acompanharDuelo(arena) {
    const formulario = arena.querySelector("[data-form-voto]");
    const encerramento = arena.querySelector("[data-form-encerrar]");
    const botaoEncerrar = encerramento?.querySelector("button");
    const trocar = arena.querySelector("[data-trocar]");
    const mensagem = arena.querySelector("[data-mensagem]");
    const erro = arena.querySelector("[data-erro]");
    const cartoes = Array.from(arena.querySelectorAll("[data-lado]"));
    const segmento = arena.querySelector(".segmentos .atual");
    const dialogo = arena.querySelector("[data-chave]");
    const podeVotar = arena.dataset.podeVotar === "true";
    let estado = JSON.parse(document.getElementById("estado-inicial").textContent);
    const idDuelo = estado.id;
    const urlStatus = new URL(arena.dataset.status, location.href);
    urlStatus.searchParams.set("duelo", idDuelo);
    let enviando = false;
    let escolhendo = false;
    let saindo = false;
    let versao = 0;

    function atualizarTexto(elemento, texto) {
        if (elemento.textContent !== texto) elemento.textContent = texto;
    }

    function renderizar() {
        const fechado = estado.estado === "encerrado";
        for (const cartao of cartoes) {
            const lado = cartao.dataset.lado;
            const escolhido = estado.voto === lado;
            const ganhou = estado.vencedor === lado;
            cartao.classList.toggle("escolhido", escolhido && !fechado);
            cartao.classList.toggle("vencedor", ganhou && fechado);
            cartao.classList.toggle("apagado", fechado ? !ganhou : Boolean(estado.voto && !escolhido && !escolhendo));

            const botao = cartao.querySelector(".botao-voto");
            if (botao) {
                botao.hidden = fechado;
                botao.disabled = enviando || Boolean(estado.voto && (!escolhendo || escolhido));
                atualizarTexto(botao, escolhido ? "✓ Seu voto" : "Votar neste jogo");
            }
            const placar = cartao.querySelector("[data-placar]");
            placar.hidden = !fechado;
            if (fechado) {
                const votos = estado.placar[lado];
                placar.textContent = ganhou ? `${votos} · Vencedor` : String(votos);
            }
        }

        if (trocar) {
            trocar.hidden = fechado || !estado.voto;
            trocar.disabled = enviando;
            atualizarTexto(trocar, escolhendo ? "Cancelar troca" : "Trocar voto");
        }
        if (botaoEncerrar) {
            botaoEncerrar.hidden = fechado;
            botaoEncerrar.disabled = enviando || !estado.recebidos;
        }

        const faltam = estado.faltam === 1 ? "Falta 1 voto" : `Faltam ${estado.faltam} votos`;
        let texto = faltam + " para encerrar o duelo.";
        if (enviando) {
            texto = "Registrando…";
        } else if (fechado) {
            const nome = cartoes.find(cartao => cartao.dataset.lado === estado.vencedor).querySelector("h2").textContent;
            const resultado = estado.empate ? `Empate. ${nome} avança por sorteio.` : `${nome} venceu o duelo!`;
            texto = estado.voto ? `Voto registrado · ${resultado}` : resultado;
        } else if (escolhendo) {
            texto = "Escolha o outro jogo para trocar seu voto.";
        } else if (estado.voto) {
            texto = `Voto registrado · ${texto}`;
        }
        atualizarTexto(mensagem, texto);
    }

    function avancar(url) {
        if (dialogo?.open) {
            dialogo.addEventListener("close", () => location.replace(url), { once: true });
        } else {
            location.replace(url);
        }
    }

    function aplicar(proximo) {
        if (saindo) return;
        if (proximo.id !== idDuelo) {
            saindo = true;
            avancar(proximo.estado === "campeao" ? arena.dataset.campeao : arena.dataset.votacao);
            return;
        }
        estado = proximo;
        renderizar();
        if (estado.estado === "encerrado") {
            saindo = true;
            segmento?.classList.replace("atual", "completo");
            setTimeout(() => avancar(arena.dataset.votacao), 1000);
        }
    }

    async function enviar(form, escolha) {
        if (enviando || saindo) return;
        enviando = true;
        versao += 1;
        erro.hidden = true;
        renderizar();
        const dados = new FormData(form);
        if (escolha) {
            dados.set("escolha", escolha);
            if (escolhendo) dados.set("trocar", "1");
        }
        try {
            const proximo = await lerEstado(form.action, { method: "POST", body: dados });
            escolhendo = false;
            enviando = false;
            aplicar(proximo);
        } catch {
            enviando = false;
            erro.textContent = "Não deu para confirmar a ação. Confira a conexão e tente novamente.";
            erro.hidden = false;
            renderizar();
        }
    }

    async function consultar() {
        if (saindo) return;
        if (!enviando) {
            const revisao = versao;
            try {
                const proximo = await lerEstado(urlStatus);
                if (revisao === versao && !enviando) {
                    const mudouVoto = proximo.voto !== estado.voto;
                    if (erro.dataset.conexao === "perdida") {
                        delete erro.dataset.conexao;
                        erro.hidden = true;
                    }
                    if (mudouVoto || proximo.estado !== "aberto") {
                        escolhendo = false;
                        erro.hidden = true;
                    }
                    aplicar(proximo);
                }
            } catch {
                if (revisao === versao) {
                    erro.dataset.conexao = "perdida";
                    erro.textContent = "Conexão interrompida. Tentando novamente…";
                    erro.hidden = false;
                }
            }
        }
        if (!saindo) setTimeout(consultar, 850);
    }

    formulario.addEventListener("submit", evento => {
        evento.preventDefault();
        if (podeVotar && evento.submitter) enviar(formulario, evento.submitter.value);
    });
    trocar?.addEventListener("click", () => {
        escolhendo = !escolhendo;
        renderizar();
        if (escolhendo) formulario.querySelector(".botao-voto:enabled")?.focus();
    });
    encerramento?.addEventListener("submit", evento => {
        evento.preventDefault();
        enviar(encerramento);
    });

    renderizar();
    consultar();
}

const espera = document.querySelector("[data-espera]");
const arena = document.querySelector("[data-arena]");
const confetes = document.querySelector("[data-confetes]");
const chave = document.querySelector("[data-chave]");

if (espera) acompanharEspera(espera);
if (chave) prepararChave(chave);
if (arena) acompanharDuelo(arena);
if (confetes && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
    const cores = ["#ffc36b", "#78e8bd", "#ccadff", "#f7f5ee"];
    for (let indice = 0; indice < 30; indice += 1) {
        const pedaço = document.createElement("i");
        pedaço.style.setProperty("--x", `${Math.random() * 100}%`);
        pedaço.style.setProperty("--cor", cores[indice % cores.length]);
        pedaço.style.setProperty("--tempo", `${1.6 + Math.random() * 1.1}s`);
        pedaço.style.setProperty("--atraso", `${Math.random() * 0.75}s`);
        confetes.append(pedaço);
    }
}
