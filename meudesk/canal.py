"""Canal entre o host e o ajudante da tela de bloqueio (named pipe local).

Decisao: quem protege o canal e o Windows, nao uma senha nossa. A permissao do pipe so
aceita SYSTEM e administradores ELEVADOS, e o host confere que o dono do pipe e o SYSTEM
antes de falar: sem isso um programa comum poderia criar um pipe com este nome e receber
o PIN digitado.

Mensagem: JSON, menos os quadros de video, que vao crus (comecam com o byte 1).
"""
import _winapi
import ctypes
import ctypes.wintypes as w
import json
import logging
import queue
import threading
from multiprocessing.connection import PipeConnection

log = logging.getLogger("meudesk.canal")
NOME = r"\\.\pipe\MeuDesk-bloqueio"
PERMISSAO = "O:SYD:P(A;;GA;;;SY)(A;;GA;;;BA)"
SID_DONO = 22  # WinLocalSystemSid
BLOCO = 1 << 20
METODOS = ("mover", "mover_relativo", "botao", "roda", "tecla", "texto", "atalho", "soltar_tudo")

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
adv = ctypes.WinDLL("advapi32", use_last_error=True)
adv.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = [w.LPCWSTR, w.DWORD, ctypes.c_void_p, ctypes.c_void_p]
adv.GetSecurityInfo.argtypes = [w.HANDLE, ctypes.c_int, w.DWORD] + [ctypes.c_void_p] * 5
adv.IsWellKnownSid.argtypes = [ctypes.c_void_p, ctypes.c_int]
k32.LocalFree.argtypes = [ctypes.c_void_p]
k32.WaitNamedPipeW.argtypes = [w.LPCWSTR, w.DWORD]


class _ATRIBUTOS(ctypes.Structure):
    _fields_ = [("tam", w.DWORD), ("descritor", ctypes.c_void_p), ("herda", w.BOOL)]


def esperar_host() -> PipeConnection:
    """Lado do ajudante: cria o pipe e bloqueia ate o host conectar."""
    sd = ctypes.c_void_p()
    if not adv.ConvertStringSecurityDescriptorToSecurityDescriptorW(PERMISSAO, 1, ctypes.byref(sd), None):
        raise ctypes.WinError(ctypes.get_last_error())
    atributos = _ATRIBUTOS(ctypes.sizeof(_ATRIBUTOS), sd, False)
    try:
        h = _winapi.CreateNamedPipe(
            NOME, _winapi.PIPE_ACCESS_DUPLEX | _winapi.FILE_FLAG_OVERLAPPED | _winapi.FILE_FLAG_FIRST_PIPE_INSTANCE,
            _winapi.PIPE_TYPE_MESSAGE | _winapi.PIPE_READMODE_MESSAGE | _winapi.PIPE_WAIT | 0x8,  # 0x8: recusa a rede
            1, BLOCO, BLOCO, 0, ctypes.addressof(atributos))
    finally:
        k32.LocalFree(sd)
    try:
        espera = _winapi.ConnectNamedPipe(h, overlapped=True)
        espera.GetOverlappedResult(True)
    except OSError:
        _winapi.CloseHandle(h)
        raise
    return PipeConnection(h)


def existe() -> bool:
    return bool(k32.WaitNamedPipeW(NOME, 1))


def dono_confiavel(h: int) -> bool:
    dono, sd = ctypes.c_void_p(), ctypes.c_void_p()
    erro = adv.GetSecurityInfo(h, 6, 1, ctypes.byref(dono), None, None, None, ctypes.byref(sd))
    ok = not erro and bool(adv.IsWellKnownSid(dono, SID_DONO))
    k32.LocalFree(sd)
    return ok


def _conectar() -> PipeConnection:
    # 0x110000: o outro lado pode saber quem somos, mas nao agir em nosso nome.
    h = _winapi.CreateFile(NOME, _winapi.GENERIC_READ | _winapi.GENERIC_WRITE, 0, _winapi.NULL,
                           _winapi.OPEN_EXISTING, _winapi.FILE_FLAG_OVERLAPPED | 0x110000, _winapi.NULL)
    if not dono_confiavel(h):
        _winapi.CloseHandle(h)
        raise PermissionError("o pipe do ajudante nao pertence ao SYSTEM")
    _winapi.SetNamedPipeHandleState(h, _winapi.PIPE_READMODE_MESSAGE, None, None)
    return PipeConnection(h)


class EntradaRemota:
    """Mesmos metodos de Entrada, executados pelo ajudante."""

    def __init__(self, mandar, fisico: bool):
        self._mandar, self._fisico = mandar, fisico
        mandar("fisico", fisico)
        for nome in METODOS:
            setattr(self, nome, lambda *a, _n=nome: mandar("entrada", _n, a))

    @property
    def fisico(self) -> bool:
        return self._fisico

    @fisico.setter
    def fisico(self, v: bool) -> None:
        self._fisico = v
        self._mandar("fisico", v)


class Elo:
    """Lado do host. Faz o papel de Video enquanto a tela segura esta na frente."""

    def __init__(self, cfg_video: dict, monitor: dict, perfil: dict, fisico: bool, emitir, ao_cair):
        self.emitir, self.ao_cair = emitir, ao_cair
        self.fim = False
        self.con = _conectar()
        # Fila e thread proprias: ajudante travado nao pode travar o servidor inteiro.
        self.fila: queue.SimpleQueue = queue.SimpleQueue()
        self.entrada = EntradaRemota(self.mandar, fisico)
        self.mandar("video", cfg_video, monitor, perfil)
        self.threads = [threading.Thread(target=f, daemon=True, name="elo") for f in (self._ler, self._escrever)]
        for t in self.threads:
            t.start()

    def mandar(self, *m) -> None:
        self.fila.put(m)

    def _escrever(self) -> None:
        try:
            while (m := self.fila.get()) is not None:
                self.con.send_bytes(json.dumps(m).encode())
        except (OSError, ValueError):
            pass  # _ler percebe a mesma queda e avisa
        finally:
            self.con.close()  # fecha so depois de mandar o que ja estava na fila

    def _ler(self) -> None:
        try:
            while True:
                dado = self.con.recv_bytes()
                if not self.fim:
                    self.emitir(dado if dado[0] == 1 else json.loads(dado))
        except (OSError, EOFError, ValueError, TypeError):
            pass
        self.fila.put(None)
        if not self.fim:
            log.warning("o ajudante da tela de bloqueio caiu")
            self.ao_cair()

    # ---- mesma interface de Video
    def confirmar(self, seq: int, fila_do_aparelho: int) -> None:
        self.mandar("ack", seq, fila_do_aparelho)

    def chave(self) -> None:
        self.mandar("chave")

    def pausar(self, v: bool) -> None:
        self.mandar("pausa", v)

    def encerrar(self) -> None:
        self.fim = True
        self.entrada.soltar_tudo()
        self.fila.put(None)
        self.threads[1].join(2)
