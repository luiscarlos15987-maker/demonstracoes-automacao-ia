# Escritório IA | Oficina do Luis

No Windows, baixe os arquivos e dê dois cliques em **Escritorio-IA.html**. Abra no Chrome ou Edge. Não precisa de servidor, Docker, conta, biblioteca, pacote, chave ou acesso à internet. O HTML funciona sozinho; o arquivo exemplo.json é opcional.

1. Use **Tab** para navegar e **Enter** ou **Espaço** para abrir uma mesa. A mesa mostra função, estado e fila. Um filtro ajuda a encontrar os itens em revisão ou bloqueados.
2. Para anotar um estado, escolha um valor e clique em **Anotar**. O rótulo muda para **Anotação manual**. A mudança fica apenas nessa aba; fechar ou recarregar restaura os exemplos.
3. Para testar a leitura de um retrato, clique **Importar JSON local** e selecione **exemplo.json**. É um exemplo fictício, não é uma consulta ao n8n. Use **Voltar à amostra** para desfazer uma importação na sessão.

## Formato de retrato (v1)

O arquivo contém versao igual a 1, data no formato AAAA-MM-DD e 1 a 24 agentes. Cada agente usa id único de até 25 caracteres (letras minúsculas ASCII, números e hífen), nome, funcao, sala, status e fila (0 a 8 textos). Salas: automacao, estudio, pesquisa, qualidade. Estados: fila, em_andamento, aguarda_aprovacao, concluido, bloqueado, inativo. Limite local: 64 KB. Um arquivo incompatível não substitui o painel atual.

Uma integração futura poderia exportar esse mesmo formato de um sistema autorizado e salvar um retrato no disco. Essa integração não existe aqui. O painel não executa, desperta, mede, comanda ou monitora agentes, não exibe telemetria em tempo real, não guarda alterações e não consome tokens. Inclua somente dados fictícios ou resumos operacionais sem informações pessoais, credenciais ou dados de clientes.

## Testes de desenvolvimento

Com Node.js já instalado, rode `node testar.cjs`. Ele executa o JavaScript que será entregue e usa um DOM simulado para conferir seleção e foco, filtros, anotação, importação válida e inválida, limites, texto literal, restauração e importação cancelada pela restauração. Há também uma verificação estática de ausência de referências de rede. Isso não substitui uma verificação visual em navegador nem em Windows.
