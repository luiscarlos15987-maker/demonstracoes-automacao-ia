import unittest
import json
import diagnostics as d
from triage import build_plan

def finding(code,severity='warning',module='windows'):
    return {'code':code,'severity':severity,'module':module,'message':'PRIVATE RAW DATA'}

class TestTriage(unittest.TestCase):
    def test_priorities(self):
        p=build_plan([finding('system_errors_observed','info'),finding('ram_low'),finding('windows10_pro_support_review')])
        self.assertEqual([t['priority'] for t in p['tasks']],['P1','P2','P3'])
        self.assertTrue(p['requires_human_review'])
    def test_unknown_not_failure(self):
        p=build_plan([finding('n8n_unavailable','unknown','n8n')])
        self.assertEqual(p['summary']['V'],1)
        self.assertEqual(p['summary']['P1'],0)
    def test_deduplicates(self):
        p=build_plan([finding('disk_low'),finding('disk_low')])
        self.assertEqual(len(p['tasks']),1)
    def test_empty(self):
        self.assertEqual(build_plan([])['tasks'],[])
    def test_unmapped_private(self):
        p=build_plan([finding('PRIVATE CODE'),finding('other','unknown','PRIVATE MODULE')])
        self.assertNotIn('PRIVATE',json.dumps(p))
        self.assertEqual(p['summary']['V'],2)
    def test_report_and_html(self):
        rep=d.report(d.simulated(True),'SIMULADO')
        self.assertEqual(rep['schema_version'],3)
        self.assertIn('service_plan',rep)
        self.assertIn('Plano de atendimento',d.render(rep))
        self.assertTrue(all(t['status']=='pendente_revisao' for t in rep['service_plan']['tasks']))
    def test_plan_not_sent_to_ai(self):
        rep=d.report(d.simulated(True),'SIMULADO')
        self.assertNotIn('service_plan',d.ai_payload(rep))
        self.assertNotIn('action',json.dumps(d.ai_payload(rep)))

if __name__=='__main__': unittest.main()
