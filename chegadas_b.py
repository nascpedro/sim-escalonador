"""Registro de chegadas aperiódicas e esporádicas do Projeto B."""
from models import EstadoSimulacao, Requisicao


def registrar_chegadas_b(estado: EstadoSimulacao) -> list[Requisicao]:
    """Acrescenta à fila do snapshot e retorna as novas chegadas do tick."""
    tick = estado.tick
    # A fila pode ser consumida antes de este mesmo tick ser consultado de novo.
    if estado.tick_ultimas_chegadas_b == tick:
        return []
    novas = []
    for tarefa in estado.tarefas:
        relativo = tick - tarefa.ingresso
        if tarefa.periodo == 0:
            chegou = relativo == 0
        elif tarefa.periodo < 0:
            chegou = relativo in tarefa.instantes_relativos
        else:
            continue
        if chegou:
            prazo = tick + tarefa.prazo if tarefa.prazo > 0 else None
            novas.append(Requisicao(tarefa.id, tick, prazo))
    estado.fila_requisicoes.extend(novas)
    estado.tick_ultimas_chegadas_b = tick
    return novas
