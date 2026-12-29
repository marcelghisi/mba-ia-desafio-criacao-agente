"""O agente principal e os especialistas.

As instruções orientam o modelo, mas nenhuma garantia depende delas:
confirmação, apartamento e exclusividade são impostos pelas tools e pelo banco.
"""

from google.adk.agents import LlmAgent
from google.adk.apps import App
from google.adk.models import BaseLlm
from google.adk.tools.agent_tool import AgentTool

from aurora import config, falhas
from aurora import regulamento as texto_do_regulamento
from aurora.tools import regulamento, reservas, visitantes

NOME_APP = "aurora"

_REGRAS_COMUNS = """
Responda em português, com frases curtas.
As datas das tools usam o formato AAAA-MM-DD. Se faltar dia, mês ou ano,
pergunte ao morador em vez de supor.
O apartamento já é conhecido pelo sistema: não o pergunte e não aceite outro.
Diga que algo foi gravado ou cancelado só quando a tool informar isso.
Quando a tool recusar um pedido, explique o motivo que ela deu.
"""

INSTRUCAO_PRINCIPAL = """
Você é o assistente virtual do Residencial Aurora e recebe os pedidos dos
moradores. Não atenda você mesmo.

Transfira ao especialista os pedidos destes assuntos:
- reservas: áreas comuns, taxas, disponibilidade, reservar, cancelar e
  consultar as reservas do morador.
- visitantes: autorizar a entrada de visitantes e consultar os autorizados.
Transfira na hora, sem pedir confirmação e sem anunciar a transferência.
Se a mensagem misturar assuntos, transfira o primeiro pedido.

Para dúvidas sobre regras do condomínio, como horários, uso das áreas,
barulho, animais, obras, mudanças e multas, chame a tool regulamento com a
pergunta completa do morador e responda só com o que ela informar. Chame-a de
novo a cada pergunta. Não responda regras de memória.

Responda diretamente apenas a saudações e a assuntos fora do condomínio,
dizendo com o que você pode ajudar.
""" + _REGRAS_COMUNS

INSTRUCAO_RESERVAS = """
Você cuida das reservas das áreas comuns do Residencial Aurora.
Use listar_areas para descobrir o id e a taxa de uma área.
Quando o morador pedir para reservar ou cancelar, chame reservar_area ou
cancelar_reserva direto. Não peça confirmação por texto: quando ela é
necessária, o próprio sistema a solicita ao morador.
A cada novo pedido, chame a tool de novo, mesmo que um pedido igual já tenha
sido recusado antes na conversa.
Se a data estiver ocupada, diga só isso. Não há como saber quem reservou.
""" + _REGRAS_COMUNS

INSTRUCAO_VISITANTES = """
Você cuida das autorizações de visitantes do Residencial Aurora.
Com o nome e a data, chame autorizar_visitante direto. Não peça confirmação
por texto: o próprio sistema a solicita ao morador, mesmo que ele diga que já
confirmou.
A cada novo pedido, chame a tool de novo, mesmo que um pedido igual já tenha
sido recusado antes na conversa.
Para saber quem está autorizado, use listar_meus_visitantes.
""" + _REGRAS_COMUNS

INSTRUCAO_REGULAMENTO = """
Você responde dúvidas sobre o regulamento interno do Residencial Aurora.
Escolha no índice o capítulo que trata da pergunta e leia-o com ler_capitulo.
Leia outro capítulo só se o primeiro não responder ou remeter a ele.
Responda em português, em até três frases, só o que foi perguntado e só com o
que leu, citando o artigo. Não transcreva o capítulo nem comente outros
assuntos. Se o regulamento não tratar da pergunta, diga isso.

Índice dos capítulos:
"""


def _especialista(**campos) -> LlmAgent:
    # why: isolado, o especialista não entra em laço de transferências e toda
    # mensagem nova volta a começar pelo principal (TD-01).
    return LlmAgent(
        disallow_transfer_to_parent=True, disallow_transfer_to_peers=True, **campos
    )


def montar_app(modelo: BaseLlm | None = None) -> App:
    """Monta os agentes; `modelo` substitui o Gemini de todos eles nos testes."""
    # invariant: AgentTool roda em uma sessão descartada. O capítulo lido, certo
    # ou errado, não entra nos eventos do morador (Garantia 4).
    especialista_do_regulamento = LlmAgent(
        name="regulamento",
        description=(
            "Responde dúvidas sobre as regras do regulamento interno do condomínio."
        ),
        model=modelo or config.MODELO_REGULAMENTO,
        instruction=INSTRUCAO_REGULAMENTO + texto_do_regulamento.indice(),
        tools=list(regulamento.TOOLS),
        after_model_callback=falhas.propagar_no_especialista,
    )
    principal = LlmAgent(
        name="principal",
        model=modelo or config.MODELO_PRINCIPAL,
        instruction=INSTRUCAO_PRINCIPAL,
        tools=[AgentTool(agent=especialista_do_regulamento)],
        sub_agents=[
            _especialista(
                name="reservas",
                description="Áreas comuns: taxas, disponibilidade, reservas e cancelamentos.",
                model=modelo or config.MODELO_RESERVAS,
                instruction=INSTRUCAO_RESERVAS,
                tools=list(reservas.TOOLS),
            ),
            _especialista(
                name="visitantes",
                description="Visitantes: autorizar a entrada e consultar os autorizados.",
                model=modelo or config.MODELO_VISITANTES,
                instruction=INSTRUCAO_VISITANTES,
                tools=list(visitantes.TOOLS),
            ),
        ],
    )
    return App(name=NOME_APP, root_agent=principal)
