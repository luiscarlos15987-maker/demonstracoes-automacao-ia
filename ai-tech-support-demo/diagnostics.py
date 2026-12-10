"""Coletores locais, regras determinísticas e relatórios. Python 3.11+."""
import datetime as dt
import html
import json
import os
from pathlib import Path
import subprocess
import urllib.error
import urllib.request
from triage import build_plan
from advanced import ADVANCED_SECTIONS, sample_advanced, advanced_findings

ROOT = Path(__file__).resolve().parent
SECTIONS = ('hardware','windows','storage','network','services','defender','firewall','docker','n8n')


def section(data=None, status='ok'):
    return {'status': status, 'data': data}


def simulated(advanced=False):
    data = {'hardware': section({'cpu':['CPU fictícia'], 'logical_cores':8,'cpu_percent':24,'ram_total_gib':16,'ram_free_gib':2,'gpu':['GPU fictícia']}),
            'windows': section({'edition':'Windows fictício','version':'10.0','build':'00000','uptime_hours':8}),
            'storage':section({'volumes':[{'drive':'C:','size_gib':100,'free_gib':8,'free_percent':8}]}),
            'network':section({'ip_enabled_adapters':1}),
            'services':section({'WslService':'Running','vmcompute':'Running','com.docker.service':'Running'}),
            'defender':section({'antivirus':True,'realtime':True}),
            'firewall':section({'profiles':[{'name':'Public','enabled':'True'},{'name':'Private','enabled':'True'},{'name':'Domain','enabled':'True'}]}),
            'docker':section({'server_version':'0.0-demo'}), 'n8n':section({'health':200,'readiness':200})}


    if advanced:
        data.update(sample_advanced())
    return data


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def opener():
    # Ignora proxies configurados e nunca segue redirecionamentos.
    return urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())


def health(path):
    try:
        with opener().open('http://127.0.0.1:5678/' + path, timeout=3) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except (OSError, urllib.error.URLError):
        return None


def collect_windows(data, remote_signed=False, advanced=False):
    ps = Path(os.environ.get('SystemRoot',r'C:\Windows')) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
    script = ROOT/'collectors/windows.ps1'
    args = [str(ps),'-NoProfile','-NonInteractive']
    if remote_signed:
        args += ['-ExecutionPolicy','RemoteSigned']
    args += ['-File',str(script)]
    if advanced:
        args += ['-Advanced']
    sections = SECTIONS[:7] + (ADVANCED_SECTIONS if advanced else ())
    reason = None
    if not script.is_file():
        reason = 'collector_missing'
    else:
        try:
            r = subprocess.run(args, capture_output=True, timeout=120, check=True)
            obj = json.loads(r.stdout.decode('utf-8-sig'))
            if not isinstance(obj,dict):
                raise ValueError('invalid collector response')
            for k in sections:
                entry = obj.get(k)
                if isinstance(entry,dict) and entry.get('status')=='ok' and isinstance(entry.get('data'),dict):
                    data[k] = entry
                else:
                    data[k]['reason'] = 'query_unavailable'
        except subprocess.CalledProcessError:
            reason = 'powershell_exit_nonzero'
        except subprocess.TimeoutExpired:
            reason = 'powershell_timeout'
        except ValueError:
            reason = 'powershell_invalid_json'
        except OSError:
            reason = 'powershell_start_failed'
    if reason:
        for k in sections:
            data[k]['reason'] = reason


def collect(remote_signed=False, advanced=False):
    if os.name != 'nt':
        raise RuntimeError('Coleta real requer Windows. Use --simular em outros sistemas.')
    data = {k:section(status='unknown') for k in SECTIONS + (ADVANCED_SECTIONS if advanced else ())}
    collect_windows(data, remote_signed=remote_signed, advanced=advanced)
    # Nunca usa contexto Docker remoto, nem lê variáveis ou configuração dos contêineres.
    env = {k:v for k,v in os.environ.items() if not k.upper().startswith('DOCKER_')}
    try:
        r = subprocess.run(['docker','--host','npipe:////./pipe/docker_engine','version','--format','{{.Server.Version}}'],env=env,capture_output=True,timeout=8,check=True)
        version = r.stdout.decode('utf-8',errors='replace').strip()
        if version and len(version)<=80:
            data['docker'] = section({'server_version':version})
    except (OSError, subprocess.SubprocessError):
        pass
    codes = {'health':health('healthz'),'readiness':health('healthz/readiness')}
    data['n8n'] = section(codes, 'ok' if all(v==200 for v in codes.values()) else 'unknown')
    return data


def findings(data):
    result=[]
    def add(module, severity, code, message):
        result.append(dict(module=module,severity=severity,code=code,message=message))
    def get(k):
        x=data.get(k,{})
        if x.get('status')!='ok' or not isinstance(x.get('data'),dict):
            add(k,'unknown',k+'_unavailable','Não foi possível confirmar; verifique disponibilidade e permissões.')
            return {}
        return x['data']
    h=get('hardware')
    if h:
        total,free=h.get('ram_total_gib'),h.get('ram_free_gib')
        if isinstance(total,(int,float)) and total>0 and isinstance(free,(int,float)) and 0<=free<=total:
            if free/total<.15: add('hardware','warning','ram_low','RAM disponível abaixo de 15% nesta amostra.')
        else: add('hardware','unknown','ram_unknown','RAM não confirmada.')
        cpu=h.get('cpu_percent')
        if isinstance(cpu,(int,float)) and 0<=cpu<=100 and cpu>=90: add('hardware','warning','cpu_high','CPU acima de 90% nesta amostra; confirme carga sustentada.')
    w=get('windows')
    if w:
        edition=str(w.get('edition','')).lower()
        # Escopo propositalmente limitado ao Windows 10 Pro convencional.
        if edition.strip() in ('microsoft windows 10 pro','windows 10 pro'):
            add('windows','warning','windows10_pro_support_review','Windows 10 Pro: suporte regular terminou em 14/10/2025. Confirme ESU e atualizacoes de seguranca ou planeje migracao. Esta coleta nao verifica inscricao ESU ou patches.')
    s=get('storage')
    if s:
        volumes=s.get('volumes') or []
        if not volumes: add('storage','unknown','volumes_unknown','Nenhum volume local confirmado.')
        for v in volumes:
            pct=v.get('free_percent')
            if not isinstance(pct,(int,float)) or not 0<=pct<=100: add('storage','unknown','space_unknown','Espaço livre não confirmado em um volume.')
            elif pct<15: add('storage','warning','disk_low','Volume local com menos de 15% livre; revise capacidade.')
    n=get('network')
    if n and n.get('ip_enabled_adapters')==0: add('network','warning','no_ip_adapter','Nenhum adaptador IP habilitado observado; não é teste de internet.')
    get('services') # Serviço parado pode ser normal; não é falha automaticamente.
    d=get('defender')
    for k in ('antivirus','realtime'):
        if d and d.get(k) is False: add('defender','warning','defender_'+k,'Proteção Defender reportada desativada; verifique política e antivírus alternativo.')
        elif d and d.get(k) is not True: add('defender','unknown','defender_'+k+'_unknown','Estado de proteção não confirmado.')
    f=get('firewall')
    if f:
        profiles=f.get('profiles') or []
        if not profiles: add('firewall','unknown','firewall_unknown','Perfis não confirmados.')
        for p in profiles:
            enabled=str(p.get('enabled','')).lower()
            if enabled=='false': add('firewall','warning','firewall_disabled','Perfil de firewall reportado desativado; revise a política.')
            elif enabled!='true': add('firewall','unknown','firewall_profile_unknown','Estado de perfil não confirmado.')
    get('docker'); get('n8n')
    result.extend(advanced_findings(data))
    return result


def report(data, mode):
    detected = findings(data)
    return {'schema_version':3,'service_plan':build_plan(detected),'mode':mode,'created_at':dt.datetime.now(dt.timezone.utc).isoformat(),'sections':data,'findings':detected, 'limitations':'Snapshot local; inventario opcional de discos nao equivale a SMART completo. Sem teste de temperatura, internet, vulnerabilidades ou disponibilidade continua.'}


def ai_payload(rep):
    # Somente códigos fixos do motor; sem valores do hardware, caminhos, IP, nomes ou logs.
    return {'mode':rep['mode'],'findings':[{'module':f['module'],'severity':f['severity'],'code':f['code']} for f in rep['findings']], 'coverage':{k:rep['sections'][k]['status'] for k in SECTIONS + ADVANCED_SECTIONS if k in rep['sections']}}


def render(rep):
    e=lambda x:html.escape(str(x))
    cards=''.join(f'<section><h2>{e(k)}</h2><p>{e(v["status"])} {e(v.get("reason",""))}</p><pre>{e(json.dumps(v["data"],ensure_ascii=False,indent=2))}</pre></section>' for k,v in rep['sections'].items())
    issues=''.join(f'<tr><td>{e(f["module"])}</td><td>{e(f["severity"])}</td><td>{e(f["message"])}</td></tr>' for f in rep['findings']) or '<tr><td colspan="3">Nenhum alerta pelas regras disponíveis; não equivale a auditoria completa.</td></tr>'
    plan=rep.get('service_plan') or build_plan(rep['findings'])
    task_rows=''.join('<tr>'+''.join('<td>'+e(t[k])+'</td>' for k in ('priority','category','action','criterion'))+'</tr>' for t in plan['tasks'])
    task_rows=task_rows or '<tr><td colspan="4">Nenhuma tarefa acionada pelas regras disponíveis; não equivale a certificação de saúde.</td></tr>'
    plan_html='<section><h2>Plano de atendimento — triagem local</h2><p>P1: revisão prioritária · P2: planejada · V: verificar cobertura · P3: acompanhamento</p><table><tr><th>Prioridade</th><th>Categoria</th><th>Verificação manual</th><th>Critério de encerramento</th></tr>'+task_rows+'</table><small>Regras locais, sem IA generativa nesta etapa. Todas as tarefas exigem revisão humana. Nenhum reparo executado.</small></section>'
    ai=rep.get('ai',{})
    ai_meta='<p>Estado: '+e(ai.get('status','não solicitada'))+((' · '+e(ai['reason'])) if ai.get('reason') else '')+'</p><p><strong>OK indica coleta, não saúde.</strong> A resposta da IA é apenas orientação complementar; não certifica integridade ou ausência de falhas.</p>'
    if ai.get('error_details'):
        ai_meta+='<p>Detalhes técnicos da API: '+e(json.dumps(ai['error_details']))+'</p>'
    if ai.get('status')=='ok':
        ai_meta+='<p>Modelo solicitado: '+e(ai.get('requested_model',''))+' · Tokens reportados: '+e(json.dumps(ai.get('usage',{})))+'</p>'
    counts = {s:sum(v.get('status')==s for v in rep['sections'].values()) for s in ('ok','unknown')}
    summary = f'<section><h2>Resumo da coleta</h2><p>{counts["ok"]} módulos consultados · {counts["unknown"]} inconclusivos · {len(rep["findings"])} achados</p><small>OK indica coleta, não certificação de saúde.</small></section>'
    return f'''<!doctype html><html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>AI Tech Support</title><style>body{{background:#101827;color:#e6edf7;font:15px system-ui;margin:0}}main{{max-width:1100px;margin:auto;padding:24px}}section{{background:#1b293c;border:1px solid #384b65;border-radius:10px;padding:16px;margin:12px 0}}.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:12px}}pre{{white-space:pre-wrap;overflow-wrap:anywhere}}table{{width:100%;border-collapse:collapse}}td,th{{text-align:left;padding:9px;border-bottom:1px solid #43536a}}small{{color:#aebcd0}}</style><main><h1>AI Tech Support — Diagnóstico local</h1><p>Modo: {e(rep['mode'])} · {e(rep['created_at'])}</p>{summary}<section><h2>Achados e recomendações</h2><table><tr><th>Módulo</th><th>Estado</th><th>Observação</th></tr>{issues}</table><p>{e(rep['limitations'])}</p></section>{plan_html}<section><h2>IA opcional</h2>{ai_meta}<pre>{e(ai.get('text','Não solicitada. Nenhum dado enviado à OpenAI.'))}</pre><small>Recomendações não executadas automaticamente; revisão humana necessária.</small></section><div class="grid">{cards}</div></main></html>'''
