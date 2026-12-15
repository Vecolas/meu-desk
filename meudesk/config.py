"""Le config.toml e decide onde ficam os dados do host.

Decisao: ajuste mora em config.toml; segredo mora fora do projeto, em
%LOCALAPPDATA%\\MeuDesk, para nunca ir parar num commit.
"""
import os
import tomllib
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
WEB = RAIZ / "web"
DADOS = Path(os.environ.get("MEUDESK_DADOS") or Path(os.environ["LOCALAPPDATA"]) / "MeuDesk")


def carregar() -> dict:
    with open(RAIZ / "config.toml", "rb") as f:
        cfg = tomllib.load(f)
    video = cfg["video"]
    if video["perfil_inicial"] not in video["perfis"]:
        raise SystemExit(f"config.toml: perfil_inicial '{video['perfil_inicial']}' nao existe em video.perfis")
    return cfg


def pasta_de_destino(cfg: dict) -> Path:
    destino = cfg["arquivos"]["destino"]
    pasta = Path(destino) if destino else Path.home() / "Downloads" / "MeuDesk"
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta
