# AI Tech Support • demonstração revisada

Protótipo de triagem técnica para Windows. Resume diagnósticos e sugere verificações manuais. Não executa reparos nem altera firewall, drivers, serviços, registro ou fluxos do n8n.

## Comece pela simulação

Pré-requisito: Python 3.11+; nenhuma biblioteca externa. No PowerShell, com esta pasta aberta:

```powershell
py -3 -m unittest discover -s tests -v
py -3 main.py --simular --avancado --saida demo-relatorios
```

A simulação usa dados fictícios e produz arquivos HTML/JSON em uma subpasta nova. Não usa internet, chaves, tokens, Docker nem o coletor Windows. Abra o HTML indicado no terminal para ver os achados e o plano de atendimento. A suíte tem 48 testes offline.

## Limites

A execução sem `--simular` é uma coleta local real, diferente desta demonstração. Use apenas em um computador próprio e autorizado, sem elevar privilégios ou desativar proteções. **Mantenha os relatórios reais privados:** podem conter detalhes da máquina. Cobertura `ok` diz que a coleta terminou e não é garantia de saúde. Um estado inconclusivo não vale como falha confirmada.

Há uma opção de IA remota separada, que exige aceite explícito e pode gerar custos; ela não é necessária para a demonstração ou para os testes. Não use `--ia` se o objetivo é custo zero. Leia [Segurança](SECURITY.md) antes de considerar qualquer integração.

Esta versão é uma demonstração de portfólio. Nenhum dado real, chave, arquivo de relatório ou histórico privado faz parte da entrega.
