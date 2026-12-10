# Central de Propostas com Aprovação

Piloto local de portfólio para montar e revisar orçamentos de instalação de prateleiras e suportes. Três pedidos fictícios, valores reproduzíveis e nada enviado a ninguém. Roda sem internet, conta, instalação de dependências ou chave de API.

## Demonstração em 60 segundos (Windows PowerShell)

Abra esta pasta no VS Code e rode no terminal. Precisa de Python 3.9+; em Windows, substitua `py -3` por `python` se o lançador não estiver disponível. Em Linux/macOS use `python3`.

```powershell
$db = Join-Path $PWD ("demo-" + [guid]::NewGuid() + ".sqlite3")
py -3 central.py --db "$db" demo
$r = py -3 central.py --db "$db" show instalacao-01 | ConvertFrom-Json
$r | Format-List
```

Confira a revisão 1, o destinatário fictício, o texto e os **22.000 centavos** da proposta. Aí, se quiser aprovar e simular:

```powershell
py -3 central.py --db "$db" aprovar instalacao-01 $r.hash_revisao
py -3 central.py --db "$db" simular instalacao-01 $r.hash_revisao
py -3 central.py --db "$db" simular instalacao-01 $r.hash_revisao
py -3 central.py --db "$db" concluir instalacao-01 $r.hash_revisao
py -3 central.py --db "$db" history instalacao-01
py -3 central.py --db "$db" board
```

O segundo `simular` responde `repetido: true` e não registra outro envio. `concluir` encerra a demonstração, não a prestação real do serviço. `demo` não reinicia pedidos já presentes no mesmo banco; use uma nova cópia local do banco para repetir do zero.

## Revisão e valores

- `receive ARQUIVO.json` recebe um único pedido no formato de um item de `examples/pedidos.json`. Use apenas dados inventados. O destinatário passa pelo formato `cliente-demo-…`. Não cole contatos, informações privadas nem chaves em nenhum campo, inclusive texto livre.
- `draft PEDIDO` cria uma nova revisão. Use `--texto "…"`, `--destinatario cliente-demo-…` ou `--precos-json precos.json` para editar. O JSON de preços usa os campos do objeto `precos` nos exemplos. Revisões anteriores ficam no histórico, mas não servem para autorizar a nova.
- `submit PEDIDO --ttl 900` faz uma única revisão simulada e abre a aprovação. O padrão são 900 segundos, contados do pedido de aprovação, inclusive depois de aprovar até simular. `show` e `board` refletem expiração; o envio simulado confere a validade novamente.
- `rejeitar PEDIDO HASH` recusa uma proposta pendente. `draft PEDIDO --mock 429` ou `--mock malformado` simula falha; não repete chamada, não cria versão e não aprova. Recupere com `draft PEDIDO --texto "Ajuste manual fictício"`.
- Preço = mão de obra + materiais + despesas + reserva. Valores monetários são inteiros em centavos; 250 centésimos de hora = 2,5 h; 1.000 pontos-base = 10%. Mão de obra e reserva são arredondadas ao centavo mais próximo, com meio centavo arredondado para cima.
- Aprovação manual referencia o hash SHA-256 do conteúdo, destinatário, total, dados do orçamento, pedido e versão. A simulação confere o registro exato de aprovação e grava no máximo um evento por versão. As tabelas de revisões, auditoria e simulações rejeitam edição e exclusão pela operação normal do aplicativo.

## Validação

```powershell
py -3 -m unittest discover -s tests -v
```

Os testes exibem tempos dos três cenários (desde a leitura de cada proposta já preparada, passando pelos comandos indicados, até confirmar o estado final). Em uma execução de referência no Linux: pedido 1, aprovado/simulado/concluído, **0,115 s**, sem correção; pedido 2, rejeitado, **0,069 s**, sem correção; pedido 3, aprovado só depois de uma revisão manual, **0,184 s**, uma correção. São tempos de execução automatizada, não incluem o tempo humano nem demonstram redução de custos. A suíte também cobre prazo vencido, tentativas sem aprovação, preço/unidades, mock 429/dado malformado e histórico.

`examples/contrato-n8n.json` é um **contrato JSON de exemplo**, não um workflow importável. Seu exemplo foi comparado com a resposta do Python nos testes. Nada foi importado, ativado ou validado no n8n, no Windows, em APIs ou em serviço externo.

## Limites e reversão

Sem autenticação multiusuário, mensageria, envio, webhook, LLM, agenda em segundo plano ou integração externa. O processo local confia no operador e no relógio do sistema; alguém com acesso para substituir o banco ou editar o código pode modificar o histórico. Não use para clientes reais, impostos ou emissão fiscal. Mantenha o arquivo SQLite fora do Git; ele não faz parte da entrega. Para desfazer mudanças da demonstração sem perder histórico, feche a ferramenta e guarde o banco de teste em outra pasta. Para recomeçar, crie um banco novo. Uma cópia de segurança só deve ser feita depois de fechar as conexões ao banco.
