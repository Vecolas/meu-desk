"""Troca entre host e ajudante quando o PC bloqueia, com o bloqueio SIMULADO.

O ajudante roda em outro processo, como usuario comum, capturando a area normal e
gravando a entrada em vez de injetar. O canal e o de verdade, com outro nome.
NAO prova: que o SYSTEM captura e digita na tela de bloqueio real. Isso so se ve bloqueando o PC.
"""
import asyncio
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest import mock

from aiohttp import web

from meudesk import canal, config, entrada, sessao, tela

canal.NOME = rf"\\.\pipe\MeuDesk-teste-{os.environ.get('MD_TESTE') or os.getpid()}"


def ser_ajudante(registro: str) -> None:
    from meudesk import ajudante
    canal.PERMISSAO = "D:P(A;;GA;;;WD)"  # sem dono SYSTEM: usuario comum nao pode declarar
    arq = open(registro, "w", buffering=1)
    entrada._enviar = lambda *evs: [arq.write(json.dumps([e.u.ki.scan, e.u.ki.flags]) + "\n") for e in evs if e.tipo]
    tela.ativar_dpi()
    ajudante.atender_sempre()


class Ws:
    """O bastante de um WebSocket para a Sessao."""

    def __init__(self):
        self.entra, self.quadros, self.textos = asyncio.Queue(), [], []

    def __aiter__(self):
        return self

    async def __anext__(self):
        m = await self.entra.get()
        if m is None:
            raise StopAsyncIteration
        return SimpleNamespace(type=web.WSMsgType.TEXT, data=json.dumps(m))

    async def send_bytes(self, b):
        self.quadros.append(b)
        self.entra.put_nowait(["ack", int.from_bytes(b[2:6], "little"), 0])

    async def send_str(self, s):
        self.textos.append(json.loads(s))


async def ate(cond, prazo=12):
    fim = time.monotonic() + prazo
    while time.monotonic() < fim:
        if cond():
            return True
        await asyncio.sleep(0.05)
    return False


class Bloqueio(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.registro = os.path.join(self.pasta.name, "r.jsonl")
        self.proc = None
        self.addCleanup(self.pasta.cleanup)
        self.addCleanup(self.matar)

    def abrir(self):
        self.proc = subprocess.Popen([sys.executable, "-m", "testes.teste_bloqueio", "ajudante", self.registro],
                                     env={**os.environ, "MD_TESTE": str(os.getpid())})

    def matar(self):
        if self.proc:
            # O python do venv e um lancador: matar so ele deixaria o filho vivo.
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(self.proc.pid)], capture_output=True)
            self.proc.wait()
            self.proc = None

    def teclas(self):
        try:
            with open(self.registro) as f:
                return [json.loads(x) for x in f]
        except FileNotFoundError:
            return []

    def test_recusa_pipe_que_nao_e_do_system(self):
        self.abrir()
        self.assertTrue(asyncio.run(ate(canal.existe)))
        with self.assertRaises(PermissionError):
            canal._conectar()

    def test_bloquear_digitar_cair_e_desbloquear(self):
        asyncio.run(self._fluxo())

    async def _fluxo(self):
        estado, locais = {"v": ""}, []
        with mock.patch.object(tela, "impedimento", lambda: estado["v"]), \
                mock.patch.object(canal, "dono_confiavel", lambda h: True), \
                mock.patch.object(entrada, "_enviar", lambda *e: locais.extend(x for x in e if x.tipo)):
            ws = Ws()
            s = sessao.Sessao(config.carregar(), ws, "t")
            s.atual = len(s.telas) - 1
            inicial = s.atual
            rodando = asyncio.create_task(s.rodar())
            self.assertTrue(await ate(lambda: ws.quadros), "sem video normal")

            # Sem ajudante: o aparelho recebe o aviso.
            estado["v"] = "seguro"
            self.assertTrue(await ate(lambda: {"t": "aviso", "qual": "seguro"} in ws.textos), "nao avisou")
            self.assertIsNone(s.elo)

            # O ajudante aparece: assume sozinho e o aviso some.
            self.abrir()
            self.assertTrue(await ate(lambda: s.elo), "nao passou para o ajudante")
            self.assertEqual(s.atual, 0)
            ws.quadros.clear()
            self.assertTrue(await ate(lambda: len(ws.quadros) > 1), "ajudante nao mandou video")
            self.assertTrue(any(q[1] for q in ws.quadros), "sem quadro-chave")
            self.assertTrue(await ate(lambda: ws.textos and {"t": "aviso", "qual": ""} in ws.textos))
            locais.clear()
            ws.entra.put_nowait(["k", "Digit1", "1", 1])
            ws.entra.put_nowait(["k", "Digit1", "1", 0])
            ws.entra.put_nowait(["atalho", ["Enter"]])
            self.assertTrue(await ate(lambda: len(self.teclas()) >= 4), self.teclas())
            self.assertEqual([t[0] for t in self.teclas()], [2, 2, 28, 28])
            self.assertEqual(locais, [], "a tecla tambem foi para a area normal")

            # Ajudante cai no meio e volta.
            self.matar()
            self.assertTrue(await ate(lambda: not s.elo), "nao percebeu a queda")
            self.abrir()
            self.assertTrue(await ate(lambda: s.elo), "nao voltou")

            # Desbloqueou: volta ao normal, na tela de antes, e o ajudante fica livre.
            estado["v"] = ""
            self.assertTrue(await ate(lambda: isinstance(s.video, sessao.Video)), "nao voltou ao video normal")
            self.assertEqual(s.atual, inicial)
            ws.quadros.clear()
            self.assertTrue(await ate(lambda: ws.quadros), "sem video depois de desbloquear")
            self.assertTrue(await ate(canal.existe), "o ajudante nao ficou livre para a proxima vez")
            ws.entra.put_nowait(["atalho", ["Enter"]])
            self.assertTrue(await ate(lambda: len(locais) == 2))

            # Segunda vez, e o aparelho desconecta com o PC bloqueado.
            estado["v"] = "seguro"
            self.assertTrue(await ate(lambda: s.elo), "segunda vez falhou")
            ws.entra.put_nowait(None)
            await asyncio.wait_for(rodando, 10)
            self.assertTrue(await ate(canal.existe), "desconectar nao liberou o ajudante")


if __name__ == "__main__":
    if sys.argv[1:2] == ["ajudante"]:
        ser_ajudante(sys.argv[2])
    else:
        unittest.main()
