# Projeto B — decisões da etapa 02a

## Fontes e escopo

O enunciado (pp. 5–6 e 9–10) define prazo relativo à ativação, a continuação do trabalho após atraso, os períodos/offsets não periódicos e a fila compartilhada pelos servidores configurados. O capítulo 2 (§2.8.1, figura 2.14) descreve o BS como uso de folgas, sem reservar capacidade periódica; o §2.8.2 distingue FIFO sem prazo de políticas que consideram restrições temporais. Os esclarecimentos do professor confirmam a concorrência direta das aperiódicas sem servidor, `prazo = 0` para aperiódica sem deadline, até 100 ativações esporádicas informadas e a possibilidade de um servidor atender pedidos distintos em CPUs diferentes.

No EDF direto, a disputa pela CPU entre uma periódica e a cabeça da fila segue o item 4.3: após o deadline absoluto, considera quem já executava, o prazo relativo, o ingresso da tarefa e a duração. Se o empate persistir, há sorteio. A ordem das periódicas empatadas já vem sorteada do escalonador do A; a cabeça da fila recebe uma posição uniforme nesse grupo. O sorteio não reordena a fila de requisições.

A entrada B é `carregar_configuracao_b(caminho)` seguida de `Simulacao(estado, algoritmo, projeto_b=True)`. O parser não muda o modo do motor. GUI e exportador seguem no A. No B, um ID `BS`, `PS`, `DS` ou `SS` seguido somente de dígitos ASCII (um ou mais, sem distinção de caixa) identifica um servidor. O motor recusa PS/DS/SS e BS de período não positivo. Não há teste de admissão, simulação de PS/DS/SS ou alteração do Gantt nesta etapa.

## Regras adotadas onde as fontes não fecham a política

- Sem servidor configurado, apenas aperiódicas concorrem diretamente. Esporádicas sem servidor são recusadas na inicialização com o ID e o motivo; não se presume que o esclarecimento sobre aperiódicas se estenda a elas. Não há BS implícito. Se houver BS configurado mas ainda não tiver ingressado, os pedidos esperam em vez de usar o caminho direto.
- No EDF direto, entre pedidos usa-se menor deadline finito primeiro, sem prazo ao fim e FIFO nos empates. No RM direto, aperiódicas não têm período comparável: periódicas vêm primeiro e as aperiódicas usam FIFO, mesmo quando há prazo. FIFO usa ativação e depois a ordem de configuração para chegadas simultâneas. A ordem e os desempates entre periódicas continuam os do A.
- BS usa as CPUs que sobram depois de despachar as periódicas no RM ou no EDF. Fica disponível a partir do ingresso; duração, período e prazo do registro não criam orçamento, liberações periódicas nem deadline próprio. Nas folgas, o BS escolhe menor deadline absoluto, sem prazo depois e FIFO nos empates; isso se aplica também a pedidos retomáveis. Um pedido retirado da fila mantém o vínculo ao mesmo BS, mesmo interrompido. Para pedido novo, escolhe-se o BS ativo com menos CPUs já atribuídas durante a seleção do tick, com empate pela ordem de configuração. Um BS pode usar mais de uma CPU para pedidos distintos, mas cada par (ID da tarefa, ativação) executa em no máximo uma CPU por tick.
- A prioridade é reavaliada a cada tick; o quantum do A permanece para as periódicas e não cria rodízio nem orçamento para requisições B. Alterações de sistema e das periódicas continuam disponíveis. Inclusão manual de servidores ou não periódicas, e edição/remoção desses registros, ficam fora da etapa. Assim não há remoção dinâmica de servidor com pedidos vinculados.

## Histórico e término

`fila_requisicoes` contém pedidos ainda não despachados; `atendimentos_b` contém os retirados e ainda incompletos, inclusive preemptados. O atendimento guarda progresso, servidor (ou `None` no caminho direto) e CPU quando alocado. `conclusoes_b` conta conclusões reais por ID; os eventos identificam cada conclusão pelo par (ID, ativação). Os TCBs não periódicos são agendas, não uma segunda fonte de estado do pedido. Cada tick copia o snapshot e registra chegadas uma vez; retroceder e avançar reutiliza o futuro, e intervenção aceita invalida só o futuro.

O evento `chegada` tem `tick` e `id_tarefa`, como no A, e marca também o ingresso de uma não periódica ou de um BS. Ele não libera pedidos: uma aperiódica tem `chegada` e `ativacao` no mesmo tick; uma esporádica tem uma `chegada` e uma `ativacao` por offset. O BS tem chegada, mas não tem ativações próprias. Eventos de requisição: `ativacao`, `execucao`, `preempcao`, `conclusao`, `perda_prazo`, com `id_tarefa`, `ativacao`, `prazo_absoluto` e `id_servidor` (`None` se não houver vínculo). Execução, preempção e conclusão incluem `id_cpu`. O evento de execução aponta para o início do intervalo; conclusão e perda de prazo são registradas na fronteira final. Concluir exatamente no prazo é válido; perder prazo é sinalizado uma vez e não descarta o pedido. Sem deadline não é atraso.

O sorteio misto usa o formato do A: `sorteio` com `tick`, `ordem` das candidatas empatadas após o sorteio e `selecionadas` que receberam CPU no tick. O replay reutiliza o evento e a alocação, sem consumir novamente o gerador aleatório.

A execução completa espera liberações futuras e trabalho pendente; BS sozinho não conta como trabalho nem prolonga a simulação só para registrar seu ingresso. A falta de CPU ou uma periódica suspensa geram diagnóstico no modo de execução completa. Mantém-se o limite de 10 conclusões por periódica, não por BS ou esporádica.

## Verificação executada

- `PYTHONUTF8=1 python3 -B -m unittest discover -v`: 30 testes passaram. Os dois testes novos do sorteio misto primeiro falharam pela ausência do evento. Após a correção, verificaram as duas vencedoras possíveis no cenário `p`/`q`, a correspondência com a execução, o replay sem novo sorteio e a disputa multicore com duas periódicas empatadas sem reordenar a fila.
- `configuracao.txt` terminou no tick 185 no A e no B. Os quatro arquivos só com periódicas tiveram o mesmo histórico de eventos por tick nos dois modos com a mesma semente. `exemplo_edf.txt` terminou no tick 94 no B, com uma conclusão da aperiódica 5 sem perda de prazo.
- Os testes pelo motor cobrem FIFO em RM, recálculo após alteração de CPUs, vínculo ao BS, concorrência multicore sem duplicar requisições, 100 ativações esporádicas e recusas explícitas para PS, DS e SS. O teste da figura 2.14 verifica que as requisições que chegam em 5 e 12 usam apenas as folgas [16, 17) e [17, 18), após a carga periódica inicial.
