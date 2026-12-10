# Análise de vídeo local

Um protótipo de preparação editorial: a partir de uma legenda que você já possui, ele sugere trechos de 12 a 35 segundos para você revisar e eventualmente cortar no seu editor. Usa regras locais, não inteligência generativa. Não transcreve, não lê redes, não corta o vídeo, não publica e não prevê alcance. Funciona sem chave, API, assinatura, Docker ou pacotes Python adicionais.

## Windows (PowerShell)

Abra esta pasta e rode com Python 3.9 ou mais recente:

~~~powershell
py -3 .\analise.py --exemplo
py -3 -m unittest discover -s tests -v
~~~

O exemplo usa quatro falas fictícias, imprime JSON e sugere o trecho de 00:00:01.000 a 00:00:17.000. Nenhum vídeo é necessário. Se o seu Python não tiver o lançador py, substitua py -3 por python.

Com o seu próprio arquivo UTF-8:

~~~powershell
py -3 .\analise.py --legenda ".\minha-legenda.srt" --limite 3
py -3 .\analise.py --legenda ".\minha-legenda.vtt" --video ".\meu-video.mp4"
~~~

O segundo comando é **opcional**: apenas se o FFprobe local (parte do FFmpeg) já estiver disponível no PATH. O programa confirma dimensões e duração para detectar legendas que passam do fim, sem extrair clipes ou áudio. Você também pode testar com um arquivo de legenda no Linux usando python3 em vez de py -3.

## O que você recebe

JSON na saída padrão, com início e fim, duração, texto de apoio limitado a 500 caracteres e indicação de revisão. Os candidatos são ordenados por quantidade de palavras e desempate por início. A regra agrupa falas que têm até 1,5 segundo de separação e não corta no meio de uma legenda. Pode não haver candidato; o método não reconhece piadas, sentido da história ou qualidade visual. Confira a edição, as permissões e o contexto da fala antes de compartilhar.

## Privacidade e limites

- Use apenas arquivos locais confiáveis. A ferramenta rejeita URLs e caminhos de rede no formato UNC. Por segurança, não aponte caminhos para unidades de rede mapeadas ou pastas remotas sincronizadas. Não abre links simbólicos no caminho final.
- Legendas SRT e WebVTT simples em UTF-8: até 512 KiB e 3.000 blocos, em ordem de início. O nível de suporte é limitado: formatação WebVTT não vira imagem; não preserva região/estilo; arquivos com blocos inválidos são recusados.
- A opção de vídeo aceita MP4, MOV, MKV e WebM, até 256 MiB. Chama o FFprobe local sem shell, com protocolo somente de arquivo e formatos específicos. Não é sandbox de arquivos de mídia: use um FFprobe confiável e atualizado e só processe mídia de origem conhecida. O tamanho exibido é o do primeiro fluxo de vídeo, não a orientação de exibição calculada da rotação.
- O programa não grava nem envia arquivos. A saída pode conter partes da legenda; mantenha local e não faça commit de saídas reais, mídias, dados de clientes ou credenciais.
- O MVP não se integra a ChatGPT/Gemini, redes sociais ou n8n. Uma futura etapa poderia aceitar uma transcrição local fornecida por você e colocar as opções em uma fila de revisão, sem publicação automática.
