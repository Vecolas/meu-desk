"""Estado do desktop: monitores, cursor, area de transferencia e avisos.

Decisao: o cursor NAO vai dentro do video. So a posicao e a forma viajam, e o
aparelho desenha o cursor localmente; e isso que faz o mouse parecer sem atraso.
"""
import ctypes
import ctypes.wintypes as w
import time

u32 = ctypes.WinDLL("user32", use_last_error=True)
k32 = ctypes.WinDLL("kernel32", use_last_error=True)
adv = ctypes.WinDLL("advapi32", use_last_error=True)

CF_UNICODETEXT = 13
CLIP_MAXIMO = 2_000_000


class MONITORINFOEX(ctypes.Structure):
    _fields_ = [("cbSize", w.DWORD), ("rcMonitor", w.RECT), ("rcWork", w.RECT),
                ("dwFlags", w.DWORD), ("szDevice", w.WCHAR * 32)]


class CURSORINFO(ctypes.Structure):
    _fields_ = [("cbSize", w.DWORD), ("flags", w.DWORD), ("hCursor", w.HANDLE), ("pt", w.POINT)]


_ENUM = ctypes.WINFUNCTYPE(w.BOOL, w.HANDLE, w.HDC, ctypes.POINTER(w.RECT), w.LPARAM)
u32.EnumDisplayMonitors.argtypes = [w.HDC, ctypes.c_void_p, _ENUM, w.LPARAM]
u32.GetMonitorInfoW.argtypes = [w.HANDLE, ctypes.c_void_p]
u32.LoadCursorW.argtypes = [w.HINSTANCE, ctypes.c_void_p]
u32.LoadCursorW.restype = w.HANDLE
u32.GetForegroundWindow.restype = w.HWND
u32.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.c_void_p]
u32.OpenInputDesktop.restype = w.HANDLE
u32.CloseDesktop.argtypes = [w.HANDLE]
u32.GetUserObjectInformationW.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD, ctypes.c_void_p]
u32.OpenClipboard.argtypes = [w.HWND]
u32.GetClipboardData.restype = w.HANDLE
u32.SetClipboardData.argtypes = [w.UINT, w.HANDLE]
u32.SetClipboardData.restype = w.HANDLE
k32.GlobalAlloc.argtypes = [w.UINT, ctypes.c_size_t]
k32.GlobalAlloc.restype = w.HANDLE
k32.GlobalLock.argtypes = [w.HANDLE]
k32.GlobalLock.restype = ctypes.c_void_p
k32.GlobalUnlock.argtypes = [w.HANDLE]
k32.GlobalFree.argtypes = [w.HANDLE]
k32.OpenProcess.restype = w.HANDLE
k32.CloseHandle.argtypes = [w.HANDLE]
k32.GetCurrentProcess.restype = w.HANDLE
adv.OpenProcessToken.argtypes = [w.HANDLE, w.DWORD, ctypes.POINTER(w.HANDLE)]
adv.GetTokenInformation.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD)]


def ativar_dpi() -> None:
    """Sem isto o Windows entrega coordenadas escaladas e o clique cai no lugar errado."""
    ctypes.windll.shcore.SetProcessDpiAwareness(2)


def monitores() -> list[dict]:
    achados: list[dict] = []

    def cada(h, _dc, _r, _p):
        mi = MONITORINFOEX()
        mi.cbSize = ctypes.sizeof(mi)
        if u32.GetMonitorInfoW(h, ctypes.byref(mi)):
            r = mi.rcMonitor
            achados.append({"nome": mi.szDevice, "x": r.left, "y": r.top, "l": r.right - r.left,
                            "a": r.bottom - r.top, "principal": bool(mi.dwFlags & 1)})
        return True

    u32.EnumDisplayMonitors(None, None, _ENUM(cada), 0)
    return sorted(achados, key=lambda m: (not m["principal"], m["x"], m["y"]))


# Cursores do sistema -> nome CSS. Cursor proprio de aplicativo cai em "default".
_FORMAS = {u32.LoadCursorW(None, ident): css for ident, css in {
    32512: "default", 32513: "text", 32514: "wait", 32515: "crosshair", 32642: "nwse-resize",
    32643: "nesw-resize", 32644: "ew-resize", 32645: "ns-resize", 32646: "move",
    32648: "not-allowed", 32649: "pointer", 32650: "progress"}.items()}


def cursor() -> tuple[int, int, str] | None:
    ci = CURSORINFO()
    ci.cbSize = ctypes.sizeof(ci)
    if not u32.GetCursorInfo(ctypes.byref(ci)):
        return None
    forma = _FORMAS.get(ci.hCursor, "default") if ci.flags else "none"  # 2 = oculto so por causa de toque
    return ci.pt.x, ci.pt.y, forma


def _elevado(processo) -> bool | None:
    """None = o Windows nem deixou perguntar."""
    token = w.HANDLE()
    if not adv.OpenProcessToken(processo, 0x0008, ctypes.byref(token)):
        return None
    valor, lido = w.DWORD(), w.DWORD()
    adv.GetTokenInformation(token, 20, ctypes.byref(valor), 4, ctypes.byref(lido))
    k32.CloseHandle(token)
    return bool(valor.value)


HOST_ELEVADO = bool(_elevado(k32.GetCurrentProcess()))


def area_atual() -> str:
    """Nome da area (desktop) que recebe a entrada; vazio se o Windows nao deixa nem perguntar."""
    desk = u32.OpenInputDesktop(0, False, 0x0001)
    if not desk:
        return ""
    nome = ctypes.create_unicode_buffer(64)
    u32.GetUserObjectInformationW(desk, 2, nome, ctypes.sizeof(nome), None)
    u32.CloseDesktop(desk)
    return nome.value.lower()


def impedimento() -> str:
    """Diz por que o controle pode nao estar funcionando. O Windows bloqueia a
    entrada em silencio nesses casos, entao o aviso tem de partir daqui."""
    if area_atual() != "default":
        return "seguro"
    if HOST_ELEVADO:
        return ""
    pid = w.DWORD()
    u32.GetWindowThreadProcessId(u32.GetForegroundWindow(), ctypes.byref(pid))
    proc = k32.OpenProcess(0x1000, False, pid.value) if pid.value else None
    if not proc:
        return ""
    elevado = _elevado(proc)
    k32.CloseHandle(proc)
    return "" if elevado is False else "admin"


def _abrir_clip() -> bool:
    for _ in range(8):  # outro programa pode estar com ela aberta por alguns ms
        if u32.OpenClipboard(None):
            return True
        time.sleep(0.005)
    return False


def versao_clip() -> int:
    return u32.GetClipboardSequenceNumber()


def ler_clip() -> str | None:
    if not u32.IsClipboardFormatAvailable(CF_UNICODETEXT) or not _abrir_clip():
        return None
    try:
        h = u32.GetClipboardData(CF_UNICODETEXT)
        p = k32.GlobalLock(h) if h else None
        if not p:
            return None
        texto = ctypes.wstring_at(p)
        k32.GlobalUnlock(h)
        return texto if len(texto) <= CLIP_MAXIMO else None
    finally:
        u32.CloseClipboard()


def gravar_clip(texto: str) -> bool:
    dados = texto.encode("utf-16-le") + b"\0\0"
    if not _abrir_clip():
        return False
    try:
        u32.EmptyClipboard()
        h = k32.GlobalAlloc(0x0002, len(dados))
        ctypes.memmove(k32.GlobalLock(h), dados, len(dados))
        k32.GlobalUnlock(h)
        if not u32.SetClipboardData(CF_UNICODETEXT, h):
            k32.GlobalFree(h)
            return False
        return True
    finally:
        u32.CloseClipboard()


def manter_acordado(sistema: bool, tela: bool) -> None:
    """Vale para a thread que chama; chame sempre da mesma."""
    k32.SetThreadExecutionState(0x80000000 | (0x1 if sistema else 0) | (0x2 if tela else 0))
