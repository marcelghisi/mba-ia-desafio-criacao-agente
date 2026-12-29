"""O regulamento interno, separado por capítulo."""

import re
from dataclasses import dataclass
from functools import cache

from aurora import config

_TITULO = re.compile(r"^## Capítulo [IVXLC]+: (.+)$", re.MULTILINE)


@dataclass(frozen=True)
class Capitulo:
    numero: int
    titulo: str
    texto: str


@cache
def capitulos() -> tuple[Capitulo, ...]:
    """Todos os capítulos, numerados a partir de 1 na ordem do arquivo."""
    conteudo = (config.DIRETORIO_DADOS / "regulamento.md").read_text(encoding="utf-8")
    titulos = list(_TITULO.finditer(conteudo))
    fins = [titulo.start() for titulo in titulos[1:]] + [len(conteudo)]
    return tuple(
        Capitulo(numero, titulo[1].strip(), conteudo[titulo.start() : fim].strip())
        for numero, (titulo, fim) in enumerate(zip(titulos, fins), start=1)
    )


def indice() -> str:
    """Só números e títulos, para escolher o capítulo sem carregar os textos."""
    return "\n".join(f"{c.numero}. {c.titulo}" for c in capitulos())


def capitulo(numero: int) -> Capitulo | None:
    return next((c for c in capitulos() if c.numero == numero), None)
