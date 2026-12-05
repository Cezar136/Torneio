import unittest
from unittest.mock import patch

from markupsafe import escape

from app import app, avancar_confronto, codigo_anfitriao, criar_fase, iniciar_torneio, torneio


class TestTorneio(unittest.TestCase):
    def setUp(self):
        iniciar_torneio()

    def test_criacao_fase(self):
        criar_fase([{"nome": nome} for nome in "ABCD"])
        self.assertEqual(len(torneio["confrontos"]), 2)

    def test_avancar_confronto(self):
        criar_fase([{"nome": "A"}, {"nome": "B"}])
        torneio["confrontos"][0]["votos_esquerda"] = 5
        avancar_confronto()
        self.assertEqual(torneio["campeao"]["nome"], "A")

    def cliente(self, nome):
        cliente = app.test_client()
        cliente.get("/")
        self.enviar(cliente, "/", nome=nome)
        return cliente

    def enviar(self, cliente, rota, **campos):
        with cliente.session_transaction() as sessao:
            token = sessao["token"]
        return cliente.post(rota, data={"token": token, **campos})

    def iniciar(self, meta):
        anfitriao = app.test_client()
        anfitriao.get("/admin")
        self.enviar(anfitriao, "/admin", codigo=codigo_anfitriao)
        self.assertEqual(self.enviar(anfitriao, "/iniciar", max_votos=meta).status_code, 303)
        return anfitriao

    def test_espera_e_controles_do_anfitriao(self):
        jogador = self.cliente("Ana")
        self.assertEqual(jogador.get("/status").json, {"estado": "aguardando"})
        self.assertIn("Aguardando o anfitrião", jogador.get("/aguardando").text)
        self.assertEqual(self.enviar(jogador, "/iniciar", max_votos=5).status_code, 403)
        self.assertEqual(self.enviar(jogador, "/reiniciar").status_code, 403)
        self.assertEqual(jogador.post("/reiniciar").status_code, 400)
        anfitriao = self.iniciar(5)
        duelo = jogador.get("/status").json
        self.assertEqual(duelo["total"], 8)
        self.assertEqual(self.enviar(anfitriao, "/encerrar", duelo=duelo["id"]).status_code, 409)
        self.enviar(jogador, "/votar", duelo=duelo["id"], escolha="esquerda")
        self.assertEqual(self.enviar(jogador, "/encerrar", duelo=duelo["id"]).status_code, 403)
        resultado = self.enviar(anfitriao, "/encerrar", duelo=duelo["id"]).json
        self.assertEqual(resultado["placar"], {"esquerda": 1, "direita": 0})

    def test_chave_mostra_o_avanco_quando_o_duelo_termina(self):
        ana, bia = self.cliente("Ana"), self.cliente("Bia")
        self.assertIn("O torneio ainda não começou.", ana.get("/chave").text)
        self.iniciar(2)
        duelo = ana.get("/status").json["id"]
        nome = torneio["confrontos"][0]["esquerda"]["nome"]

        self.enviar(ana, "/votar", duelo=duelo, escolha="esquerda")
        em_votacao = ana.get("/chave").text
        self.assertEqual(em_votacao.count('aria-current="step"'), 1)
        self.assertEqual(em_votacao.count('class="chave-jogo indefinido"'), 14)
        self.assertNotIn('class="chave-jogo passou"', em_votacao)
        self.assertNotIn("placar", em_votacao)

        self.enviar(bia, "/votar", duelo=duelo, escolha="esquerda")
        depois = ana.get("/chave").text
        self.assertEqual(depois.count('class="chave-jogo indefinido"'), 13)
        self.assertEqual(depois.count('class="chave-jogo passou"'), 1)
        self.assertEqual(depois.count('class="chave-jogo eliminado"'), 1)
        self.assertEqual(depois.count(f'title="{escape(nome)}"'), 2)

    def test_troca_de_voto_e_resultado_ate_a_final(self):
        ana, bia = self.cliente("Ana"), self.cliente("Bia")
        anfitriao = self.iniciar(2)
        primeiro = ana.get("/status").json
        id_duelo = primeiro["id"]

        voto = self.enviar(ana, "/votar", duelo=id_duelo, escolha="esquerda").json
        self.assertEqual(voto["voto"], "esquerda")
        self.assertNotIn("placar", voto)
        self.assertIsNone(bia.get("/status").json["voto"])

        repetido = self.enviar(ana, "/votar", duelo=id_duelo, escolha="direita").json
        self.assertEqual(repetido["voto"], "esquerda")
        troca = self.enviar(ana, "/votar", duelo=id_duelo, escolha="direita", trocar="1").json
        self.assertEqual(troca["voto"], "direita")
        self.assertEqual(troca["recebidos"], 1)

        with patch("app.random.choice", return_value="esquerda"):
            revelacao = self.enviar(bia, "/votar", duelo=id_duelo, escolha="esquerda").json
        self.assertTrue(revelacao["empate"])
        self.assertEqual(revelacao["vencedor"], "esquerda")
        self.assertEqual(revelacao["placar"], {"esquerda": 1, "direita": 1})

        atrasado = self.enviar(ana, "/votar", duelo=id_duelo, escolha="direita")
        self.assertEqual(atrasado.status_code, 409)
        self.assertEqual(atrasado.json["estado"], "encerrado")
        self.assertEqual(ana.get("/status").json["recebidos"], 0)

        fases = {
            8: "Oitavas de final", 4: "Quartas de final", 2: "Semifinal", 1: "Grande final",
        }
        totais = [primeiro["total"]]
        for _ in range(14):
            atual = ana.get("/status").json
            totais.append(atual["total"])
            if atual["numero"] == 1:
                tela = ana.get("/votacao").text
                if atual["total"] == 1:
                    self.assertIn("<h1>Grande final</h1>", tela)
                    self.assertNotIn("Duelo 1 de 1", tela)
                    self.assertNotIn('class="segmentos"', tela)
                else:
                    self.assertIn(f'<p class="nome-fase">{fases[atual["total"]]}</p>', tela)
                    self.assertIn(f'<h1>Duelo 1 de {atual["total"]}</h1>', tela)
            self.enviar(ana, "/votar", duelo=atual["id"], escolha="direita")
            self.enviar(bia, "/votar", duelo=atual["id"], escolha="direita")

        self.assertEqual(totais, [8] * 8 + [4] * 4 + [2] * 2 + [1])
        self.assertEqual(ana.get("/votacao", follow_redirects=True).request.path, "/campeao")
        self.assertEqual(self.enviar(anfitriao, "/reiniciar").status_code, 303)
        self.assertEqual(ana.get("/status").json["estado"], "aguardando")


if __name__ == "__main__":
    unittest.main()
