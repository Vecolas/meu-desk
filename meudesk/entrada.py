"""Injeta mouse e teclado com SendInput.

Decisao: no modo "auto" vale o CARACTERE que a pessoa digitou no teclado dela,
e nao a posicao da tecla; assim um teclado ABNT2 controla um PC em layout US e
vice-versa. Quando o layout daqui produz o caractere, sai uma tecla de verdade
(jogos e terminais enxergam); quando nao produz, sai como Unicode. O modo
"fisico" manda a posicao da tecla, para jogos que leem a posicao.
"""
import ctypes
import ctypes.wintypes as w

u32 = ctypes.WinDLL("user32", use_last_error=True)


class _MOUSE(ctypes.Structure):
    _fields_ = [("dx", w.LONG), ("dy", w.LONG), ("dados", w.DWORD), ("flags", w.DWORD),
                ("tempo", w.DWORD), ("extra", ctypes.c_size_t)]


class _TECLA(ctypes.Structure):
    _fields_ = [("vk", w.WORD), ("scan", w.WORD), ("flags", w.DWORD), ("tempo", w.DWORD),
                ("extra", ctypes.c_size_t)]


class _U(ctypes.Union):
    _fields_ = [("mi", _MOUSE), ("ki", _TECLA)]


class _INPUT(ctypes.Structure):
    _fields_ = [("tipo", w.DWORD), ("u", _U)]


u32.SendInput.argtypes = [w.UINT, ctypes.POINTER(_INPUT), ctypes.c_int]
u32.VkKeyScanExW.argtypes = [w.WCHAR, w.HANDLE]
u32.VkKeyScanExW.restype = ctypes.c_short
u32.MapVirtualKeyExW.argtypes = [w.UINT, w.UINT, w.HANDLE]
u32.GetKeyboardLayout.restype = w.HANDLE
u32.GetForegroundWindow.restype = w.HWND
u32.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.c_void_p]

SOLTA, UNICODE, SCAN, ESTENDIDA = 0x2, 0x4, 0x8, 0x1
E = 0x100  # marca de tecla estendida junto do scancode

SCANS = {
    "Escape": 0x01, "Minus": 0x0C, "Equal": 0x0D, "Backspace": 0x0E, "Tab": 0x0F,
    "BracketLeft": 0x1A, "BracketRight": 0x1B, "Enter": 0x1C, "ControlLeft": 0x1D,
    "Semicolon": 0x27, "Quote": 0x28, "Backquote": 0x29, "ShiftLeft": 0x2A, "Backslash": 0x2B,
    "Comma": 0x33, "Period": 0x34, "Slash": 0x35, "ShiftRight": 0x36, "NumpadMultiply": 0x37,
    "AltLeft": 0x38, "Space": 0x39, "CapsLock": 0x3A, "ScrollLock": 0x46,
    "Numpad7": 0x47, "Numpad8": 0x48, "Numpad9": 0x49, "NumpadSubtract": 0x4A, "Numpad4": 0x4B,
    "Numpad5": 0x4C, "Numpad6": 0x4D, "NumpadAdd": 0x4E, "Numpad1": 0x4F, "Numpad2": 0x50,
    "Numpad3": 0x51, "Numpad0": 0x52, "NumpadDecimal": 0x53, "IntlBackslash": 0x56,
    "F11": 0x57, "F12": 0x58, "IntlRo": 0x73, "IntlYen": 0x7D, "NumpadComma": 0x7E,
    "NumpadEnter": E | 0x1C, "ControlRight": E | 0x1D, "NumpadDivide": E | 0x35,
    "PrintScreen": E | 0x37, "AltRight": E | 0x38, "NumLock": E | 0x45, "Home": E | 0x47,
    "ArrowUp": E | 0x48, "PageUp": E | 0x49, "ArrowLeft": E | 0x4B, "ArrowRight": E | 0x4D,
    "End": E | 0x4F, "ArrowDown": E | 0x50, "PageDown": E | 0x51, "Insert": E | 0x52,
    "Delete": E | 0x53, "MetaLeft": E | 0x5B, "MetaRight": E | 0x5C, "ContextMenu": E | 0x5D,
    "AudioVolumeMute": E | 0x20, "AudioVolumeDown": E | 0x2E, "AudioVolumeUp": E | 0x30,
    "MediaPlayPause": E | 0x22, "MediaStop": E | 0x24, "MediaTrackNext": E | 0x19,
    "MediaTrackPrevious": E | 0x10,
}
SCANS |= {f"Digit{(i + 1) % 10}": 0x02 + i for i in range(10)}
SCANS |= {f"F{i + 1}": 0x3B + i for i in range(10)}
for _linha, _inicio in (("QWERTYUIOP", 0x10), ("ASDFGHJKL", 0x1E), ("ZXCVBNM", 0x2C)):
    SCANS |= {f"Key{letra}": _inicio + i for i, letra in enumerate(_linha)}

MODS = {"ShiftLeft": 1, "ShiftRight": 1, "ControlLeft": 2, "ControlRight": 2, "AltLeft": 4, "AltRight": 4}
NOMES_MOD = {"Shift": "ShiftLeft", "Control": "ControlLeft", "Alt": "AltLeft", "Meta": "MetaLeft"}
# Acentos podem ser tecla morta no layout daqui: apertar a tecla nao imprimiria nada.
TALVEZ_MORTAS = set("~^´`¨'\"")
BOTOES = {0: (0x2, 0x4, 0), 1: (0x20, 0x40, 0), 2: (0x8, 0x10, 0), 3: (0x80, 0x100, 1), 4: (0x80, 0x100, 2)}


def _ev_tecla(scan: int, baixo: bool) -> _INPUT:
    flags = SCAN | (ESTENDIDA if scan & E else 0) | (0 if baixo else SOLTA)
    return _INPUT(1, _U(ki=_TECLA(0, scan & 0xFF, flags, 0, 0)))


def _ev_mouse(dx=0, dy=0, dados=0, flags=0) -> _INPUT:
    return _INPUT(0, _U(mi=_MOUSE(dx, dy, dados & 0xFFFFFFFF, flags, 0, 0)))


def _enviar(*evs: _INPUT) -> None:
    if evs:
        u32.SendInput(len(evs), (_INPUT * len(evs))(*evs), ctypes.sizeof(_INPUT))


def _evs_unicode(texto: str) -> list[_INPUT]:
    bruto = texto.encode("utf-16-le")
    evs = []
    for i in range(0, len(bruto), 2):
        u = int.from_bytes(bruto[i:i + 2], "little")
        evs += [_INPUT(1, _U(ki=_TECLA(0, u, UNICODE, 0, 0))),
                _INPUT(1, _U(ki=_TECLA(0, u, UNICODE | SOLTA, 0, 0)))]
    return evs


class Entrada:
    def __init__(self):
        self.fisico = False
        self.teclas: dict[str, int] = {}  # tecla do cliente -> scancode que ficou apertado aqui
        self.botoes: set[int] = set()
        self._sobra = [0.0, 0.0]

    # ---- mouse
    def mover(self, x: int, y: int) -> None:
        vx, vy, vl, va = (u32.GetSystemMetrics(i) for i in (76, 77, 78, 79))
        # +0.5: mira o centro do pixel; sem isso o arredondamento erra por 1.
        nx = int((x - vx + 0.5) * 65536 / vl)
        ny = int((y - vy + 0.5) * 65536 / va)
        _enviar(_ev_mouse(nx, ny, 0, 0x1 | 0x8000 | 0x4000))

    def mover_relativo(self, dx: float, dy: float) -> None:
        # Guarda a fracao: truncar a cada evento faria o movimento lento sumir.
        self._sobra[0] += dx
        self._sobra[1] += dy
        ix, iy = int(self._sobra[0]), int(self._sobra[1])
        self._sobra[0] -= ix
        self._sobra[1] -= iy
        if ix or iy:
            _enviar(_ev_mouse(ix, iy, 0, 0x1))

    def botao(self, b: int, baixo: bool) -> None:
        if b not in BOTOES or (not baixo and b not in self.botoes):
            return
        desce, sobe, dados = BOTOES[b]
        (self.botoes.add if baixo else self.botoes.discard)(b)
        _enviar(_ev_mouse(flags=desce if baixo else sobe, dados=dados))

    def roda(self, dx: float, dy: float) -> None:
        if int(dy):
            _enviar(_ev_mouse(dados=int(dy), flags=0x800))
        if int(dx):
            _enviar(_ev_mouse(dados=int(dx), flags=0x1000))

    # ---- teclado
    def _mods(self) -> int:
        estado = 0
        apertados = set(self.teclas.values())
        for nome, bit in MODS.items():
            if SCANS[nome] in apertados:
                estado |= bit
        return estado

    def _resolver(self, tecla: str, mods: int, meta: bool) -> int | None:
        """Scancode que produz `tecla` no layout da janela em foco, ou None se so der por Unicode."""
        fio = u32.GetWindowThreadProcessId(u32.GetForegroundWindow(), None)
        layout = u32.GetKeyboardLayout(fio)
        atalho = meta or (mods & 6) in (2, 4)
        r = u32.VkKeyScanExW(tecla.lower() if atalho else tecla, layout)
        if r == -1:
            return None
        vk, pede = r & 0xFF, (r >> 8) & 7
        scan = u32.MapVirtualKeyExW(vk, 0, layout)
        if not scan:
            return None
        if atalho:
            return scan
        caps = tecla.isalpha() and u32.GetKeyState(0x14) & 1
        return scan if pede == mods and not caps and tecla not in TALVEZ_MORTAS else None

    def tecla(self, code: str, key: str, baixo: bool) -> None:
        ident = code or key
        if not baixo:
            scan = self.teclas.pop(ident, None)
            if scan is not None:
                _enviar(_ev_tecla(scan, False))
            return
        if ident in self.teclas:  # repeticao automatica: repete a MESMA tecla
            _enviar(_ev_tecla(self.teclas[ident], True))
            return
        scan = None
        if self.fisico and code in SCANS:
            scan = SCANS[code]
        elif len(key) == 1:
            mods = self._mods()
            meta = bool({SCANS["MetaLeft"], SCANS["MetaRight"]} & set(self.teclas.values()))
            scan = self._resolver(key, mods, meta)
            if scan is None:
                if meta or (mods & 6) in (2, 4):
                    scan = SCANS.get(code)
                else:
                    self.texto(key)
                    return
        elif key in ("CapsLock", "NumLock"):
            return  # o caractere ja chega pronto; alternar aqui inverteria maiusculas
        else:
            # Numpad7 com NumLock desligado chega como key="Home": vale o significado.
            nome = key if code.startswith("Numpad") and key in SCANS and key != "Enter" else code
            scan = SCANS.get(nome) or SCANS.get(NOMES_MOD.get(key, key))
        if scan is not None:
            self.teclas[ident] = scan
            _enviar(_ev_tecla(scan, True))

    def texto(self, texto: str) -> None:
        """Digita texto literal, soltando modificadores so durante a digitacao."""
        mods = [s for s in self.teclas.values() if s in {SCANS[m] for m in MODS}]
        evs = [_ev_tecla(s, False) for s in mods]
        for parte in texto.replace("\r\n", "\n").replace("\r", "\n"):
            if parte in "\n\t":
                s = SCANS["Enter" if parte == "\n" else "Tab"]
                evs += [_ev_tecla(s, True), _ev_tecla(s, False)]
            else:
                evs += _evs_unicode(parte)
        evs += [_ev_tecla(s, True) for s in mods]
        for i in range(0, len(evs), 200):
            _enviar(*evs[i:i + 200])

    def atalho(self, nomes: list[str]) -> None:
        scans = [SCANS[n] for n in nomes if n in SCANS]
        _enviar(*[_ev_tecla(s, True) for s in scans], *[_ev_tecla(s, False) for s in reversed(scans)])

    def soltar_tudo(self) -> None:
        """Queda de conexao com tecla apertada deixaria o PC com Ctrl preso."""
        _enviar(*[_ev_tecla(s, False) for s in self.teclas.values()])
        self.teclas.clear()
        for b in list(self.botoes):
            self.botao(b, False)
