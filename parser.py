"""Leitura dos arquivos de configuração dos Projetos A e B, sem interface gráfica."""

from pathlib import Path

from models import Cpu, EstadoSimulacao, TCB, normalizar_id, validar_caracteres_id
import padroes
from servidores import tipo_servidor
from validacao import (LIMITE_INSTANCIAS_ESPORADICAS, normalizar_cor, validar_algoritmo,
                       validar_inteiro, validar_intervalos_esporadicos)


def carregar_configuracao(caminho):
    """Retorna estado inicial, algoritmo e avisos, sem executar a simulação.

    Etapas: ler linhas → cabeçalho → tarefas → estado inicial.
    Campos vazios recebem padrões com aviso. Formato e valores explícitos
    inválidos são erros com linha; aperiódicas válidas são ignoradas com aviso.
    """
    return _carregar_configuracao(caminho, projeto_b=False)


def carregar_configuracao_b(caminho, *, linhas=None):
    """Lê os registros B; o motor opt-in decide a admissão da carga inicial."""
    return _carregar_configuracao(caminho, projeto_b=True, linhas=linhas)


def _carregar_configuracao(caminho, *, projeto_b, linhas=None):
    registros, quantidade_linhas = _ler_registros(caminho)
    if not registros:
        raise ValueError('Linha 1: cabeçalho ausente.')
    avisos = []
    linha, texto = registros[0]
    algoritmo, quantum, quantidade_cpus = _ler_cabecalho(texto, linha, avisos)
    if len(registros) == 1:
        raise ValueError(f'Linha {quantidade_linhas + 1}: esperado pelo menos um registro de tarefa.')
    tarefas = _ler_tarefas(registros[1:], avisos, projeto_b=projeto_b)
    estado = EstadoSimulacao(0, tarefas, [Cpu(i) for i in range(quantidade_cpus)], quantum)
    if linhas is not None:  # O parser B inclui exatamente um TCB por registro válido.
        linhas.update((t.id, registro[0]) for t, registro in zip(tarefas, registros[1:]))
        linhas[None] = linha  # Cabeçalho: referência para o teste global de utilização.
    return estado, algoritmo, avisos


def _ler_registros(caminho):
    """Lê UTF-8 e mantém números físicos das linhas, ignorando apenas as vazias."""
    try:
        with open(caminho, encoding='utf-8-sig') as arquivo:
            linhas = arquivo.readlines()
    except OSError as erro:
        raise OSError(erro.errno, f"Não foi possível ler {caminho}: {erro.strerror}", erro.filename) from erro
    except UnicodeDecodeError as erro:
        # O offset do leitor de texto pode ser relativo a um bloco do arquivo.
        contexto = 'Linha indisponível'
        try:
            Path(caminho).read_bytes().decode('utf-8-sig')
        except UnicodeDecodeError as completo:
            cr, lf = bytes([13]), bytes([10])
            prefixo = completo.object[:completo.start].replace(cr + lf, lf).replace(cr, lf)
            contexto = f'Linha {prefixo.count(lf) + 1}'
        except OSError:
            pass  # O arquivo mudou entre a leitura e o diagnóstico.
        raise ValueError(f"{contexto}: não foi possível decodificar como UTF-8: {erro}") from erro
    registros = []
    for numero, texto in enumerate(linhas, 1):
        if texto.strip():
            registros.append((numero, texto))
    return registros, len(linhas)


def _ler_cabecalho(texto, linha, avisos):
    """Lê algoritmo, quantum e quantidade de CPUs da primeira linha útil."""
    campos = _campos(texto, 3, linha)
    algoritmo, quantum, quantidade_cpus = _preencher_padroes(campos,
        ('algoritmo', 'quantum', 'qtde_cpus'),
        (padroes.ALGORITMO, padroes.QUANTUM, padroes.QUANTIDADE_CPUS), linha, avisos)
    try:
        algoritmo = validar_algoritmo(algoritmo)
    except ValueError as erro:
        raise ValueError(f"Linha {linha}: {erro} Recebido {algoritmo!r}.") from erro
    quantum = _inteiro(quantum, "quantum", 0, linha)
    quantidade_cpus = _inteiro(quantidade_cpus, "qtde_cpus", 1, linha)
    return algoritmo, quantum, quantidade_cpus


def _ler_tarefas(registros, avisos, *, projeto_b):
    """Reserva sugestões e valida registros antes de decidir quais incluir."""
    tarefas = []
    ids = set()
    cores = set()
    linhas_tarefas = [(linha, _campos(texto, 7, linha)) for linha, texto in registros]
    # Reserva os valores explícitos de todo o arquivo: uma sugestão na primeira
    # linha não pode ocupar o ID ou a cor que o usuário informou numa linha posterior.
    reservados = {normalizar_id(c[0]) for _, c in linhas_tarefas if c[0]}
    cores_reservadas = {c[1].lstrip('#').upper() for _, c in linhas_tarefas if c[1]}
    for linha, campos in linhas_tarefas:
        sugestao = padroes.sugerir_tarefa(reservados, cores_reservadas)
        _preencher_padroes(campos, ('id', 'cor', 'ingresso', 'duracao', 'periodo', 'prazo'),
                          (sugestao['id_tarefa'], sugestao['cor'], sugestao['ingresso'],
                           sugestao['duracao'], sugestao['periodo'], sugestao['prazo']), linha, avisos)
        tarefa = _ler_tarefa(campos, linha, ids, projeto_b=projeto_b)
        reservados.add(tarefa.id)
        cores_reservadas.add(tarefa.cor.lstrip('#'))
        ids.add(tarefa.id)
        # Valida o registro antes de ignorá-lo; um período zero não encobre erros.
        if not projeto_b and tarefa.periodo == 0:
            avisos.append(f"Linha {linha}: tarefa {tarefa.id!r} aperiódica ignorada no Projeto A.")
            continue
        if tarefa.cor in cores:
            raise ValueError(f"Linha {linha}: cor repetida {tarefa.cor}; cada tarefa incluída deve ter cor diferente.")
        cores.add(tarefa.cor)
        tarefas.append(tarefa)
    return tarefas


def _ler_tarefa(campos, linha, ids_existentes, *, projeto_b):
    """Converte um registro em TCB, sem modificar o conjunto de IDs recebido.

    O ID é verificado primeiro para preservar a ordem das mensagens de erro.
    Uma tarefa aperiódica também é validada, mesmo quando ignorada no Projeto A.
    """
    identificador, cor, ingresso, duracao, periodo, prazo, eventos = campos
    identificador = normalizar_id(identificador)
    if identificador in ids_existentes:
        raise ValueError(f"Linha {linha}: id duplicado: {identificador!r}.")
    try:
        cor = normalizar_cor(cor)
    except ValueError as erro:
        raise ValueError(f"Linha {linha}: {erro}") from erro
    ingresso = _inteiro(ingresso, "ingresso", 0, linha)
    duracao = _inteiro(duracao, "duracao", 1, linha)
    periodo = _inteiro(periodo, "periodo", None if projeto_b else 0, linha)
    if projeto_b and tipo_servidor(identificador) and periodo <= 0:
        raise ValueError(f"Linha {linha}: servidor {identificador!r} deve ter período positivo.")
    # Prazo zero é aceito para aperiódicas, inclusive quando ignoradas no Projeto A.
    prazo = _inteiro(prazo, "prazo", 0 if periodo == 0 else 1, linha)
    tarefa = TCB(identificador, cor, ingresso, duracao, periodo, prazo)
    if projeto_b:
        tarefa.instantes_relativos = _ler_instantes_relativos(eventos, periodo, linha)
    return tarefa


def _ler_instantes_relativos(texto, periodo, linha):
    if periodo >= 0:
        if texto:
            if periodo == 0:
                raise ValueError(f"Linha {linha}: tarefa aperiódica com lista preenchida; deixe a lista vazia.")
            raise ValueError(f"Linha {linha}: só tarefa esporádica aceita lista de ativações; deixe a lista vazia.")
        return []
    if not texto:
        raise ValueError(
            f"Linha {linha}: lista esporádica vazia; informe, por exemplo, 0 "
            "(primeira ocorrência no ingresso)."
        )
    contexto = f'Linha {linha}'
    instantes = converter_offsets(texto, contexto=contexto)
    try:
        validar_intervalos_esporadicos(instantes, abs(periodo))
    except ValueError as erro:
        raise ValueError(f"{contexto}: {erro}") from erro
    return instantes


def converter_offsets(texto, *, contexto='Campo offsets'):
    """Converte a mesma notação no arquivo e na inclusão manual."""
    if not texto.strip():
        return []
    tokens = texto.split(',')
    limite = LIMITE_INSTANCIAS_ESPORADICAS
    if len(tokens) > limite:
        raise ValueError(
            f"{contexto}: lista esporádica com {len(tokens)} entradas; reduza para até {limite}."
        )
    instantes = []
    for posicao, token in enumerate(tokens, 1):
        token = token.strip()
        if not (token.isascii() and token.isdecimal()):
            raise ValueError(
                f"{contexto}: o instante na posição {posicao} deve ser um inteiro não negativo; "
                "use apenas dígitos, como 0, e separe os instantes por vírgula."
            )
        try:
            instantes.append(int(token))
        except ValueError as erro:
            raise ValueError(
                f"{contexto}: o instante na posição {posicao} tem dígitos demais; "
                "informe um valor com menos dígitos."
            ) from erro
    return instantes


def _campos(texto, quantidade, linha):
    """Separa campos, removendo apenas um terminador opcional extra."""
    brutos = texto.split(';')
    if quantidade == 7:
        # Verifica o ID antes de strip(): um controle nas bordas não é um padrão vazio.
        try:
            validar_caracteres_id(brutos[0])
        except ValueError as erro:
            raise ValueError(f'Linha {linha}: {erro}') from erro
    campos = [campo.strip() for campo in brutos]
    # A lista de eventos vazia também pode vir sem o ';' final.
    if quantidade == 7 and len(campos) == 6:
        campos.append("")
    # Não remover o sétimo campo vazio: ele representa a lista de eventos.
    if len(campos) == quantidade + 1 and campos[-1] == "":
        campos.pop()
    if len(campos) != quantidade:
        raise ValueError(f"Linha {linha}: esperados {quantidade} campos; encontrados {len(campos)}.")
    return campos


def _preencher_padroes(campos, nomes, valores, linha, avisos):
    """Campo vazio é opção pelo padrão; valor informado nunca é substituído."""
    for i, (nome, valor) in enumerate(zip(nomes, valores)):
        if campos[i] == '':
            campos[i] = str(valor)
            avisos.append(f'Linha {linha}: {nome} vazio; usado padrão {valor!r}.')
    return campos


def _inteiro(texto, nome, minimo, linha):
    """Converte um campo numérico e verifica o limite mínimo, se houver."""
    try:
        valor = int(texto)
    except ValueError as erro:
        raise ValueError(f"Linha {linha}: {nome} deve ser inteiro; recebido {texto!r}.") from erro
    if minimo is None:
        return valor
    try:
        return validar_inteiro(valor, nome, minimo)
    except ValueError as erro:
        raise ValueError(f"Linha {linha}: {erro} Recebido {valor}.") from erro
