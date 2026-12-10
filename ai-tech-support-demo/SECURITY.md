# Segurança e privacidade

- Modo padrão: consultas somente leitura; nenhum envio externo. A consulta do n8n se limita a loopback, sem proxy e sem redirecionamentos. Docker usa o named pipe local explícito. Não há reparos automáticos.
- A coleta real pode revelar modelo de hardware, versão do sistema, capacidades e estados de serviços nos relatórios locais. Guarde-os fora do Git, em pasta privada não sincronizada; não publique capturas indiscriminadamente.
- O módulo de IA requer escolha explícita e confirmação; transmite apenas classificações fixas, usa HTTPS, `store: false` e não executa comandos. A chave não é gravada pelo programa; não coloque em arquivos, commits ou prints. Consulte a política do provedor para retenção e custos.
- Estados desconhecidos e permissões insuficientes são inconclusivos. Não desative segurança nem eleve privilégios para obter um resultado verde.
- Os relatórios escapam HTML; não carregam scripts ou recursos remotos. Não há servidor web.
- Não é uma auditoria integral. Antes de atender clientes: autorização e minimização, segregação de dados, política LGPD, testes de Windows em diferentes configurações e revisão humana das recomendações.

- O plano de atendimento local contém recomendações fixas e não é um executor. A confirmação de encerramento é responsabilidade humana. A IA remota continua opcional; o plano não é transmitido.

- A v0.3.1 exibe prévia minimizada antes da confirmação, não registra chaves ou corpos de erros HTTP, não repete automaticamente a chamada e registra apenas contagens de tokens quando retornadas. O texto gerado é não confiável e nunca executado. A chave deve permanecer local.
