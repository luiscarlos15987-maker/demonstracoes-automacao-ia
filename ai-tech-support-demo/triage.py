"""Plano de atendimento determinístico. Não executa ações nem consulta rede."""

# P1 = revisão prioritária; P2 = revisão planejada; P3 = acompanhamento.
# V = verificar cobertura, não é diagnóstico de defeito.
RULES = {
    'windows10_pro_support_review': ('P1','Segurança','Confirmar inscrição ESU e atualizações de segurança nas Configurações. Avaliar migração compatível com o hardware.','Cobertura de segurança confirmada ou plano de migração revisado.'),
    'disk_health_warning': ('P1','Armazenamento','Conferir backup existente e consultar diagnóstico oficial do fabricante. Evitar testes de escrita até avaliação técnica.','Estado do disco e possibilidade de recuperação revisados.'),
    'defender_antivirus': ('P1','Segurança','Conferir proteção instalada na Segurança do Windows e política aplicável.','Proteção ativa confirmada pelo responsável.'),
    'defender_realtime': ('P1','Segurança','Conferir proteção em tempo real e política aplicável.','Proteção efetiva confirmada pelo responsável.'),
    'firewall_disabled': ('P1','Segurança','Revisar perfis e política do firewall com o responsável.','Configuração esperada e proteção verificadas.'),
    'critical_events_observed': ('P1','Estabilidade','Revisar IDs e origem no Visualizador de Eventos e correlacionar com sintomas.','Eventos relevantes identificados e avaliados.'),
    'ram_low': ('P2','Desempenho','Comparar memória disponível em períodos de carga e repouso no Gerenciador de Tarefas.','Pressão de memória sustentada confirmada ou descartada.'),
    'cpu_high': ('P2','Desempenho','Observar CPU ao longo do tempo e identificar processos responsáveis pela carga.','Carga sustentada e causa avaliadas.'),
    'disk_low': ('P2','Armazenamento','Conferir ocupação e capacidade necessária; revisar opções de expansão e arquivos com o responsável.','Plano de capacidade revisado, sem exclusão automática.'),
    'ram_visibility_gap': ('P2','Hardware','Comparar capacidade detectada no firmware e no Gerenciador de Tarefas.','Diferença explicada por avaliação técnica.'),
    'no_ip_adapter': ('P2','Rede','Conferir adaptadores e conectividade local nas Configurações.','Estado de rede esclarecido.'),
    'system_errors_observed': ('P3','Estabilidade','Revisar origem, ID e horário dos erros no Visualizador de Eventos; correlacionar com sintomas.','Relevância dos eventos avaliada.'),
}
ORDER = {'P1':0,'P2':1,'V':2,'P3':3}


def build_plan(findings):
    """Usa códigos fixos. Nunca copia mensagens, nomes ou dados brutos."""
    tasks = {}
    for f in findings:
        code = f.get('code')
        if not isinstance(code,str):
            continue
        severity = f.get('severity')
        if severity == 'unknown':
            # Agrupa por módulo, sem reproduzir o nome de um módulo não reconhecido.
            module = f.get('module')
            known = ('hardware','windows','storage','network','services','defender','firewall','docker','n8n',
                     'memory_inventory','physical_disks','processes','system_events','virtualization')
            module = module if module in known else 'outro'
            key = 'coverage_' + module
            item = ('V','Cobertura: '+module,'Conferir disponibilidade e permissões da consulta, sem elevar privilégios automaticamente.','Resultado confirmado ou limitação documentada.')
        elif code in RULES:
            key,item=code,RULES[code]
        else:
            key='unmapped'
            item=('V','Triagem manual','Revisar achado sem regra de atendimento específica.','Achado classificado pelo responsável.')
        priority,title,action,criterion=item
        tasks[key]={'code':key,'priority':priority,'category':title,'action':action,'criterion':criterion,'status':'pendente_revisao'}
    ordered=sorted(tasks.values(),key=lambda t:(ORDER[t['priority']],t['code']))
    return {'engine':'local_rules_v1','requires_human_review':True,
            'summary':{p:sum(t['priority']==p for t in ordered) for p in ORDER},
            'tasks':ordered}
