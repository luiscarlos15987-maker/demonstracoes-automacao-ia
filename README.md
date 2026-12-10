# Demonstrações de automação e IA

Quatro projetos de portfólio que podem ser testados localmente com dados fictícios. Nenhuma demonstração exige chave de API, conta conectada ou assinatura.

| Projeto | O que demonstra | Como começar |
|---|---|---|
| [Central de Propostas](central-propostas-demo/README.md) | Orçamento, recusa, revisão e aprovação humana com SQLite. Nenhuma proposta real é enviada. | Abra o README e execute a demonstração com três pedidos fictícios. |
| [Suporte Técnico](ai-tech-support-demo/README.md) | Triagem técnica e relatório HTML/JSON. | Use o modo `--simular --avancado`, sem coletar dados do computador. |
| [Análise de Vídeo Local](analise-video-local/README.md) | Marcações de tempo e sugestões revisáveis a partir de legendas fornecidas. | Rode `py -3 analise.py --exemplo` na pasta do projeto. |
| [Escritório IA](escritorio-ia-local/README.md) | Painel com oito mesas, estados e importação de retrato em JSON. Não é execução ao vivo. | Baixe [Escritorio-IA.html](escritorio-ia-local/Escritorio-IA.html) e abra no navegador. |

## Verificação

A Central passou por 9 testes, o Suporte por 48 e a Análise de Vídeo por 13. A interface do Escritório passou por testes de interação em DOM simulado. Os comandos estão nos READMEs de cada pasta. As demonstrações não foram implantadas como serviços de produção.

Somente código, documentação e exemplos de demonstração são versionados aqui. Não publique chaves, dados pessoais, banco de dados, relatórios reais nem materiais de clientes.
