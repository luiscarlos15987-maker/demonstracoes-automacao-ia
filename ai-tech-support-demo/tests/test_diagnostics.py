import json
import subprocess
import unittest
from unittest.mock import patch, MagicMock
import urllib.error
import diagnostics as d
import main

class TestDiagnostics(unittest.TestCase):
    def test_rules(self):
        codes={f['code'] for f in d.findings(d.simulated())}
        self.assertEqual(codes,{'ram_low','disk_low'})
    def test_unknown_not_healthy(self):
        data=d.simulated(); data['defender']=d.section(status='unknown')
        self.assertIn('defender_unavailable',{f['code'] for f in d.findings(data)})
    def test_security_false(self):
        data=d.simulated();data['defender']['data']['realtime']=False
        data['firewall']['data']['profiles'][0]['enabled']='False'
        self.assertTrue({'defender_realtime','firewall_disabled'} <= {f['code'] for f in d.findings(data)})
    def test_zero_size(self):
        data=d.simulated();data['storage']['data']['volumes'][0]['free_percent']=None
        self.assertIn('space_unknown',{f['code'] for f in d.findings(data)})
    def test_escaping(self):
        data=d.simulated();data['hardware']['data']['cpu']=['<script>alert(1)</script>']
        rep=d.report(data,'SIMULADO');rep['ai']={'text':'<img src=x onerror=alert(1)>'}
        rendered=d.render(rep)
        self.assertNotIn('<script>',rendered);self.assertIn('&lt;script&gt;',rendered);self.assertNotIn('<img',rendered)
    def test_minimization(self):
        data=d.simulated();data['hardware']['data']['cpu']=['SECRET_NAME'];data['network']['data']['ip']='192.0.2.1'
        payload=json.dumps(d.ai_payload(d.report(data,'LOCAL')))
        self.assertNotIn('SECRET_NAME',payload);self.assertNotIn('192.0.2.1',payload);self.assertNotIn('C:',payload)
    def test_health_only_loopback(self):
        with patch('diagnostics.opener') as op:
            op.return_value.open.return_value.__enter__.return_value.status=200
            self.assertEqual(d.health('healthz'),200)
            op.return_value.open.assert_called_once_with('http://127.0.0.1:5678/healthz',timeout=3)
    def test_ai_no_tools(self):
        with patch('main.opener') as op:
            op.return_value.open.return_value.__enter__.return_value.read.return_value=json.dumps({'status':'completed','output':[{'type':'message','content':[{'type':'output_text','text':'Revisar espaço.'}]}]}).encode()
            self.assertEqual(main.request_ai(d.report(d.simulated(),'LOCAL'),'fixture-key')['text'],'Revisar espaço.')
            req=op.return_value.open.call_args.args[0]
            self.assertEqual(req.full_url,'https://api.openai.com/v1/responses')
            body=json.loads(req.data);self.assertFalse(body['store']);self.assertNotIn('tools',body)
            self.assertNotIn('CPU fictícia',body['input'])
    def test_redirect_blocked(self):
        self.assertIsNone(d.NoRedirect().redirect_request(None,None,302,'',{},'https://example.com'))

    def test_collector_policy_opt_in(self):
        for opt in (False,True):
            data={k:d.section(status='unknown') for k in d.SECTIONS}
            with patch('diagnostics.subprocess.run') as run:
                run.return_value.stdout=json.dumps(d.simulated()).encode()
                d.collect_windows(data,remote_signed=opt)
                args=run.call_args.args[0]
                self.assertEqual('-ExecutionPolicy' in args,opt)
                if opt: self.assertEqual(args[args.index('-ExecutionPolicy')+1],'RemoteSigned')
                self.assertEqual(data['hardware']['status'],'ok')
                self.assertNotIn('Bypass',args)
    def test_collector_failure_visible(self):
        data={k:d.section(status='unknown') for k in d.SECTIONS}
        with patch('diagnostics.subprocess.run',side_effect=subprocess.CalledProcessError(1,['powershell'],stderr=b'PRIVATE')):
            d.collect_windows(data)
        self.assertEqual(data['hardware']['reason'],'powershell_exit_nonzero')
        self.assertNotIn('PRIVATE',d.render(d.report(data,'LOCAL')))
    def test_collector_invalid_response(self):
        data={k:d.section(status='unknown') for k in d.SECTIONS}
        with patch('diagnostics.subprocess.run') as run:
            run.return_value.stdout=b'[]'
            d.collect_windows(data)
        self.assertEqual(data['hardware']['reason'],'powershell_invalid_json')
    def test_partial_collector_response(self):
        data={k:d.section(status='unknown') for k in d.SECTIONS}
        with patch('diagnostics.subprocess.run') as run:
            run.return_value.stdout=json.dumps({'hardware':d.simulated()['hardware']}).encode()
            d.collect_windows(data)
        self.assertEqual(data['hardware']['status'],'ok')
        self.assertEqual(data['defender']['reason'],'query_unavailable')

if __name__=='__main__': unittest.main()
