"""Tokens do sistema visual: contraste minimo e a mesma cor em todo lugar que a repete.

Decisao: compara as fontes entre si, e nao com valores escritos aqui; trocar o tema nao exige mexer no teste.
Nao prova nada sobre a aparencia na tela.
"""
import json
import re
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
CSS = (RAIZ / "web/sistema.css").read_text("utf-8")
DOC = (RAIZ / "DESIGN-SYSTEM.md").read_text("utf-8")


def tokens(texto: str, seletor: str) -> dict[str, str]:
    bloco = re.search(re.escape(seletor) + r" \{(.*?)\n\}", texto, re.S).group(1)
    return dict(re.findall(r"--([\w-]+):\s*(#[0-9a-f]{6})", bloco))


def contraste(a: str, b: str) -> float:
    def luz(cor: str) -> float:
        canais = [int(cor[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        r, g, az = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in canais]
        return 0.2126 * r + 0.7152 * g + 0.0722 * az
    x, y = sorted((luz(a), luz(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


MARCA = tokens(CSS, ":root")
CLARO = tokens(CSS, ':root, [data-tema="claro"]')
ESCURO = tokens(CSS, '[data-tema="escuro"]')


class Visual(unittest.TestCase):
    def test_contraste(self):
        pares = [("branco/acao", "#ffffff", t["acao"]) for t in (CLARO, ESCURO)]
        pares += [("branco/acao-forte", "#ffffff", t["acao-forte"]) for t in (CLARO, ESCURO)]
        for n in ("texto", "texto-fraco", "perigo"):
            pares += [(f"claro {n}/{f}", CLARO[n], c) for f, c in (("sup-1", CLARO["sup-1"]), ("creme", MARCA["creme"]))]
            pares += [(f"escuro {n}/{f}", ESCURO[n], ESCURO[f]) for f in ("fundo", "sup-1", "sup-2")]
        pares.append(("escuro destaque/sup-3", ESCURO["destaque"], ESCURO["sup-3"]))
        for nome, a, b in pares:
            with self.subTest(nome):
                self.assertGreaterEqual(contraste(a, b), 4.5)

    def test_documento_igual_ao_codigo(self):
        for seletor, codigo in ((":root", {**MARCA, **CLARO}), ('[data-tema="escuro"]', ESCURO)):
            documento = tokens(DOC, seletor)
            comuns = documento.keys() & codigo.keys()
            self.assertGreaterEqual(len(comuns), 8, "quase nada foi comparado")
            for n in comuns:
                with self.subTest(f"{seletor} --{n}"):
                    self.assertEqual(documento[n], codigo[n])

    def test_copias_da_cor_de_fundo(self):
        fundo = ESCURO["fundo"]
        manifesto = json.loads((RAIZ / "web/manifest.webmanifest").read_text("utf-8"))
        self.assertEqual({manifesto["theme_color"], manifesto["background_color"]}, {fundo})
        self.assertIn(f'content="{fundo}"', (RAIZ / "web/index.html").read_text("utf-8"))
        self.assertIn(f"backgroundColor: '{fundo}'", (RAIZ / "apps/windows/principal.js").read_text("utf-8"))
        self.assertIn(f'fill="{MARCA["marca-escura"]}"', (RAIZ / "web/icone.svg").read_text("utf-8"))


if __name__ == "__main__":
    unittest.main()
