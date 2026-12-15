"""Senha e acessos.

Decisao: a senha e pedida toda vez que o app abre. Por isso o token vive so na
memoria (aqui e na pagina), nunca em cookie ou disco: fechou o app, acabou.
No disco fica apenas o scrypt da senha.
"""
import hashlib
import hmac
import json
import os
import secrets
import time

from .config import DADOS

ARQUIVO = DADOS / "segredo.json"
TAMANHO_MINIMO = 8
ERROS_LIVRES = 5
BLOQUEIO_MAXIMO = 900


def _scrypt(senha: str, sal: bytes) -> bytes:
    return hashlib.scrypt(senha.encode(), salt=sal, n=2**15, r=8, p=1, maxmem=64 * 1024 * 1024)


class Cofre:
    def __init__(self, horas_ociosas: float):
        self.ocioso = horas_ociosas * 3600
        self.erros = 0
        self.livre_em = 0.0
        self.tokens: dict[str, float] = {}  # token -> ultimo uso
        self.dados = json.loads(ARQUIVO.read_text("utf-8")) if ARQUIVO.exists() else {}

    @property
    def tem_senha(self) -> bool:
        return "senha" in self.dados

    def definir_senha(self, senha: str) -> None:
        if len(senha) < TAMANHO_MINIMO:
            raise ValueError(f"A senha precisa de pelo menos {TAMANHO_MINIMO} caracteres.")
        sal = secrets.token_bytes(16)
        self.dados = {"sal": sal.hex(), "senha": _scrypt(senha, sal).hex()}
        self.tokens.clear()
        DADOS.mkdir(parents=True, exist_ok=True)
        temp = ARQUIVO.with_suffix(".tmp")
        temp.write_text(json.dumps(self.dados), "utf-8")
        os.replace(temp, ARQUIVO)

    def espera(self) -> int:
        return max(0, int(self.livre_em - time.monotonic() + 0.999))

    def conferir(self, senha: str) -> bool:
        certo = _scrypt(senha, bytes.fromhex(self.dados["sal"]))
        if hmac.compare_digest(certo, bytes.fromhex(self.dados["senha"])):
            self.erros = 0
            return True
        self.erros += 1
        if self.erros >= ERROS_LIVRES:
            self.livre_em = time.monotonic() + min(BLOQUEIO_MAXIMO, 15 * 2 ** (self.erros - ERROS_LIVRES))
        return False

    def abrir(self) -> str:
        agora = time.monotonic()
        self.tokens = {t: u for t, u in self.tokens.items() if agora - u < self.ocioso}
        token = secrets.token_urlsafe(32)
        self.tokens[token] = agora
        return token

    def valida(self, token: str | None) -> bool:
        uso = self.tokens.get(token or "")
        if uso is None or time.monotonic() - uso >= self.ocioso:
            return False
        self.tokens[token] = time.monotonic()
        return True

    def fechar(self, token: str | None) -> None:
        self.tokens.pop(token or "", None)
