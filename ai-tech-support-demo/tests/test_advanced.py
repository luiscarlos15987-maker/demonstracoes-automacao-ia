import json
import unittest
from unittest.mock import patch
import diagnostics as d
from advanced import ADVANCED_SECTIONS, advanced_findings

class TestAdvanced(unittest.TestCase):
    def test_opt_in(self):
        self.assertEqual(set(d.simulated()),set(d.SECTIONS))
        self.assertEqual(set(d.simulated(True)),set(d.SECTIONS+ADVANCED_SECTIONS))
    def test_ram_gap(self):
        data=d.simulated(True)
        self.assertIn('ram_visibility_gap',{f['code'] for f in advanced_findings(data)})
        data['memory_inventory']['data']['visible_gib']=31.9
        self.assertNotIn('ram_visibility_gap',{f['code'] for f in advanced_findings(data)})
    def test_disk_and_events(self):
        data=d.simulated(True)
        data['physical_disks']['data']['disks'][0]['health']='Unhealthy'
        self.assertTrue({'disk_health_warning','critical_events_observed'} <= {f['code'] for f in advanced_findings(data)})
    def test_unknown_disk(self):
        data=d.simulated(True)
        data['physical_disks']['data']['disks'][0]['health']='Unknown'
        self.assertIn('disk_health_unknown',{f['code'] for f in advanced_findings(data)})
    def test_invalid_ram(self):
        data=d.simulated(True)
        data['memory_inventory']['data']['installed_gib']=None
        self.assertIn('ram_inventory_unknown',{f['code'] for f in advanced_findings(data)})
    def test_advanced_privacy(self):
        data=d.simulated(True)
        data['processes']['data']['top_working_set'][0]['name']='SECRET_PROCESS'
        payload=json.dumps(d.ai_payload(d.report(data,'LOCAL')))
        self.assertNotIn('SECRET_PROCESS',payload)
        self.assertNotIn('working_set_mib',payload)
        self.assertNotIn('installed_gib',payload)
    def test_advanced_collector_flag(self):
        data={k:d.section(status='unknown') for k in d.SECTIONS+ADVANCED_SECTIONS}
        with patch('diagnostics.subprocess.run') as run:
            run.return_value.stdout=json.dumps(d.simulated(True)).encode()
            d.collect_windows(data,remote_signed=True,advanced=True)
            self.assertIn('-Advanced',run.call_args.args[0])
            self.assertEqual(data['memory_inventory']['status'],'ok')

    def test_noncritical_errors(self):
        data=d.simulated(True)
        data['system_events']['data']['critical']=0
        data['system_events']['data']['errors']=2
        result={f['code']:f['severity'] for f in advanced_findings(data)}
        self.assertEqual(result['system_errors_observed'],'info')
        self.assertNotIn('critical_events_observed',result)
    def test_zero_noncritical_errors(self):
        data=d.simulated(True)
        data['system_events']['data']['errors']=0
        self.assertNotIn('system_errors_observed',{f['code'] for f in advanced_findings(data)})
    def test_windows10_lifecycle(self):
        data=d.simulated()
        data['windows']['data']['edition']='Microsoft Windows 10 Pro'
        self.assertIn('windows10_pro_support_review',{f['code'] for f in d.findings(data)})
        for edition in ('Microsoft Windows 11 Pro','Microsoft Windows 10 Enterprise LTSC'):
            data['windows']['data']['edition']=edition
            self.assertNotIn('windows10_pro_support_review',{f['code'] for f in d.findings(data)})

if __name__=='__main__': unittest.main()
