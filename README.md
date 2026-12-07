# Simulador de escalonamento — Projeto B (UTFPR)

Simula tarefas de tempo real com RM ou EDF em uma ou mais CPUs e exporta o diagrama de Gantt em SVG.

Autores: Pedro Eugenio Marin do Nascimento e Henrique Francisco Knapp.

## Executar

No Windows, abra `SimuladorSO.exe` e selecione um arquivo de entrada, como `misto-b.txt`.

## Gerar o executável

Com Python 3.11 ou superior com Tkinter no Windows x64, execute no PowerShell, na raiz do repositório:

```powershell
python gerar_executavel.py --saida ..\build-simulador
```

O script cria um ambiente virtual, instala as dependências e gera `..\build-simulador\SimuladorSO.exe`. A pasta de saída deve ficar fora do repositório.
