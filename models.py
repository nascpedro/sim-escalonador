from dataclasses import dataclass, field
from enum import Enum, auto


def validar_caracteres_id(texto):
    """Recusa caracteres que não podem ser representados no texto do SVG (XML 1.0)."""
    for caractere in texto:
        codigo = ord(caractere)
        if ((codigo < 0x20 and caractere not in '\t\n\r')
                or 0xD800 <= codigo <= 0xDFFF or codigo in (0xFFFE, 0xFFFF)):
            raise ValueError(f'ID da tarefa contém o caractere U+{codigo:04X}, inválido em XML.')


def normalizar_id(valor):
    """Mesma identidade no arquivo e na inclusão manual: 01 = 1; Tarefa = tarefa."""
    if type(valor) not in (int, str):
        raise ValueError('id da tarefa não pode ser vazio e deve ser inteiro ou texto.')
    texto = str(valor)
    validar_caracteres_id(texto)
    texto = texto.strip()
    if not texto:
        raise ValueError('id da tarefa não pode ser vazio e deve ser inteiro ou texto.')
    try:
        return int(texto)
    except ValueError:
        return texto.casefold()


@dataclass
class Ocorrencia:
    """Uma ativação que espera a ocorrência anterior da mesma tarefa terminar."""
    ativacao: int
    prazo_absoluto: int
    perdeu_prazo: bool = False


@dataclass(frozen=True)
class Requisicao:
    """Chegada do Projeto B identificada pela tarefa e pelo tick de ativação."""
    id_tarefa: int | str
    ativacao: int
    prazo_absoluto: int | None


@dataclass
class Atendimento:
    """Progresso de uma requisição retirada da fila, inclusive se preemptada."""
    requisicao: Requisicao
    id_servidor: int | str | None = None
    executado: int = 0
    id_cpu: int | None = None


@dataclass
class OrcamentoServidor:
    """Saldo compartilhado entre CPUs e evolução de um único servidor no histórico."""
    saldo: int = 0
    reposicoes: dict[int, int] = field(default_factory=dict)
    inicio_intervalo: int | None = None
    executou: bool = False  # Algum pedido usou o servidor no intervalo anterior.

#Definições das classes representando dados a serem usados na simulação (TCB, CPU, Estado/Snapshot)

#Task Control Block (TCB) - Estrutura de dados que representa uma tarefa
class TCB:
    def __init__(self, id_tarefa: int | str, cor: str, ingresso: int, duracao:int, periodo:int, prazo:int):
    #atributos estaticos (serão lidos do arquivo de inicialização):
        self.id = id_tarefa
        self.cor = cor 
        self.ingresso = ingresso
        self.duracao = duracao
        self.periodo = periodo
        self.prazo = prazo
        # Agenda relativa do Projeto B; não contém ocorrências do motor.
        self.instantes_relativos: list[int] = []

    #atributos dinâmicos (alteram a cada tick durante a simulação):
        self.estado_tarefa = EstadoTarefa.AGUARDANDO #AGUARDANDO, PRONTA, EXECUTANDO, SUSPENSA, FINALIZADA
        self.id_cpu_atual = None
        self.tempo_exec_instancia = 0 #Quanto tempo a tarefa executou no ciclo atual
        self.tempo_exec_quantum = 0 # Execução na fatia atual; não é o total da ocorrência
        self.prazo_absoluto = ingresso + prazo
        self.instancias_concluidas = 0 
        self.perdeu_prazo = False
        # A ocorrência atual usa os campos acima. As demais esperam em FIFO;
        # nunca executamos duas ocorrências da mesma tarefa em CPUs diferentes.
        self.ocorrencias_pendentes = []


class EstadoTarefa(Enum):
    AGUARDANDO = auto() # Ainda não ingressou ou espera o próximo período
    PRONTA = auto()     # Na fila de prontos aguardando CPU
    EXECUTANDO = auto() # Alocada em um núcleo
    SUSPENSA = auto()   # Bloqueada (necessária para Gantt / Requisito 2.1)
    FINALIZADA = auto() # Já completou 10 instâncias

class Cpu:
    def __init__(self, id_cpu: int):
        self.id_cpu = id_cpu
        self.id_tarefa_alocada = None #recebe o id da tarefa alocada 
        self.tempo_desligada = 0
        self.id_requisicao_alocada: Requisicao | None = None

class EstadoSimulacao:
    def __init__(self, tick:int, tarefas:list, cpus: list, quantum: int):
        self.tick = tick
        self.tarefas = tarefas
        self.cpus = cpus
        self.quantum = quantum
        self.algoritmo = None  # preenchido por Simulacao; acompanha o histórico
        # Eventos do intervalo que produziu este estado; os anteriores ficam no histórico.
        self.eventos = []
        self.fila_requisicoes: list[Requisicao] = []
        self.tick_ultimas_chegadas_b: int | None = None
        self.atendimentos_b: dict[Requisicao, Atendimento] = {}
        self.prazos_perdidos_b: set[Requisicao] = set()
        self.conclusoes_b: dict[int | str, int] = {}
        self.orcamentos_b: dict[int | str, OrcamentoServidor] = {}

        


        
