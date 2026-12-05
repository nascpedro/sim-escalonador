"""Identificação de servidores e distribuição das folgas para o BS."""
import re


_ID_SERVIDOR = re.compile(r'(bs|ps|ds|ss)[0-9]+')


def tipo_servidor(id_tarefa):
    correspondencia = _ID_SERVIDOR.fullmatch(str(id_tarefa).casefold())
    return correspondencia.group(1) if correspondencia else None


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
