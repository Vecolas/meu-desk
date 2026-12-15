"""Prova que o Windows aceita o que entrada.py injeta, digitando numa janela propria.

Pega o foco por cerca de 2 s. Antes de cada tecla confere se a janela em foco ainda
e a de teste; se a pessoa trocou de janela, para em vez de digitar no lugar errado.
"""
import ctypes
import sys
import tkinter as tk

from meudesk import tela
from meudesk.entrada import Entrada

tela.ativar_dpi()
raiz = tk.Tk()
raiz.title("Meu Desk: teste de entrada")
raiz.attributes("-topmost", True)
raiz.geometry("420x160+300+300")
campo = tk.Text(raiz, width=50, height=6)
campo.pack()
cliques = []
campo.bind("<Button-1>", lambda e: cliques.append((e.x_root, e.y_root)))
e = Entrada()
falhas, feitas = [], 0


def dono_de(janela) -> int:
    dono = tela.w.DWORD()
    tela.u32.GetWindowThreadProcessId(tela.w.HWND(janela), ctypes.byref(dono))
    return dono.value


def minha() -> bool:
    raiz.update()
    return dono_de(tela.u32.GetForegroundWindow()) == tela.k32.GetCurrentProcessId()


def espera(ms=60):
    fim = tk.BooleanVar()
    raiz.after(ms, fim.set, True)
    raiz.wait_variable(fim)


def conferir(nome, certo, veio):
    global feitas
    feitas += 1
    print("ok   " if certo == veio else "FALHA", nome, ascii(veio))
    if certo != veio:
        falhas.append(nome)


def bater(code, key):
    if not minha():
        e.soltar_tudo()
        sys.exit("outra janela pegou o foco; teste interrompido")
    e.tecla(code, key, True)
    e.tecla(code, key, False)


espera(300)
antes = tela.cursor()
for alvo in ((450, 400), (401, 380)):
    e.mover(*alvo)
    espera()
    conferir("mover", alvo, tela.cursor()[:2])
tela.u32.WindowFromPoint.argtypes = [tela.w.POINT]
tela.u32.WindowFromPoint.restype = tela.w.HWND
if dono_de(tela.u32.WindowFromPoint(tela.w.POINT(*tela.cursor()[:2]))) != tela.k32.GetCurrentProcessId():
    sys.exit("ha outra janela por cima; teste interrompido")
e.botao(0, True)
e.botao(0, False)
espera(200)
conferir("clique", 1, len(cliques))
campo.focus_force()
espera()
for code, key in (("KeyO", "o"), ("KeyI", "i"), ("Space", " "), ("Quote", "~"), ("KeyA", "ã"), ("Digit2", "@"),
                  ("Slash", "/"), ("Semicolon", "ç"), ("Numpad7", "7"), ("KeyQ", "€")):
    bater(code, key)
e.tecla("ShiftLeft", "Shift", True)
bater("KeyB", "B")
e.tecla("ShiftLeft", "Shift", False)
espera(250)
conferir("texto", "oi ~ã@/ç7€B", campo.get("1.0", "end-1c"))
e.tecla("ControlLeft", "Control", True)
bater("Home", "Home")
e.tecla("ShiftLeft", "Shift", True)
bater("End", "End")
e.tecla("ShiftLeft", "Shift", False)
e.tecla("ControlLeft", "Control", False)
bater("Delete", "Delete")
espera(150)
conferir("selecionar com ctrl/shift e apagar", "", campo.get("1.0", "end-1c"))
e.soltar_tudo()
e.mover(*antes[:2])
raiz.destroy()
print(f"{feitas} verificacoes, {len(falhas)} falhas")
sys.exit(bool(falhas) or not feitas)
