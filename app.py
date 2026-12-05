import json
import os
import random
import secrets
from pathlib import Path
from threading import RLock

from flask import Flask, abort, jsonify, redirect, render_template, request, session, url_for

app = Flask(__name__)
app.secret_key = os.environ.get("TORNEIO_SECRET_KEY") or secrets.token_hex(32)
arquivo_senha = Path(app.root_path, ".senha-anfitriao")
senha_local = arquivo_senha.read_text(encoding="utf-8").strip() if arquivo_senha.is_file() else ""
senha_configurada = senha_local or os.environ.get("TORNEIO_CODIGO_ANFITRIAO")
codigo_anfitriao = senha_configurada or secrets.token_urlsafe(12)

torneio = {}
trava = RLock()
LADOS = ("esquerda", "direita")
FASES = {8: "Oitavas de final", 4: "Quartas de final", 2: "Semifinal", 1: "Grande final"}


def iniciar_torneio():
    with Path(app.root_path, "participantes.json").open(encoding="utf-8") as arquivo:
        participantes = json.load(arquivo)

    for jogo in participantes:
        jogo.setdefault("imagem", jogo["nome"] + ".png")

    if len(participantes) < 2:
        raise ValueError("O torneio precisa de pelo menos dois jogos.")

    tamanho = next(n for n in (16, 8, 4, 2) if n <= len(participantes))
    torneio.clear()
    torneio.update(max_votos=5, iniciado=False, campeao=None, resultados={})
    criar_fase(random.sample(participantes, tamanho))


def criar_fase(lista_participantes):
    torneio["confrontos"] = [
        {
            "id": secrets.token_hex(12),
            "numero": numero,
            "total": len(lista_participantes) // 2,
            "esquerda": esquerda,
            "direita": direita,
            "votos_esquerda": 0,
            "votos_direita": 0,
            "votaram": {},
        }
        for numero, (esquerda, direita) in enumerate(
            zip(lista_participantes[::2], lista_participantes[1::2]), start=1
        )
    ]
    torneio["confronto_atual"] = 0
    torneio["vencedores"] = []
    torneio["fase"] = len(lista_participantes)


def confronto_atual():
    return torneio["confrontos"][torneio["confronto_atual"]]


def avancar_confronto():
    confronto = confronto_atual()
    esquerda, direita = confronto["votos_esquerda"], confronto["votos_direita"]
    empate = esquerda == direita
    if empate:
        lado = random.choice(LADOS)
    else:
        lado = "esquerda" if esquerda > direita else "direita"

    confronto.update(vencedor=lado, empate=empate)
    torneio["resultados"][confronto["id"]] = confronto
    torneio["vencedores"].append(confronto[lado])

    if torneio["confronto_atual"] + 1 < len(torneio["confrontos"]):
        torneio["confronto_atual"] += 1
    elif len(torneio["vencedores"]) == 1:
        torneio["campeao"] = confronto[lado]
    else:
        criar_fase(torneio["vencedores"])


@app.context_processor
def formulario():
    return {"token": session.setdefault("token", secrets.token_hex(24))}


@app.before_request
def validar_formulario():
    if request.method == "POST":
        esperado = session.get("token", "")
        recebido = request.form.get("token", "")
        if not esperado or not secrets.compare_digest(esperado.encode(), recebido.encode()):
            abort(400)


@app.after_request
def sem_cache_de_estado(resposta):
    if request.endpoint != "static":
        resposta.headers["Cache-Control"] = "no-store"
    return resposta


def estado_do_duelo(id_duelo=None):
    if not torneio["iniciado"]:
        return {"estado": "aguardando"}

    confronto = torneio["resultados"].get(id_duelo)
    if confronto is None:
        if torneio["campeao"]:
            return {"estado": "campeao"}
        confronto = confronto_atual()

    voto = confronto["votaram"].get(session.get("eleitor"))
    dados = {
        "estado": "aberto",
        "id": confronto["id"],
        "numero": confronto["numero"],
        "total": confronto["total"],
        "voto": voto,
        "recebidos": len(confronto["votaram"]),
        "faltam": max(0, torneio["max_votos"] - len(confronto["votaram"])),
    }
    if "vencedor" in confronto:
        dados.update(
            estado="encerrado",
            placar={lado: confronto[f"votos_{lado}"] for lado in LADOS},
            empate=confronto["empate"],
            vencedor=confronto["vencedor"],
        )
    return dados


@app.get("/chave")
def chave():
    with trava:
        if not torneio["iniciado"]:
            return render_template("chave.html")

        duelos = {
            (duelo["total"], duelo["numero"]): duelo
            for duelo in (*torneio["resultados"].values(), *torneio["confrontos"])
        }
        total_inicial = max(total for total, _ in duelos)
        campeao = torneio["campeao"]
        atual = None if campeao else confronto_atual()["id"]
        fases = []

        for total, nome in FASES.items():
            if total > total_inicial:
                continue
            confrontos = []
            for numero in range(1, total + 1):
                duelo = duelos.get((total, numero))
                if duelo:
                    jogos = [duelo[lado] for lado in LADOS]
                    vencedor = duelo.get("vencedor")
                    em_votacao = duelo["id"] == atual
                else:
                    jogos = []
                    for posicao in (2 * numero - 1, 2 * numero):
                        anterior = duelos.get((total * 2, posicao), {})
                        lado = anterior.get("vencedor")
                        jogos.append(anterior[lado] if lado else None)
                    vencedor = None
                    em_votacao = False
                confrontos.append({"jogos": jogos, "vencedor": vencedor, "atual": em_votacao})
            fases.append({"nome": nome, "confrontos": confrontos})

        return render_template("chave.html", fases=fases, campeao=campeao, lados=LADOS)


@app.route("/", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        nome = " ".join(request.form.get("nome", "").split())
        if not 1 <= len(nome) <= 40:
            return render_template("login.html", erro="Use um nome de 1 a 40 caracteres."), 400
        session["nome"] = nome
        session["eleitor"] = nome.casefold()
        return redirect(url_for("aguardando"), code=303)
    return render_template("login.html")


@app.get("/aguardando")
def aguardando():
    if "eleitor" not in session:
        return redirect(url_for("login"))
    with trava:
        if torneio["iniciado"]:
            return redirect(url_for("votacao"))
    return render_template("aguardando.html")


@app.route("/admin", methods=["GET", "POST"])
def admin():
    erro = None
    if request.method == "POST":
        codigo = request.form.get("codigo", "")
        if secrets.compare_digest(codigo.encode(), codigo_anfitriao.encode()):
            session["admin"] = True
            return redirect(url_for("admin"), code=303)
        erro = "Senha do anfitrião incorreta."

    with trava:
        return render_template("admin.html", erro=erro, iniciado=torneio["iniciado"])


@app.post("/iniciar")
def iniciar():
    if not session.get("admin"):
        abort(403)
    max_votos = request.form.get("max_votos", type=int)
    with trava:
        if torneio["iniciado"]:
            return redirect(url_for("votacao"), code=303)
        if max_votos is None or max_votos < 1:
            return render_template(
                "admin.html", iniciado=False, erro="Informe uma meta de pelo menos um voto."
            ), 400
        torneio.update(max_votos=max_votos, iniciado=True)
    return redirect(url_for("votacao"), code=303)


@app.post("/reiniciar")
def reiniciar():
    if not session.get("admin"):
        abort(403)
    with trava:
        if torneio["campeao"]:
            iniciar_torneio()
    return redirect(url_for("admin"), code=303)


@app.get("/votacao")
def votacao():
    if "eleitor" not in session and not session.get("admin"):
        return redirect(url_for("login"))
    with trava:
        estado = estado_do_duelo()
        if estado["estado"] != "aberto":
            return redirect(url_for(estado["estado"]))
        return render_template(
            "votacao.html", confronto=confronto_atual(), estado=estado,
            fase=FASES[estado["total"]], lados=LADOS, pode_votar="eleitor" in session,
        )


@app.get("/campeao")
def campeao():
    with trava:
        if not torneio["campeao"]:
            return redirect(url_for("votacao"))
        final = confronto_atual()
        return render_template("campeao.html", campeao=torneio["campeao"], final=final)


@app.post("/votar")
def votar():
    if "eleitor" not in session:
        abort(403)
    escolha = request.form.get("escolha")
    if escolha not in LADOS:
        abort(400)

    id_duelo = request.form.get("duelo")
    leitor = session["eleitor"]
    with trava:
        if not torneio["iniciado"] or torneio["campeao"] or confronto_atual()["id"] != id_duelo:
            return jsonify(estado_do_duelo(id_duelo)), 409

        confronto = confronto_atual()
        anterior = confronto["votaram"].get(leitor)
        if anterior != escolha and (not anterior or request.form.get("trocar") == "1"):
            if anterior:
                confronto[f"votos_{anterior}"] -= 1
            confronto["votaram"][leitor] = escolha
            confronto[f"votos_{escolha}"] += 1
            if len(confronto["votaram"]) >= torneio["max_votos"]:
                avancar_confronto()
        return jsonify(estado_do_duelo(id_duelo))


@app.post("/encerrar")
def encerrar():
    if not session.get("admin"):
        abort(403)
    id_duelo = request.form.get("duelo")
    with trava:
        estado = estado_do_duelo()
        if estado["estado"] != "aberto" or estado["id"] != id_duelo or not estado["recebidos"]:
            return jsonify(estado_do_duelo(id_duelo)), 409
        avancar_confronto()
        return jsonify(estado_do_duelo(id_duelo))


@app.get("/status")
def status():
    with trava:
        return jsonify(estado_do_duelo(request.args.get("duelo")))


iniciar_torneio()

if __name__ == "__main__":
    if not senha_configurada:
        print(f"Senha temporária do anfitrião: {codigo_anfitriao}", flush=True)
    app.run(host="0.0.0.0", port=5000)
