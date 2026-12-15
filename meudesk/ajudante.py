"""Ajudante da tela de bloqueio e dos avisos de administrador (UAC). Roda como SYSTEM.

Decisao: so o SYSTEM enxerga e controla a area isolada onde o Windows mostra essas telas.
Em vez de dar esse poder ao host inteiro (que tem rede, arquivos e terminal), so este
processo o tem, e ele so sabe duas coisas: mandar video e injetar entrada, para quem o
canal deixar entrar. Fica parado esperando, sem capturar nada, ate o host pedir.

`-m meudesk.ajudante lancar`: tarefa agendada, na sessao 0. Mantem um ajudante vivo na
sessao que esta no monitor, porque da sessao 0 nao se ve tela nenhuma.
`-m meudesk.ajudante <pid do lancador>`: o ajudante em si.
"""
import ctypes
import ctypes.wintypes as w
import json
import logging
import os
import sys
import threading
import time
from logging.handlers import RotatingFileHandler

from . import canal, tela
from .entrada import Entrada

log = logging.getLogger("meudesk.ajudante")
u32, k32, adv = tela.u32, tela.k32, tela.adv
TUDO = 0x10000000  # GENERIC_ALL
SEM_SESSAO = 0xFFFFFFFF
CURSOR_HZ = 60

u32.SetThreadDesktop.argtypes = [w.HANDLE]
k32.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
k32.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
k32.TerminateProcess.argtypes = [w.HANDLE, w.UINT]
k32.WTSGetActiveConsoleSessionId.restype = w.DWORD
adv.DuplicateTokenEx.argtypes = [w.HANDLE, w.DWORD, ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_void_p]
adv.SetTokenInformation.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]
adv.LookupPrivilegeValueW.argtypes = [w.LPCWSTR, w.LPCWSTR, ctypes.c_void_p]
adv.AdjustTokenPrivileges.argtypes = [w.HANDLE, w.BOOL, ctypes.c_void_p, w.DWORD, ctypes.c_void_p, ctypes.c_void_p]
adv.CreateProcessAsUserW.argtypes = [w.HANDLE, w.LPCWSTR, w.LPWSTR, ctypes.c_void_p, ctypes.c_void_p, w.BOOL,
                                     w.DWORD, ctypes.c_void_p, w.LPCWSTR, ctypes.c_void_p, ctypes.c_void_p]


class _Area(threading.local):
    """Prende a thread atual a area (desktop) que esta recebendo entrada agora."""
    aberta = None

    def prender(self) -> None:
        nova = u32.OpenInputDesktop(0, False, TUDO)
        if not nova:
            raise ctypes.WinError(ctypes.get_last_error())
        if not u32.SetThreadDesktop(nova):
            erro = ctypes.get_last_error()
            u32.CloseDesktop(nova)
            raise ctypes.WinError(erro)
        if self.aberta:
            u32.CloseDesktop(self.aberta)
        self.aberta = nova


area = _Area()


class Atendimento:
    """Um host conectado."""

    def __init__(self, con):
        self.con = con
        self.trava = threading.Lock()
        self.fim = threading.Event()
        self.video = None
        self.pedido = None
        self.troca = threading.Lock()
        self.entrada = Entrada()
        self.preso_ate = 0.0

    def emitir(self, dado) -> None:
        try:
            with self.trava:
                self.con.send_bytes(dado if isinstance(dado, bytes) else json.dumps(dado).encode())
        except (OSError, ValueError):
            self.fim.set()

    def _ligar_video(self) -> None:
        from .video import Video
        with self.troca:
            if self.video:
                self.video.encerrar()
            cfg, monitor, perfil = self.pedido
            self.video = Video({"video": cfg}, monitor, perfil, self.emitir, antes_de_capturar=area.prender)
            self.video.start()

    def _vigiar(self) -> None:
        nome, antes, lento = None, None, 0.0
        while not self.fim.wait(1 / CURSOR_HZ):
            try:
                if time.monotonic() >= lento:
                    lento = time.monotonic() + 0.4
                    area.prender()
                    if (novo := tela.area_atual()) != nome:
                        if nome is not None and self.pedido:
                            self._ligar_video()  # a captura fica presa a area antiga
                        nome = novo
                    if v := self.video:
                        self.emitir({"t": "rede", "mbps": round(v.bps / 1e6, 1), "codec": v.codec})
                c = tela.cursor()
                if c and self.pedido and (c, self.pedido[1]["nome"]) != antes:
                    m = self.pedido[1]
                    antes = (c, m["nome"])
                    self.emitir({"t": "cursor", "x": c[0] - m["x"], "y": c[1] - m["y"], "f": c[2]})
            except OSError:
                self.fim.wait(0.3)  # no meio da troca de area o Windows nao entrega nenhuma
            except Exception:
                log.exception("vigia")
                self.fim.wait(1)

    def _injetar(self, metodo: str, args: list) -> None:
        if metodo not in canal.METODOS:
            return
        if time.monotonic() >= self.preso_ate:
            area.prender()
            self.preso_ate = time.monotonic() + 0.25
        getattr(self.entrada, metodo)(*args)

    def _tratar(self, tipo: str, *a) -> None:
        if tipo == "entrada":
            self._injetar(a[0], a[1])
        elif tipo == "fisico":
            self.entrada.fisico = bool(a[0])
        elif tipo == "video":
            self.pedido = a
            self._ligar_video()
            # Um toque minimo no mouse acorda o monitor que estiver desligado.
            self._injetar("mover_relativo", [1, 0])
            self._injetar("mover_relativo", [-1, 0])
        elif v := self.video:
            if tipo == "ack":
                v.confirmar(a[0], a[1])
            elif tipo == "chave":
                v.chave()
            elif tipo == "pausa":
                v.pausar(bool(a[0]))

    def rodar(self) -> None:
        tela.manter_acordado(True, True)
        vigia = threading.Thread(target=self._vigiar, daemon=True, name="vigia")
        vigia.start()
        try:
            while not self.fim.is_set():
                dado = self.con.recv_bytes()
                try:
                    self._tratar(*json.loads(dado))
                except OSError as e:
                    log.warning("sem acesso a area atual: %s", e)
                except Exception:
                    log.exception("mensagem do host")  # o conteudo nao vai para o registro: pode ser o PIN
        except (OSError, EOFError):
            pass
        finally:
            self.fim.set()
            vigia.join(2)
            with self.troca:
                if self.video:
                    self.video.encerrar()
            self.entrada.soltar_tudo()
            tela.manter_acordado(False, False)
            self.con.close()


def atender_sempre() -> None:
    # Importar a captura cria uma janela oculta (COM) na thread que importa, e thread com janela
    # nao pode mudar de area. Por isso importa aqui e atende em threads novas.
    from . import video  # noqa: F401
    while True:
        try:
            con = canal.esperar_host()
        except OSError:
            log.exception("nao consegui abrir o canal")
            time.sleep(1)
            continue
        log.info("host conectado")
        t = threading.Thread(target=Atendimento(con).rodar, name="atendimento")
        t.start()
        t.join()
        log.info("host desconectado")


# ---- lancador
class _INICIO(ctypes.Structure):
    _fields_ = [("cb", w.DWORD), ("r1", w.LPWSTR), ("area", w.LPWSTR), ("titulo", w.LPWSTR)] + [
        (f"n{i}", w.DWORD) for i in range(8)] + [("mostrar", w.WORD), ("r2n", w.WORD), ("r2", ctypes.c_void_p),
        ("ent", w.HANDLE), ("sai", w.HANDLE), ("err", w.HANDLE)]


class _PROCESSO(ctypes.Structure):
    _fields_ = [("processo", w.HANDLE), ("thread", w.HANDLE), ("pid", w.DWORD), ("tid", w.DWORD)]


class _PRIVILEGIO(ctypes.Structure):
    _fields_ = [("n", w.DWORD), ("luid", w.LARGE_INTEGER), ("atributos", w.DWORD)]
    _pack_ = 4


def _exigir(ok) -> None:
    if not ok:
        raise ctypes.WinError(ctypes.get_last_error())


def _abrir_na_sessao(sessao: int):
    """Abre o ajudante como SYSTEM dentro da sessao que esta no monitor."""
    meu, novo = w.HANDLE(), w.HANDLE()
    _exigir(adv.OpenProcessToken(k32.GetCurrentProcess(), 0xF01FF, ctypes.byref(meu)))
    try:
        for nome in ("SeTcbPrivilege", "SeAssignPrimaryTokenPrivilege", "SeIncreaseQuotaPrivilege"):
            p = _PRIVILEGIO(1, 0, 2)
            luid = w.LARGE_INTEGER()
            _exigir(adv.LookupPrivilegeValueW(None, nome, ctypes.byref(luid)))
            p.luid = luid.value
            _exigir(adv.AdjustTokenPrivileges(meu, False, ctypes.byref(p), 0, None, None))
        _exigir(adv.DuplicateTokenEx(meu, 0xF01FF, None, 2, 1, ctypes.byref(novo)))
        numero = w.DWORD(sessao)
        _exigir(adv.SetTokenInformation(novo, 12, ctypes.byref(numero), 4))
        inicio = _INICIO(cb=ctypes.sizeof(_INICIO), area="winsta0\\default")
        pi = _PROCESSO()
        linha = ctypes.create_unicode_buffer(f'"{sys.executable}" -I -m meudesk.ajudante {os.getpid()}')
        _exigir(adv.CreateProcessAsUserW(novo, sys.executable, linha, None, None, False, 0x08000000, None,
                                         sys.prefix, ctypes.byref(inicio), ctypes.byref(pi)))
        k32.CloseHandle(pi.thread)
        return pi.processo
    finally:
        k32.CloseHandle(meu)
        if novo:
            k32.CloseHandle(novo)


def lancar() -> None:
    processo, onde = None, SEM_SESSAO
    while True:
        try:
            sessao = k32.WTSGetActiveConsoleSessionId()
            if processo and (sessao != onde or k32.WaitForSingleObject(processo, 0) == 0):
                k32.TerminateProcess(processo, 0)
                k32.CloseHandle(processo)
                processo = None
            if not processo and sessao != SEM_SESSAO:
                processo, onde = _abrir_na_sessao(sessao), sessao
                log.info("ajudante aberto na sessao %d", sessao)
        except OSError:
            log.exception("nao consegui abrir o ajudante")
            time.sleep(5)
        time.sleep(2)


def _morrer_com(pid: int) -> None:
    """Parar a tarefa mata so o lancador; sem isto o ajudante ficaria solto, como SYSTEM."""
    pai = k32.OpenProcess(0x00100000, False, pid)

    def esperar():
        if pai:
            k32.WaitForSingleObject(pai, 0xFFFFFFFF)
        os._exit(0)

    threading.Thread(target=esperar, daemon=True, name="pai").start()


def main() -> None:
    # Ao lado do programa, em Arquivos de Programas: pasta que so administrador altera.
    arquivo = os.path.join(sys.prefix, "lancador.log" if sys.argv[1] == "lancar" else "ajudante.log")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s",
                        handlers=[RotatingFileHandler(arquivo, maxBytes=500_000, backupCount=1, encoding="utf-8")])
    if sys.argv[1] == "lancar":
        lancar()
        return
    _morrer_com(int(sys.argv[1]))
    tela.ativar_dpi()
    ctypes.windll.winmm.timeBeginPeriod(1)
    log.info("pronto")
    atender_sempre()


if __name__ == "__main__":
    main()
