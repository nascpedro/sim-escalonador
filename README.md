# Simulador de escalonamento — Projeto B (UTFPR)
#### Autores:
Pedro Eugenio Marin do Nascimento e Henrique Francisco Knapp

## Executar no Windows x64

Abra **SimuladorSO.exe** (ver `ENTREGA.md` no clone/local). Escolha **Abrir
arquivo** ou **Nova simulação**. O executável inclui Python, Tcl/Tk,
CustomTkinter e drawsvg. Na inicialização, o PyInstaller extrai os recursos
para uma pasta temporária; o console fica disponível para saída da CLI.

```powershell
.\SimuladorSO.exe misto-b.txt
.\SimuladorSO.exe --exportar misto-b.txt resultado.svg
.\SimuladorSO.exe --exportar --projeto-a exemplo_edf.txt resultado-a.svg
```

GUI e CLI usam B por padrão. Para abrir a GUI com regras do A, use
`SimuladorSO.exe --projeto-a [arquivo]`. Ao terminar pela GUI, o simulador
salva um SVG ao lado da entrada sem sobrescrever; em simulação nova, pede destino.
A CLI retorna 1 se recusar a entrada e não toca no SVG nesse caso.

## Rodar os fontes, testar e reconstruir

Use Python 3.11+ com Tk. No PowerShell, dentro dos fontes, crie um ambiente
fora do repositório e instale nele as duas dependências:

```powershell
$env:PYTHONUTF8 = '1'
$scratch = 'C:/Users/pedro/AppData/Local/hermes/profiles/worker/cache/scratch'
$env:SIMULADOR_TEST_TMP = $scratch
$env:TMP = $scratch
$env:TEMP = $scratch
python3 -B -m venv "$scratch/simulador-b-fontes"
$py = "$scratch/simulador-b-fontes/Scripts/python.exe"
& $py -B -m pip install --no-cache-dir customtkinter==6.0.0 drawsvg==2.4.2
& $py -B gui.py misto-b.txt
& $py -B exporter.py misto-b.txt "$scratch/resultado.svg"
& $py -B -m unittest discover -v
```

Troque `$scratch` por um diretório externo gravável já existente. Para
executar até o fim pela GUI sem criar SVG no clone, abra uma cópia do cenário
feita no scratch. Os testes e `gerar_executavel.py` estão no clone completo.
Para reconstruir o binário no Windows x64 no clone, com acesso à instalação
das dependências, use:

```powershell
python3 -B gerar_executavel.py --saida "$scratch/simulador-b-build"
```

O script usa um venv na pasta `--saida`; o clone e o executável A não são destinos.

## Entrada e controles

| Arquivo do clone | Demonstração |
|---|---|
| `misto-b.txt` | RM, duas CPUs: periódica, SS, aperiódica sem prazo e esporádica com duas ativações. |
| `exemplo_edf.txt` | EDF, duas CPUs: aperiódica 5 executa diretamente no B; no A é ignorada. Ambos terminam no tick 94. |
| `configuracao.txt` | RM, duas CPUs, três periódicas; termina no tick 185. |
| `edf-prazos.txt` | Conjunto da figura 2.6 com EDF. |
| `rm-perda-prazo.txt` | Figura 2.6 em RM; use `--projeto-a` para a escala histórica com atraso. No B, excede o teto. |
| `sobreposicao.txt` | Duração 5 e período 3; use `--projeto-a` para sobreposição e término no tick 50. No B, a admissão recusa `C > P`. |

UTF-8: `algoritmo;quantum;quantidade_cpus`, seguido de uma tarefa por linha:
`id;cor;ingresso;duracao;periodo;prazo;lista_eventos`. Linhas vazias são ignoradas;
campos obrigatórios vazios recebem padrões com aviso, nunca em substituição a
um valor inválido explícito. Periódica: período positivo. Aperiódica: período
zero; só nela prazo zero significa sem deadline. Esporádica: período negativo,
prazo positivo e 1 a 100 offsets inteiros crescentes separados por vírgula, a
partir do ingresso, separados por pelo menos `abs(periodo)`. Os demais tipos
deixam a lista vazia. Servidor: prefixo `BS`, `PS`, `DS` ou `SS` seguido de
dígitos ASCII, com período, duração/capacidade e prazo positivos.

Em **Adicionar**, escolha o tipo e clique **Sugerir padrões** para preencher
os campos ou preencha-os manualmente. O programa não corrige registros
recusados. A cor aceita seis dígitos hexadecimais, com `#` opcional; `##123456`
gera aviso e permanece no campo para correção manual. IDs com caracteres
inválidos em XML, como U+000B, são recusados no arquivo e no formulário, mesmo
nas bordas do campo, sem remover o caractere. A caixa de abertura indica
linha física, motivo e sugestão; falha global de utilização aponta para o
cabeçalho. Intervenções citam a tarefa ou o
campo quando aplicável, sem inventar linha de arquivo. O passado só é lido;
uma intervenção aceita troca o snapshot atual e invalida o futuro. Edição e
remoção só estão disponíveis para periódicas; o painel explica a restrição ao
selecionar servidor ou tarefa não periódica.

Na faixa de CPU do Gantt, o bloco mostra o pedido e a faixa superior mostra o
servidor quando houver. A linha do servidor mostra seu serviço por CPU, com a
faixa do pedido embaixo. As linhas dos pedidos identificam as CPUs usadas.
Conclusões no mesmo tick aparecem na sublinha da CPU de cada pedido.
Pedidos diretos não têm faixa de servidor. A legenda vale para Canvas e SVG;
use zoom para ler texto nos blocos curtos.

O relógio usa ticks inteiros e cada servidor tem capacidade global. O SS repõe
o consumo do intervalo ativo em `início do intervalo + período`.
Sem servidor, aperiódicas concorrem diretamente e esporádicas
são recusadas. A admissão por utilização não é prova de cumprimento de prazos;
prazos perdidos são registrados, sem descartar o trabalho. Só periódicas têm
limite de dez conclusões. Veja a fundamentação em `DECISOES.md`.

## Organização do código

| Arquivo | Responsabilidade |
|---|---|
| models.py | TCB, ocorrência, CPU e snapshot. |
| scheduler.py | Prioridades RM/EDF, desempates e sorteios. |
| engine.py | Histórico, intervenções e ciclo do tick. |
| admissao.py | Validação da configuração e teto de utilização. |
| chegadas.py, motor.py, servidores.py | Ativações, fila/vínculos, despacho e orçamentos do B. |
| parser.py | Leitura e validação da configuração. |
| padroes.py | Valores sugeridos de configuração e tarefa. |
| validacao.py | Regras básicas de inteiros, cores e algoritmo. |
| linha_tempo.py | Intervalos de execução, prontas, suspensão e ociosidade. |
| gantt.py | Desenho compartilhado entre Canvas e SVG. |
| exporter.py | Exportação por linha de comando. |
| gui.py | Interface CustomTkinter e formulários. |

O ciclo do motor é copiar → ativar → despachar → executar → verificar prazos.

O estado no tick t mostra o estado após os intervalos anteriores. O próximo avanço processa o intervalo de t até t+1.

Ocorrências sobrepostas aguardam em FIFO.

O escalonador é global e preemptivo.

O Gantt mostra CPUs no topo e tarefas abaixo, legendas para os símbolos podem ser encontradas logo abaixo do diagrama após a plotagem.

O PDF apresenta as telas, a função dos controles e a origem dos dados.

## Roteiro de defesa

1. Abra uma cópia de `misto-b.txt`. Avance um tick: SS1 usa as duas CPUs para
   pedidos distintos; procure as faixas no Gantt e o saldo do SS. Avance,
   volte e confirme que o histórico reproduz as mesmas alocações.
2. Depois de retroceder, tente abrir `sobreposicao.txt` no B. Mostre a recusa
   na linha 2, preserve a janela anterior e retome sem perder o futuro.
   Em **Adicionar**, escolha aperiódica, sugira padrões e digite `##123456` na
   cor. Mostre o aviso, o texto intacto e o avanço reaproveitando o futuro.
   Selecione `ss1` para ver por que não pode editar ou remover o servidor.
   Para incluir uma esporádica, use período `-10` e offsets `0,10` com servidor
   configurado; `0,9` deve ser recusado.
3. Execute o misto até o fim, abra o SVG e localize as duas CPUs, o SS, os
   pedidos e a legenda. Compare com `exemplo_edf.txt`: a aperiódica 5 executa
   diretamente no B, sem reserva e sem faixa de servidor.
   Para demonstrar conclusões simultâneas, salve a entrada abaixo no scratch:
   as duas ativações de `E` terminam no tick 5, com um triângulo por CPU.

   ```text
   EDF;0;2
   BS1;112233;2;1;6;6
   E;ABCDEF;0;3;-1;5;0,1
   ```

4. Explique a diferença entre PS (perde a sobra) e DS (conserva a sobra), a
   reposição por intervalo ativo do SS e o limite do teste por utilização. A tabela de
   rastreabilidade em `DECISOES.md` liga cada demonstração ao código e ao teste.

## Bibliotecas

CustomTkinter: https://github.com/TomSchimansky/CustomTkinter

drawsvg: https://github.com/cduck/drawsvg

PyInstaller: https://github.com/pyinstaller/pyinstaller — utilizado para empacotar o simulador e suas dependências em um executável.

A interface usa também Tkinter/Tcl/Tk, fornecidos com o Python.
