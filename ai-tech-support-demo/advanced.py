"""Diagnostico avancado opcional; regras locais, sem executar reparos."""
import math

ADVANCED_SECTIONS = ('memory_inventory','physical_disks','processes','system_events','virtualization')


def sample_advanced():
    data = {
        'memory_inventory': {'installed_gib':32,'visible_gib':16,'modules':[{'capacity_gib':16},{'capacity_gib':16}]},
        'physical_disks': {'disks':[{'size_gib':476,'media_type':'SSD','health':'Healthy','operational':['OK']}]},
        'processes': {'total':100,'top_working_set':[{'name':'processo ficticio','working_set_mib':500}]},
        'system_events': {'window_hours':24,'sample_limit':100,'observed':2,'critical':1,'errors':1,'sample_may_be_truncated':False},
        'virtualization': {'hypervisor_present':True,'firmware_flags':[None],'optional_features':[{'name':'VirtualMachinePlatform','install_state':1}]},
    }
    return {k:{'status':'ok','data':v} for k,v in data.items()}


def number(v):
    return type(v) in (int,float) and math.isfinite(v) and v>=0


def advanced_findings(data):
    out=[]
    def add(module,severity,code,message):
        out.append(dict(module=module,severity=severity,code=code,message=message))
    for k in ADVANCED_SECTIONS:
        if k not in data:
            continue
        entry=data[k]
        v=entry.get('data')
        if entry.get('status')!='ok' or not isinstance(v,dict):
            add(k,'unknown',k+'_unavailable','Consulta avancada inconclusiva; nao indica falha do componente.')
            continue
        if k=='memory_inventory':
            installed,visible=v.get('installed_gib'),v.get('visible_gib')
            if not (number(installed) and number(visible) and installed>0 and visible>0 and visible<=installed+0.5):
                add(k,'unknown','ram_inventory_unknown','Capacidades inconsistentes ou indisponiveis.')
            elif installed-visible>=max(1,installed*.10):
                add(k,'warning','ram_visibility_gap','Diferenca relevante entre RAM inventariada e visivel. Verifique no Gerenciador de Tarefas e firmware; nao altere configuracoes automaticamente.')
        elif k=='physical_disks':
            disks=v.get('disks')
            if not isinstance(disks,list) or not disks:
                add(k,'unknown','physical_disks_empty','Inventario de discos indisponivel.')
                continue
            for disk in disks:
                health=str(disk.get('health','')).lower() if isinstance(disk,dict) else ''
                if health in ('warning','unhealthy'):
                    add(k,'warning','disk_health_warning','O provedor de armazenamento reportou alerta; confira backup e diagnostico do fabricante.')
                elif health!='healthy':
                    add(k,'unknown','disk_health_unknown','Saude fisica nao confirmada pelo provedor.')
        elif k=='system_events':
            count=v.get('critical')
            if not number(count):
                add(k,'unknown','critical_events_unknown','Contagem de eventos criticos nao confirmada.')
            elif count>0:
                add(k,'warning','critical_events_observed','Eventos criticos observados na amostra de 24h. Revise o Visualizador de Eventos; nao confirma defeito ativo.')
            errors=v.get('errors')
            if not number(errors):
                add(k,'unknown','system_errors_unknown','Contagem de erros nao confirmada.')
            elif errors>0:
                add(k,'info','system_errors_observed','Erros observados no log System na amostra de 24h. Revise origem e ID no Visualizador de Eventos; nao confirma defeito ativo.')
        elif k=='virtualization':
            if v.get('hypervisor_present') is None:
                add(k,'unknown','hypervisor_unknown','Presenca do hipervisor nao confirmada.')
            # Flags de firmware podem ser indisponiveis quando o hipervisor ja esta ativo.
        elif k=='processes':
            if not isinstance(v.get('top_working_set'),list) or not number(v.get('total')):
                add(k,'unknown','process_inventory_unknown','Amostra de processos indisponivel.')
    return out
