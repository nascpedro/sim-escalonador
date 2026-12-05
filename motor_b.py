"""Ciclo das requisições do Projeto B; o estado mutável reside no snapshot."""
from collections import deque
import random

from chegadas_b import registrar_chegadas_b
from models import Atendimento
from scheduler import chave_prioridade
from servidores import selecionar_bs, tipo_servidor
from validacao import validar_inteiro


def eh_periodica(tarefa):
    return tarefa.periodo > 0 and tipo_servidor(tarefa.id) is None


def validar_configuracao(estado):
    tem_bs = False
    for tarefa in estado.tarefas:
        tipo = tipo_servidor(tarefa.id)
        if tipo and tipo != 'bs':
            raise ValueError(f'Servidor {tarefa.id!r} não está disponível na etapa 02a.')
        if tipo == 'bs':
            if tarefa.periodo <= 0:
                raise ValueError(f'Servidor {tarefa.id!r} deve ter período positivo.')
            tem_bs = True
    for tarefa in estado.tarefas:
        if tarefa.periodo <= 0:
            validar_inteiro(tarefa.duracao, f'duração da tarefa {tarefa.id!r}', 1)
            validar_inteiro(tarefa.prazo, f'prazo da tarefa {tarefa.id!r}', int(tarefa.periodo < 0))
        if tarefa.periodo < 0:
            if not tem_bs:
                raise ValueError(f'Tarefa esporádica {tarefa.id!r} sem servidor: não há atendimento direto.')
            if not tarefa.instantes_relativos:
                raise ValueError(f'Tarefa esporádica {tarefa.id!r} exige lista de ativações.')


def ha_trabalho(estado):
    if estado.fila_requisicoes or estado.atendimentos_b:
        return True
    for tarefa in estado.tarefas:
        if tarefa.periodo == 0 and tarefa.ingresso >= estado.tick:
            return True
        if tarefa.periodo < 0 and tarefa.ingresso + max(tarefa.instantes_relativos) >= estado.tick:
            return True
    return False


def _evento(tipo, tick, requisicao, atendimento=None):
    return dict(tipo=tipo, tick=tick, id_tarefa=requisicao.id_tarefa,
                ativacao=requisicao.ativacao, prazo_absoluto=requisicao.prazo_absoluto,
                id_servidor=atendimento.id_servidor if atendimento else None)


def ativar(estado):
    tick = estado.tick
    if estado.tick_ultimas_chegadas_b == tick:
        return
    # Ingresso é da tarefa/servidor; a liberação pertence a cada requisição.
    for tarefa in estado.tarefas:
        if tarefa.ingresso == tick and not eh_periodica(tarefa):
            estado.eventos.append(dict(tipo='chegada', tick=tick, id_tarefa=tarefa.id))
    for requisicao in registrar_chegadas_b(estado):
        estado.eventos.append(_evento('ativacao', tick, requisicao))


def _fila_ordenada(estado, *, considerar_prazo):
    ordem = {t.id: i for i, t in enumerate(estado.tarefas)}

    def prioridade(requisicao):
        fifo = (requisicao.ativacao, ordem[requisicao.id_tarefa])
        if not considerar_prazo:
            return fifo
        prazo = requisicao.prazo_absoluto
        return (prazo if prazo is not None else float('inf'), *fifo)

    return sorted([*estado.fila_requisicoes, *estado.atendimentos_b], key=prioridade)


def _selecionar_direto(estado, periodicas, sorteios):
    """Intercala prazos no EDF; no RM sobra CPU apenas depois das periódicas."""
    edf = estado.algoritmo == 'EDF'
    tarefas = {t.id: t for t in estado.tarefas}
    pedidos = deque(_fila_ordenada(estado, considerar_prazo=edf))
    prontas = deque(periodicas)
    escolhidas = []
    requisicoes = []
    vagas = len(estado.cpus)
    while vagas and (prontas or pedidos):
        if prontas and not (edf and pedidos):
            escolhidas.append(prontas.popleft())
        elif not prontas:
            requisicoes.append(pedidos.popleft())
        else:
            pedido = pedidos[0]
            chave_pedido = _chave_edf_pedido(pedido, tarefas[pedido.id_tarefa], estado.atendimentos_b)
            chave_periodica = chave_prioridade(prontas[0], 'EDF')
            if chave_periodica < chave_pedido:
                escolhidas.append(prontas.popleft())
            elif chave_pedido < chave_periodica:
                requisicoes.append(pedidos.popleft())
            else:
                antes_do_pedido = _sortear_empate_edf(pedido, prontas, chave_pedido, sorteios)
                # Consome as vencedoras à frente do pedido sem sortear o grupo de novo.
                quantidade = min(antes_do_pedido, vagas)
                for _ in range(quantidade):
                    escolhidas.append(prontas.popleft())
                vagas -= quantidade
                if not vagas:
                    break
                requisicoes.append(pedidos.popleft())
        vagas -= 1
    return escolhidas, requisicoes


def _sortear_empate_edf(pedido, prontas, chave, sorteios):
    # A ordem entre periódicas já foi sorteada pelo escalonador A. Inserir a
    # cabeça da fila numa posição uniforme dá a cada candidata a mesma chance.
    ordem = []
    for tarefa in prontas:
        if chave_prioridade(tarefa, 'EDF') != chave:
            break
        ordem.append(tarefa.id)
    posicao = random.randrange(len(ordem) + 1)
    ordem.insert(posicao, pedido.id_tarefa)
    sorteios.append(ordem)
    return posicao


def _chave_edf_pedido(pedido, tarefa, atendimentos):
    """Compara a cabeça da fila com uma periódica, sem alterar o FIFO interno."""
    atendimento = atendimentos.get(pedido)
    executava = atendimento is not None and atendimento.id_cpu is not None
    prazo = pedido.prazo_absoluto
    return (prazo if prazo is not None else float('inf'), int(not executava),
            tarefa.prazo, tarefa.ingresso, tarefa.duracao)


def despachar(estado, periodicas, sorteios):
    servidores = [t for t in estado.tarefas if tipo_servidor(t.id) == 'bs']
    if servidores:
        escolhidas = periodicas[:len(estado.cpus)]
        ativos = [t.id for t in servidores if t.ingresso <= estado.tick]
        atribuicoes = selecionar_bs(ativos, _fila_ordenada(estado, considerar_prazo=True),
                                   estado.atendimentos_b, len(estado.cpus) - len(escolhidas))
    else:
        escolhidas, requisicoes = _selecionar_direto(estado, periodicas, sorteios)
        atribuicoes = [(r, None) for r in requisicoes]
    _alocar(estado, estado.cpus[len(escolhidas):], atribuicoes)
    return escolhidas


def _alocar(estado, cpus_livres, atribuicoes):
    anteriores = {r: a.id_cpu for r, a in estado.atendimentos_b.items() if a.id_cpu is not None}
    for atendimento in estado.atendimentos_b.values():
        atendimento.id_cpu = None
    for cpu in estado.cpus:
        cpu.id_requisicao_alocada = None
    for cpu, (requisicao, servidor) in zip(cpus_livres, atribuicoes):
        atendimento = estado.atendimentos_b.get(requisicao)
        if atendimento is None:
            estado.fila_requisicoes.remove(requisicao)
            atendimento = Atendimento(requisicao, id_servidor=servidor)
            estado.atendimentos_b[requisicao] = atendimento
        atendimento.id_cpu = cpu.id_cpu
        cpu.id_requisicao_alocada = requisicao
    for requisicao, id_cpu in anteriores.items():
        atendimento = estado.atendimentos_b[requisicao]
        if atendimento.id_cpu is None:
            evento = _evento('preempcao', estado.tick, requisicao, atendimento)
            estado.eventos.append(dict(evento, id_cpu=id_cpu))


def executar(estado):
    tarefas = {t.id: t for t in estado.tarefas}
    for cpu in estado.cpus:
        requisicao = cpu.id_requisicao_alocada
        if requisicao is None:
            continue
        atendimento = estado.atendimentos_b[requisicao]
        atendimento.executado += 1
        evento = _evento('execucao', estado.tick, requisicao, atendimento)
        estado.eventos.append(dict(evento, id_cpu=cpu.id_cpu))
        id_tarefa = requisicao.id_tarefa
        if atendimento.executado == tarefas[id_tarefa].duracao:
            evento = _evento('conclusao', estado.tick + 1, requisicao, atendimento)
            estado.eventos.append(dict(evento, id_cpu=cpu.id_cpu))
            estado.conclusoes_b[id_tarefa] = estado.conclusoes_b.get(id_tarefa, 0) + 1
            estado.prazos_perdidos_b.discard(requisicao)
            del estado.atendimentos_b[requisicao]
            cpu.id_requisicao_alocada = None


def verificar_prazos(estado):
    limite = estado.tick + 1
    for requisicao in [*estado.fila_requisicoes, *estado.atendimentos_b]:
        prazo = requisicao.prazo_absoluto
        if prazo is not None and prazo <= limite and requisicao not in estado.prazos_perdidos_b:
            estado.prazos_perdidos_b.add(requisicao)
            estado.eventos.append(_evento('perda_prazo', limite, requisicao,
                                          estado.atendimentos_b.get(requisicao)))
