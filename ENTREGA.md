# Entrega do Projeto B

A pasta atual para seleção no Moodle é `entrega/Moodle_Projeto_B/`, relativa à raiz do projeto. Selecione os 20 arquivos do pacote. O .gitignore e os SVGs gerados ficam fora do envio. Para abrir a demonstração, entre nessa pasta e execute:

```powershell
.\SimuladorSO.exe misto-b.txt
```

O pacote inclui o executável Windows x64, 14 módulos Python, o recurso `ociosa.xbm`, o README, as decisões e as entradas `misto-b.txt` e `exemplo_edf.txt`. As cópias foram comparadas byte a byte com os fontes da revisão e com o binário gerado.

O executável desta revisão foi gerado com Python 3.14.7 e PyInstaller 6.22.3. SHA-256: `50e9b4c6eab52cf5bbc64fcd95b9f9582342a9821579b64311b3c506824bcfe9`.

A suíte passou nos 73 testes. A Figura 2.17 verifica as reposições de C e D e o caso multicore verifica a reposição conjunta. No executável, uma entrada em que o SS consome uma unidade no primeiro tick e duas no seguinte confirma que duas CPUs retomam o serviço juntas na reposição. O arquivo do professor exportou o Gantt até o tick 136. A janela mantém os rótulos das CPUs na coluna fixa durante a rolagem.

As verificações foram feitas no Windows local. Neste ambiente o CustomTkinter usou o desenho alternativo dos controles e emitiu um aviso sobre a fonte de formas. As interpretações para multicore e as limitações das intervenções nas tarefas estão em `DECISOES.md`.

O Git acompanha os fontes e o executável na raiz. Para recriar a pasta Moodle a partir de um clone, execute na raiz em PowerShell:

```powershell
$arquivos = "SimuladorSO.exe admissao.py chegadas.py engine.py exporter.py gantt.py gui.py linha_tempo.py models.py motor.py padroes.py parser.py scheduler.py servidores.py validacao.py ociosa.xbm README.md DECISOES.md misto-b.txt exemplo_edf.txt".Split(" ")
Copy-Item -LiteralPath $arquivos -Destination entrega/Moodle_Projeto_B
```

## Registro histórico da etapa 04, anterior à correção do SS

Executável Windows x64 (PE32+, PyInstaller onefile com console):

`C:/Users/pedro/AppData/Local/hermes/profiles/worker/cache/scratch/etapa04-b-final/SimuladorSO-B.exe`

SHA-256 verificado: `ccd4cfbc9c940eb40604a5e58c4212cbad6085593b033f31eecb03e4165aaf64`.
O `SimuladorSO.exe` histórico continua no clone e não foi alterado.

## Pasta pronta para selecionar no Moodle (20 arquivos; não enviada)

`C:/Users/pedro/AppData/Local/hermes/profiles/worker/cache/scratch/etapa04-b-final/Moodle_Projeto_B`

- 1 executável: `SimuladorSO-B.exe`, cópia binária do executável verificado.
- 14 fontes de execução: `admissao.py`, `chegadas_b.py`, `engine.py`, `exporter.py`, `gantt.py`, `gui.py`, `linha_tempo.py`, `models.py`, `motor_b.py`, `padroes.py`, `parser.py`, `scheduler.py`, `servidores.py`, `validacao.py`.
- 1 recurso de execução: `ociosa.xbm`.
- 2 documentos: `README.md`, `DECISOES_B.md`.
- 2 entradas: `misto-b.txt`, `exemplo_edf.txt`.

Ficaram fora: esta nota local, executável e PDF históricos do A, enunciado e capítulo, `gerar_executavel.py`, os seis módulos de testes, `configuracao.txt`, `edf-prazos.txt`, `rm-perda-prazo.txt`, `sobreposicao.txt`, caso externo do professor, SVGs, logs, probes, venv e cache. Nenhum desses itens foi excluído de sua origem. O pacote é plano e contém somente os 20 arquivos enumerados; as cópias foram comparadas com as origens.

## Verificação local executada

- Build isolado em scratch com o venv já disponível em `etapa04-b/venv`: Python 3.11.9, PyInstaller 6.22.3 e as versões fixadas em `gerar_executavel.py`. Não foram feitas instalações. O build emitiu um aviso sobre `AppKit` na ramificação macOS de `darkdetect`; o alvo Windows terminou e passou nas verificações abaixo.
- Suíte no clone: `PYTHONUTF8=1 python3 -B -m unittest discover -v`, com o interpretador do venv: 71 testes passaram, sem skips. Os testes usaram Tk/Canvas reais e interceptaram a caixa modal nas rejeições. O cenário de duas conclusões no tick 5 confirmou um triângulo em cada sublinha; a inclusão com U+000B preservou o texto no formulário e os snapshots após retrocesso. As regressões do A passaram.
- CLI da cópia no pacote: diretório de execução fora do clone e `PATH=C:\WINDOWS\System32;C:\WINDOWS`, sem variáveis Python/venv/Tcl/Tk. Seis exportações retornaram 0 e foram lidas como XML: misto (RM, 73 ticks, faixas de SS1 nas CPUs 0 e 1), caso misto do professor (136 ticks; SS1 e PS02), EDF no A e no B (94 ticks; aperiódica 5 só no B), acentos e símbolos no nome e no ID, e duas conclusões no tick 5 (pontas em `(300, 164)` e `(300, 194)`).
- Quatro recusas retornaram 1 com linha, motivo e sugestão em UTF-8: `sobreposicao.txt` e `##123456` na linha 2; U+000B no meio do ID ou como campo inteiro na linha 3. Todas preservaram os bytes do SVG sentinela, sem mensagem de sucesso.
- Lançamento da mesma cópia com `misto B.txt`, nas mesmas condições: o Windows expôs a janela `Simulador de escalonamento · Projeto B` da instância recém-lançada. `WM_CLOSE` encerrou o processo com saída 0, sem stdout ou stderr.
- Logs em `etapa04-b-final` (`build.log`, `testes.log`, `verificacao.log`, `tdd-red.log`, `tdd-gantt.log`), fora da pasta Moodle. `git diff --check` passou; `SimuladorSO.exe` e `exemplo_edf.txt` continuam idênticos aos de `origin/projB`.
- Isto não é teste em máquina limpa. A CLI, o lançamento e o fechamento foram verificados na máquina Windows local. Para reproduzir a CLI: `SimuladorSO-B.exe --exportar misto-b.txt resultado.svg`.
