import argparse
import getpass
import json
from pathlib import Path
import urllib.request
import urllib.error
import os
import tempfile
from diagnostics import collect, simulated, report, render, ai_payload, opener


MODEL = 'gpt-4o-mini'
OUTPUT_LIMIT = 500


class AIError(ValueError):
    def __init__(self, reason, details=None):
        super().__init__(reason)
        self.details = details or {}


SAFE_ERROR_CODES = frozenset({
    'model_not_found','invalid_api_key','insufficient_quota','rate_limit_exceeded',
    'organization_usage_limit_exceeded','billing_hard_limit_reached','invalid_request_error',
    'unsupported_parameter','unsupported_value','missing_required_parameter',
    'invalid_type','invalid_value','context_length_exceeded','server_error',
    'invalid_json','invalid_parameter','model_not_supported','invalid_model',
    'permission_denied','moderation_blocked','slow_down'
})
SAFE_PARAMS = frozenset({'model','input','instructions','store','max_output_tokens','service_tier'})


def classify_http_error(exc):
    status = exc.code
    details = {'http_status':status} if type(status) is int and 100<=status<=599 else {}
    reason = {400:'bad_request',401:'authentication',402:'payment_required',
              403:'permission',404:'not_found',408:'request_timeout',
              409:'conflict',422:'unprocessable_request',429:'rate_or_quota'}.get(status,'http_error')
    if type(status) is int and 500<=status<=599:
        reason = 'server_error'
    try:
        raw = exc.read(65537)
        if len(raw)<=65536:
            body = json.loads(raw)
            err = body.get('error') if isinstance(body,dict) else None
            if isinstance(err,dict):
                code,param=err.get('code'),err.get('param')
                if isinstance(code,str) and code in SAFE_ERROR_CODES:
                    details['api_error_code']=code
                if isinstance(param,str) and param in SAFE_PARAMS:
                    details['api_error_param']=param
    except (OSError,ValueError,AttributeError,TypeError):
        pass
    finally:
        try:
            exc.close()
        except OSError:
            pass
    return AIError(reason,details)


def request_ai(rep, key):
    # Uma tentativa, sem ferramentas e sem enviar o plano ou inventário.
    payload={'model':MODEL,'store':False,'max_output_tokens':OUTPUT_LIMIT,
             'instructions':'Em português, explique os códigos técnicos e recomende apenas verificações manuais de baixo risco. Não gere scripts ou comandos, não recomende desativar segurança, não invente dados. Estados unknown são inconclusivos. Na cobertura, ok significa apenas coleta concluída, não saúde, segurança ou ausência de falhas. Não infira integridade nem ausência de problemas críticos a partir da cobertura. Não confirme reparos nem cobertura de segurança.',
             'input':json.dumps(ai_payload(rep),ensure_ascii=False)}
    req=urllib.request.Request('https://api.openai.com/v1/responses',data=json.dumps(payload).encode(),headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'},method='POST')
    try:
        with opener().open(req,timeout=30) as response:
            raw=response.read(1024*1024+1)
        if len(raw)>1024*1024:
            raise AIError('response_too_large')
        body=json.loads(raw)
    except urllib.error.HTTPError as exc:
        raise classify_http_error(exc) from None
    except (OSError,urllib.error.URLError):
        raise AIError('connection_error') from None
    except (UnicodeError,json.JSONDecodeError):
        raise AIError('invalid_response') from None
    if not isinstance(body,dict):
        raise AIError('invalid_response')
    if body.get('status')!='completed':
        raise AIError('response_not_completed')
    items=body.get('output')
    if not isinstance(items,list):
        raise AIError('invalid_response')
    texts=[]
    for item in items:
        if not isinstance(item,dict) or item.get('type')!='message':
            continue
        content=item.get('content')
        if not isinstance(content,list):
            continue
        for c in content:
            if isinstance(c,dict) and c.get('type')=='output_text' and isinstance(c.get('text'),str):
                texts.append(c['text'])
    result='\n'.join(texts).strip()
    if not result:
        raise AIError('no_text')
    usage=body.get('usage')
    if not isinstance(usage,dict):
        usage={}
    counts={k:usage[k] for k in ('input_tokens','output_tokens','total_tokens') if type(usage.get(k)) is int and usage[k]>=0}
    return {'text':result,'status':'ok','requested_model':MODEL,'usage':counts}


def run_optional_ai(rep, confirm=input, secret=getpass.getpass):
    print('Dados minimizados a enviar (não incluem a chave):')
    print(json.dumps(ai_payload(rep),ensure_ascii=False,indent=2))
    print('Uma solicitação, até 500 tokens de saída; pode gerar custos. store=false não garante retenção zero.')
    try:
        if confirm('Digite ENVIAR para continuar (maiúsculas ou minúsculas): ').strip().upper()!='ENVIAR':
            return {'status':'cancelled','text':'Envio cancelado; diagnóstico local preservado.'}
        key=(os.environ.get('OPENAI_API_KEY') or secret('Chave OpenAI (oculta): ')).strip()
        if not key:
            return {'status':'cancelled','text':'Chave não informada; nenhuma solicitação enviada.'}
        return request_ai(rep,key)
    except (EOFError,KeyboardInterrupt):
        return {'status':'unknown','text':'Consulta interrompida; confirme eventual consumo no painel da API.'}
    except AIError as exc:
        return {'status':'unknown','reason':str(exc),'error_details':exc.details,'text':'Consulta IA não concluída; diagnóstico local preservado.'}
    except (OSError,ValueError):
        return {'status':'unknown','reason':'local_error','text':'Consulta IA não concluída; diagnóstico local preservado.'}


def main():
    p=argparse.ArgumentParser(description='Diagnóstico somente leitura; grava somente novos relatórios locais.')
    p.add_argument('--simular',action='store_true')
    p.add_argument('--ia',action='store_true',help='Autoriza envio dos códigos de achados à OpenAI (pode gerar custos)')
    p.add_argument('--saida',type=Path,default=Path.home()/'ai-tech-support-relatorios')
    p.add_argument('--coletor-remotesigned',action='store_true',help='Autoriza RemoteSigned apenas no processo filho do coletor local')
    p.add_argument('--abrir',action='store_true',help='Abre o HTML recém-gerado no Windows')
    p.add_argument('--avancado',action='store_true',help='Inclui inventario RAM, discos, processos, eventos e virtualizacao')
    a=p.parse_args()
    if a.simular and a.ia: p.error('Simulação é offline; não combine com --ia.')
    rep=report(simulated(advanced=a.avancado) if a.simular else collect(remote_signed=a.coletor_remotesigned,advanced=a.avancado),'SIMULADO' if a.simular else 'LOCAL')
    if a.ia:
        rep['ai']=run_optional_ai(rep)
    root=a.saida.expanduser().resolve()
    root.mkdir(parents=True,exist_ok=True)
    dest=Path(tempfile.mkdtemp(prefix='diagnostico-',dir=root))
    (dest/'diagnostico.json').write_text(json.dumps(rep,indent=2,ensure_ascii=False),encoding='utf-8')
    (dest/'diagnostico.html').write_text(render(rep),encoding='utf-8')
    print('Relatórios locais:',dest)
    print('Achados:',len(rep['findings']),'(inclui verificações inconclusivas)')
    for module, entry in rep['sections'].items():
        print(module + ': ' + entry['status'] + (' (' + entry['reason'] + ')' if entry.get('reason') else ''))
    print('Plano local:', ', '.join(k+'='+str(v) for k,v in rep['service_plan']['summary'].items()))
    if a.ia:
        ai=rep['ai']
        print('IA:',ai['status'],ai.get('reason',''))
        if ai.get('error_details'):
            print('Detalhes técnicos da API:',json.dumps(ai['error_details']))
        print('Tokens reportados pela API:',json.dumps(ai.get('usage',{})))
    print('HTML:',dest/'diagnostico.html')
    print('Nenhuma configuração permanente do sistema alterada.')
    if a.abrir:
        if os.name == 'nt':
            try: os.startfile(str(dest/'diagnostico.html'))
            except OSError: print('Não foi possível abrir automaticamente. Use o caminho HTML acima.')
        else: print('Abertura automática disponível apenas no Windows.')

if __name__=='__main__': main()
