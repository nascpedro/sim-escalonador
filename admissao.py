"""Critério de utilização da disciplina para o Projeto B, sem alterar snapshots."""
from decimal import Context, Decimal, localcontext
from fractions import Fraction

from models import EstadoTarefa
from servidores import tipo_servidor
from validacao import (LIMITE_INSTANCIAS_ESPORADICAS, validar_algoritmo, validar_inteiro,
                       validar_intervalos_esporadicos)


class ErroAdmissao(ValueError):
    """Identifica o registro recusado, ou a configuração toda quando não há ID."""
    def __init__(self, motivo, id_tarefa=None):
        super().__init__(motivo)
        self.id_tarefa = id_tarefa


def validar_admissao(estado, algoritmo):
    """Valida a configuração candidata e conta apenas fluxos com taxa reservada."""
    algoritmo = validar_algoritmo(algoritmo)
    cpus = validar_inteiro(len(estado.cpus), 'quantidade de CPUs', 1)
    servidores = {t.id for t in estado.tarefas if tipo_servidor(t.id)}
    if servidores and any(a.id_servidor is None for a in estado.atendimentos_b.values()):
        raise ValueError('Não é possível incluir o primeiro servidor com atendimento direto em andamento.')

    taxas = []
    ids = set()
    for tarefa in estado.tarefas:
        if tarefa.id in ids:
            raise ValueError(f'ID duplicado na admissão: {tarefa.id!r}.')
        ids.add(tarefa.id)
        tipo = tipo_servidor(tarefa.id)
        try:
            _validar_registro(tarefa, tipo, servidores, cpus)
        except ValueError as erro:
            raise ErroAdmissao(str(erro), tarefa.id) from erro
        if tipo in ('ps', 'ds', 'ss') or (
                tipo is None and tarefa.periodo > 0 and tarefa.estado_tarefa != EstadoTarefa.FINALIZADA):
            taxas.append(Fraction(tarefa.duracao, tarefa.periodo))

    utilizacao = sum(taxas, Fraction(0))
    n = len(taxas)
    if _excede_teto(utilizacao, algoritmo, n, cpus):
        teto = _teto_para_mensagem(algoritmo, n, cpus)
        aproximado = ' (aprox.)' if algoritmo == 'RM' and n > 1 else ''
        unidade = 'CPU' if cpus == 1 else 'CPUs'
        try:
            detalhe = str(utilizacao)
        except ValueError:
            # Os campos cabem em decimal, mas a fração reduzida da soma pode não caber.
            detalhe = '(fração omitida: excede o limite de conversão decimal)'
        raise ErroAdmissao(f'Admissão {algoritmo}: utilização {detalhe} excede o teto '
                         f'{teto:.6g}{aproximado} para {cpus} {unidade} (n={n} fluxos com taxa).')


def _excede_teto(utilizacao, algoritmo, n, cpus):
    if algoritmo == 'EDF' or n == 1:
        return utilizacao > cpus
    if n == 0:
        return False  # Sem fluxos, U = 0 e o teto RM adotado também é zero.
    # U <= m*n*(2**(1/n) - 1) equivale a (1 + U/(m*n))**n <= 2.
    base = 1 + utilizacao / (cpus * n)
    return base.numerator**n > 2 * base.denominator**n


def _teto_para_mensagem(algoritmo, n, cpus):
    """EDF §2.4.2 e RM §2.4.1, ambos com o multiplicador indicado pelo professor."""
    if algoritmo == 'EDF' or n == 1:
        return cpus
    if n == 0:
        return 0
    # A aproximação do teto irracional do RM não participa da decisão.
    with localcontext(Context(prec=50)):
        return cpus * n * ((Decimal(2).ln() / n).exp() - 1)


def _validar_registro(tarefa, tipo, servidores, cpus):
    id_ = tarefa.id
    nome = f'servidor {id_!r}' if tipo else f'tarefa {id_!r}'
    validar_inteiro(tarefa.ingresso, f'ingresso da configuração de {nome}', 0)
    validar_inteiro(tarefa.duracao, f'duração de {nome}', 1)
    periodo = tarefa.periodo
    if type(periodo) is not int:
        raise ValueError(f'{nome} deve ter período inteiro.')
    if tipo and periodo <= 0:
        raise ValueError(f'Servidor {id_!r} deve ter período positivo.')
    validar_inteiro(tarefa.prazo, f'prazo de {nome}', 0 if periodo == 0 else 1)

    if periodo < 0:
        _validar_esporadica(tarefa, servidores)
    elif tarefa.instantes_relativos:
        raise ValueError(f'{nome} não é esporádica: deixe a lista de ativações vazia.')

    if tipo == 'bs':
        return  # Usa folgas; não promete executar a duração registrada.
    if tipo:
        if tarefa.duracao > cpus * periodo:
            unidade = 'CPU' if cpus == 1 else 'CPUs'
            raise ValueError(f'Servidor {id_!r}: capacidade {tarefa.duracao} excede o máximo '
                             f'{cpus * periodo} por período de {periodo} ticks em {cpus} {unidade}.')
        return  # O prazo do servidor orienta a prioridade, não é de uma ocorrência real.
    if periodo > 0 and tarefa.duracao > periodo:
        raise ValueError(f'Tarefa periódica {id_!r}: duração {tarefa.duracao} excede o período {periodo}; '
                         'as ocorrências da mesma tarefa não executam em paralelo.')
    if tarefa.prazo and tarefa.duracao > tarefa.prazo:
        raise ValueError(f'Tarefa {id_!r}: duração {tarefa.duracao} excede o prazo {tarefa.prazo}; '
                         'uma ocorrência executa em no máximo uma CPU por tick.')


def _validar_esporadica(tarefa, servidores):
    nome = f'Tarefa esporádica {tarefa.id!r}'
    if not servidores:
        raise ValueError(f'{nome} sem servidor: não há atendimento direto.')
    instantes = tarefa.instantes_relativos
    if not instantes:
        raise ValueError(f'{nome} exige lista de ativações.')
    if len(instantes) > LIMITE_INSTANCIAS_ESPORADICAS:
        raise ValueError(f'{nome} aceita até {LIMITE_INSTANCIAS_ESPORADICAS} ativações.')
    for instante in instantes:
        validar_inteiro(instante, f'instante relativo de {nome}', 0)
    try:
        validar_intervalos_esporadicos(instantes, abs(tarefa.periodo))
    except ValueError as erro:
        raise ValueError(f'{nome}: {erro}') from erro
