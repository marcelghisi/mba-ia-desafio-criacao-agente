# Regra é regra — Planejamento Geral do Projeto

## 1. Visão Geral

Um assistente para os moradores do Residencial Aurora, construído com Google ADK e exposto por uma API. Pelo chat, o morador reserva áreas comuns, cancela as próprias reservas, autoriza visitantes e consulta o regulamento. O modelo conduz a conversa, e o código decide o que é permitido: nenhuma mensagem fura as regras do condomínio.

O contrato completo está em [ENUNCIADO.md](ENUNCIADO.md). Em caso de divergência com este plano, vale o enunciado.

### Stack Tecnológica

- **Linguagem:** Python 3.12 ou superior, com `uv` (`pyproject.toml` e `uv.lock` versionados)
- **Agentes:** Google ADK na série 2, versão 2.2.0 ou superior, com a versão exata fixada
- **Modelos:** Gemini, com chave do Google AI Studio; o modelo de cada agente sai do research
- **API:** FastAPI, como no curso
- **Armazenamento:** a decidir no research

---

## 2. Arquitetura do Software

```
cliente HTTP ──▶ API (8000) ──▶ Runner do ADK ──▶ agente principal ──▶ especialistas ──▶ tools
                  │                  │                                                     │
                  │                  ▼                                                     ▼
                  │              sessões                                        dados do condomínio
                  └── rotas de verificação, sem passar pelo modelo ───────────────────────▲
```

- O apartamento é definido na criação da sessão, e as tools o leem da sessão.
- Os arquivos de `dados/` são o estado inicial e nunca são alterados.
- A API confere se a confirmação está pendente antes de retomar a execução.

### Subprojects

- `aurora/` — backend: pacote Python com API, agentes, tools e acesso aos dados. O `pyproject.toml` fica na raiz do repositório, e os testes ficam em `tests/`.

Não há frontend.

---

## 3. Fases do Projeto

### Fase 01 — Regra é regra

Entrega única, na ordem: dados e exclusividade, tools, agentes, confirmação, API, regulamento, reinício, fluxo do avaliador e README.

- Dados do condomínio carregados de `dados/` sem alterar os arquivos, com mudanças persistidas e um comando que restaura reservas e visitantes ao estado inicial
- Exclusividade de uma reserva ativa por área e data garantida no instante da gravação, com recusa normal para quem perde a disputa e código de reserva que nunca se repete
- Tools de reservas e visitantes que usam o apartamento da sessão e nunca expõem dados de outro apartamento, nem ao informar que uma data está ocupada
- Agente principal que distribui o trabalho entre pelo menos dois especialistas
- Confirmação obrigatória para reserva com taxa e autorização de visitante, pendente até a resposta pela API, executada uma única vez quando aprovada e sem efeito quando negada
- API com as rotas de sessões, mensagens, confirmações, eventos e verificação, seguindo caminhos, campos, formatos e códigos de status do enunciado
- Regulamento consultado sob demanda, sem trechos de capítulos de outros assuntos nos eventos da sessão e sem o texto nas instruções do agente principal
- Conversas, eventos, confirmações pendentes e dados do condomínio preservados após o reinício da API
- Execução reproduzível a partir de um clone limpo, com versões fixadas, `.env.example`, fluxo do avaliador aprovado e README com Arquitetura, Garantias e Como rodar

**Trechos do enunciado que as capacidades resumem.** O texto completo continua em [ENUNCIADO.md](ENUNCIADO.md), que prevalece. A preservação de confirmações pendentes após o reinício é decisão deste plano, a partir da recomendação das dicas finais.

| Ponto | Enunciado | Seção |
|---|---|---|
| Confirmação pelo sistema | "A confirmação precisa vir do sistema, não da conversa" | Requisitos, 2 |
| Confirmação fora de hora | "qualquer outro `id`, inclusive o de uma confirmação já respondida, recebe `409` e nada é executado" | Requisitos, 2 |
| Data ocupada | "o que chega à conversa é só se a data está livre ou ocupada, nunca de quem é a reserva" | Requisitos, 3 |
| Regulamento | "nenhum evento da sessão pode conter trechos de capítulos do regulamento que tratam de outros assuntos" | Requisitos, 5 |
| Disputa | "uma reserva vence e a outra é recusada com uma resposta normal, sem erro de servidor" | Requisitos, 6 |

**Entregáveis:** os 15 passos do fluxo do avaliador conferidos com o Gemini real, aprovação concluída após reinício da API e README com os comandos conferidos em clone limpo.

**Subprojetos:** `aurora`

**Fora do escopo:** interface visual, autenticação, pagamento e estorno, regras de antecedência, datas passadas, horários de uso e capacidade das áreas, duas respostas simultâneas para a mesma confirmação, comportamento para apartamento inexistente, tom e redação das respostas, evals e deploy. Testes automatizados não são exigidos pelo enunciado; aqui eles são escolha nossa, para provar as garantias.
