"""Regras de senha e de nomes de arquivo. Nao prova nada sobre rede, video ou Windows."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from meudesk import auth
from meudesk.servidor import destino_livre


class Acesso(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        pasta = Path(self.tmp.name)
        for alvo, valor in (("DADOS", pasta), ("ARQUIVO", pasta / "s.json")):
            p = mock.patch.object(auth, alvo, valor)
            p.start()
            self.addCleanup(p.stop)
        self.cofre = auth.Cofre(1)
        self.cofre.definir_senha("uma senha boa")

    def test_senha(self):
        self.assertTrue(self.cofre.conferir("uma senha boa"))
        self.assertFalse(self.cofre.conferir("uma senha boA"))
        with self.assertRaises(ValueError):
            self.cofre.definir_senha("curta")

    def test_senha_nao_fica_em_texto_no_disco(self):
        self.assertNotIn("uma senha boa", auth.ARQUIVO.read_text())

    def test_bloqueia_depois_de_varios_erros(self):
        for _ in range(auth.ERROS_LIVRES - 1):
            self.cofre.conferir("x")
        self.assertEqual(self.cofre.espera(), 0)
        self.cofre.conferir("x")
        self.assertGreater(self.cofre.espera(), 0)

    def test_token(self):
        t = self.cofre.abrir()
        self.assertTrue(self.cofre.valida(t))
        for ruim in ("", None, "x"):
            self.assertFalse(self.cofre.valida(ruim))
        self.assertFalse(auth.Cofre(1).valida(t), "reiniciar o host tem de pedir a senha de novo")
        self.cofre.fechar(t)
        self.assertFalse(self.cofre.valida(t))


class Nomes(unittest.TestCase):
    def test_nunca_sai_da_pasta_nem_sobrescreve(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            for nome in ("../../a.txt", "..\\..\\a.txt", "C:\\x\\a.txt", "C:a.txt", "..", "", "CON", "nul.txt", "a:b"):
                self.assertEqual(destino_livre(p, nome).resolve().parent, p.resolve(), nome)
            self.assertEqual(destino_livre(p, "nul.txt").name, "_nul.txt")
            (p / "f.png").touch()
            self.assertEqual(destino_livre(p, "f.png").name, "f (2).png")


if __name__ == "__main__":
    unittest.main()
