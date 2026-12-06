"""Intervalos do histórico, sem dependência de biblioteca gráfica."""
from models import EstadoTarefa


def _estava_pronta_no_intervalo(tarefa, executadas, ativadas):
    """Indica se a tarefa aguardou CPU em [t, t+1), incluindo ativação no próprio tick t."""
    if tarefa.id in executadas:
        return False
    if tarefa.estado_tarefa in (EstadoTarefa.PRONTA, EstadoTarefa.EXECUTANDO):
        return True
    # A chegada pode ocorrer neste próprio intervalo. Usar só o
    # estado anterior esconderia a primeira espera por uma CPU.
    return tarefa.estado_tarefa == EstadoTarefa.AGUARDANDO and tarefa.id in ativadas


def _trechos_do_intervalo(anterior, posterior, fim, tipos_b):
    """Extrai os trechos unitários de suspensão, espera (pronta), execução e CPU ociosa em [t, t+1)."""
    cores = {t.id: '#' + t.cor.lstrip('#') for t in anterior.tarefas}
    executadas = {e['id_tarefa'] for e in posterior.eventos if e['tipo'] == 'execucao'}
    ativadas = {e['id_tarefa'] for e in posterior.eventos
                if e['tipo'] == 'ativacao' and e['tick'] == anterior.tick}
    pendentes = {r.id_tarefa for r in anterior.fila_requisicoes}
    pendentes.update(r.id_tarefa for r in anterior.atendimentos_b)
    trechos = []
    for tarefa in anterior.tarefas:
        categoria = tipos_b.get(tarefa.id)
        if categoria == 'Servidor':
            continue
        if categoria:
            pronta = tarefa.id not in executadas and (tarefa.id in pendentes or tarefa.id in ativadas)
        else:
            pronta = _estava_pronta_no_intervalo(tarefa, executadas, ativadas)
        if tarefa.estado_tarefa == EstadoTarefa.SUSPENSA:
            trechos.append(('suspensa', tarefa.id, None, '#151515', None, anterior.tick, posterior.tick))
        elif pronta:
            trechos.append(('pronta', tarefa.id, None, '', None, anterior.tick, posterior.tick))
    for evento in posterior.eventos:
        tipo, tick = evento['tipo'], evento['tick']
        if not 0 <= tick < fim:
            continue
        if tipo == 'execucao':
            id_ = evento['id_tarefa']
            vinculo = None
            if 'id_servidor' in evento:
                servidor = evento['id_servidor']
                vinculo = (evento['ativacao'], servidor, cores.get(servidor))
            trechos.append((tipo, id_, evento['id_cpu'], cores[id_], vinculo, tick, tick + 1))
        elif tipo == 'cpu_desligada':
            trechos.append((tipo, None, evento['id_cpu'], '#d9dde2', None, tick, tick + 1))
    return trechos


def _unir_trechos_contiguos(grupos, trechos, fronteiras):
    """Une intervalos adjacentes da mesma tarefa/CPU/cor sem atravessar eventos da tarefa."""
    for tipo, id_, cpu, cor, vinculo, a, b in trechos:
        grupo = grupos.setdefault((tipo, id_, cpu, cor, vinculo), [])
        if grupo and grupo[-1][1] == a and (id_, a) not in fronteiras:
            grupo[-1][1] = b
        else:
            grupo.append([a, b])


def coletar_intervalos(estados, eventos, fim, tipos_b):
    """Converte eventos em trechos e une vizinhos sem atravessar eventos da tarefa."""
    fronteiras = set()
    for evento in eventos:
        ids = evento.get('ordem', []) if evento['tipo'] == 'sorteio' else [evento['id_tarefa']]
        fronteiras.update((id_, evento['tick']) for id_ in ids)
    grupos = {}
    for anterior, posterior in zip(estados, estados[1:]):
        trechos = _trechos_do_intervalo(anterior, posterior, fim, tipos_b)
        _unir_trechos_contiguos(grupos, trechos, fronteiras)
    return grupos
