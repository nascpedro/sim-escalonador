"""Registro de chegadas aperiódicas e esporádicas do Projeto B."""
from models import EstadoSimulacao, Requisicao


def registrar_chegadas_b(estado: EstadoSimulacao) -> None:
    """Acrescenta à fila do snapshot apenas as chegadas do tick atual."""
    tick = estado.tick
    # A fila pode ser consumida antes de este mesmo tick ser consultado de novo.
    if estado.tick_ultimas_chegadas_b == tick:
        return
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
            estado.fila_requisicoes.append(Requisicao(tarefa.id, tick, prazo))
    estado.tick_ultimas_chegadas_b = tick
