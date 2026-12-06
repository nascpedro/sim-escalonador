"""Políticas de orçamento dos servidores do Projeto B."""
from copy import copy
import re

from models import EstadoTarefa, OrcamentoServidor


_ID_SERVIDOR = re.compile(r'(bs|ps|ds|ss)[0-9]+')


def tipo_servidor(id_tarefa):
    correspondencia = _ID_SERVIDOR.fullmatch(str(id_tarefa).casefold())
    return correspondencia.group(1) if correspondencia else None


def preparar_orcamento(estado, servidor, tipo):
    """Avança a política de saldo e devolve a janela usada na prioridade EDF."""
    tick = estado.tick
    orcamento = estado.orcamentos_b.setdefault(servidor.id, OrcamentoServidor())
    deslocamento = (tick - servidor.ingresso) % servidor.periodo
    if tipo == 'ss':
        if tick == servidor.ingresso:
            orcamento.saldo = servidor.duracao
        orcamento.saldo += orcamento.reposicoes.pop(tick, 0)
    elif deslocamento == 0:
        orcamento.saldo = servidor.duracao
    return tick - deslocamento


def candidata_periodica(servidor, orcamento, inicio_janela):
    """Projeta a prioridade para o escalonador A, sem alocar o TCB do servidor."""
    candidata = copy(servidor)
    candidata.prazo_absoluto = inicio_janela + servidor.prazo
    candidata.estado_tarefa = EstadoTarefa.EXECUTANDO if orcamento.executou else EstadoTarefa.PRONTA
    return candidata


def fechar_orcamentos(estado, servidores, consumos):
    """Debita só o trabalho executado; PS descarta a sobra sem pedidos elegíveis."""
    reservados = {a.id_servidor for a in estado.atendimentos_b.values()}
    for servidor in servidores:
        orcamento = estado.orcamentos_b.get(servidor.id)
        if orcamento is None:
            continue
        consumo = consumos[servidor.id]
        orcamento.executou = consumo > 0
        orcamento.saldo -= consumo
        tipo = tipo_servidor(servidor.id)
        if tipo == 'ss' and consumo:
            vencimento = orcamento.inicio_intervalo + servidor.periodo
            orcamento.reposicoes[vencimento] = orcamento.reposicoes.get(vencimento, 0) + consumo
        elif tipo == 'ps' and not estado.fila_requisicoes and servidor.id not in reservados:
            orcamento.saldo = 0


def selecionar_bs(servidores_ativos, fila_ordenada, atendimentos, vagas):
    """Distribui pedidos distintos pelas folgas, preservando vínculos anteriores."""
    if not servidores_ativos or vagas <= 0:
        return []
    carga = dict.fromkeys(servidores_ativos, 0)
    escolhidas = []
    for requisicao in fila_ordenada[:vagas]:
        atendimento = atendimentos.get(requisicao)
        if atendimento is not None:
            servidor = atendimento.id_servidor
        else:
            # O dicionário preserva a ordem de configuração no empate.
            servidor = min(carga, key=carga.__getitem__)
        carga[servidor] += 1
        escolhidas.append((requisicao, servidor))
    return escolhidas
