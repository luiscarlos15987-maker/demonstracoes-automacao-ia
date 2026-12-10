import json
import io
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
import diagnostics as d
import main

class TestOptionalAI(unittest.TestCase):
    def setUp(self):
        self.rep=d.report(d.simulated(True),'LOCAL')

    def response(self,op,body):
        op.return_value.open.return_value.__enter__.return_value.read.return_value=json.dumps(body).encode()

    def test_usage(self):
        with patch('main.opener') as op:
            self.response(op,{'status':'completed','output':[{'type':'message','content':[{'type':'output_text','text':'Revisão manual.'}]}],'usage':{'input_tokens':120,'output_tokens':30,'total_tokens':150,'private':'SECRET'}})
            ai=main.request_ai(self.rep,'fixture-key')
            self.assertEqual(ai['usage'],{'input_tokens':120,'output_tokens':30,'total_tokens':150})
            self.assertNotIn('SECRET',json.dumps(ai))
            req=op.return_value.open.call_args.args[0]
            self.assertEqual(json.loads(req.data)['max_output_tokens'],500)
            op.return_value.open.assert_called_once()

    def test_incomplete(self):
        with patch('main.opener') as op:
            self.response(op,{'status':'incomplete','output':[]})
            with self.assertRaisesRegex(main.AIError,'response_not_completed'):
                main.request_ai(self.rep,'fixture-key')

    def test_invalid_shape(self):
        with patch('main.opener') as op:
            self.response(op,[])
            with self.assertRaisesRegex(main.AIError,'invalid_response'):
                main.request_ai(self.rep,'fixture-key')

    def test_no_text(self):
        with patch('main.opener') as op:
            self.response(op,{'status':'completed','output':[{'type':'message','content':[{'type':'refusal','refusal':'not text'}]}]})
            with self.assertRaisesRegex(main.AIError,'no_text'):
                main.request_ai(self.rep,'fixture-key')

    def test_http_failure(self):
        with patch('main.opener') as op:
            stream=io.BytesIO(b'{"error":{"code":"insufficient_quota"}}')
            op.return_value.open.side_effect=HTTPError('https://api.openai.com/v1/responses',429,'PRIVATE',{},stream)
            with self.assertRaisesRegex(main.AIError,'rate_or_quota') as ctx:
                main.request_ai(self.rep,'fixture-key')
            self.assertEqual(ctx.exception.details,{'http_status':429,'api_error_code':'insufficient_quota'})
            self.assertTrue(stream.closed)
            op.return_value.open.assert_called_once()

    def test_cancel_no_request(self):
        with patch('main.request_ai') as req, patch('builtins.print'):
            ai=main.run_optional_ai(self.rep,confirm=lambda _: 'NÃO',secret=lambda _: self.fail('no key prompt expected'))
            self.assertEqual(ai['status'],'cancelled')
            req.assert_not_called()

    def test_failure_keeps_local_plan(self):
        with patch('main.request_ai',side_effect=main.AIError('authentication')), patch.dict('os.environ',{'OPENAI_API_KEY':'fixture-key'}), patch('builtins.print'):
            ai=main.run_optional_ai(self.rep,confirm=lambda _: 'ENVIAR')
            self.assertEqual(ai['reason'],'authentication')
            self.rep['ai']=ai
            self.assertIn('Plano de atendimento',d.render(self.rep))
            self.assertNotIn('fixture-key',d.render(self.rep))

    def test_missing_usage_not_zero(self):
        with patch('main.opener') as op:
            self.response(op,{'status':'completed','output':[{'type':'message','content':[{'type':'output_text','text':'Revisão.'}]}]})
            self.assertEqual(main.request_ai(self.rep,'fixture-key')['usage'],{})

    def test_http_bad_request_safe_details(self):
        stream=io.BytesIO(json.dumps({'error':{'code':'unsupported_parameter','param':'max_output_tokens','message':'SECRET_KEY'}}).encode())
        err=main.classify_http_error(HTTPError('https://api.openai.com/v1/responses',400,'SECRET',{},stream))
        self.assertEqual(str(err),'bad_request')
        self.assertEqual(err.details,{'http_status':400,'api_error_code':'unsupported_parameter','api_error_param':'max_output_tokens'})
        self.assertTrue(stream.closed)

    def test_http_unrecognized_fields_not_saved(self):
        stream=io.BytesIO(b'{"error":{"code":"SECRET_CODE","param":"SECRET_PARAM","message":"SECRET_MESSAGE"}}')
        err=main.classify_http_error(HTTPError('https://api.openai.com/v1/responses',404,'SECRET',{},stream))
        self.assertEqual(err.details,{'http_status':404})
        self.assertEqual(str(err),'not_found')
        self.assertTrue(stream.closed)

    def test_http_non_json(self):
        stream=io.BytesIO(b'<html>PRIVATE</html>')
        err=main.classify_http_error(HTTPError('https://api.openai.com/v1/responses',503,'PRIVATE',{},stream))
        self.assertEqual(str(err),'server_error')
        self.assertEqual(err.details,{'http_status':503})
        self.assertTrue(stream.closed)

    def test_http_oversized(self):
        stream=io.BytesIO(b'x'*70000)
        err=main.classify_http_error(HTTPError('https://api.openai.com/v1/responses',400,'PRIVATE',{},stream))
        self.assertEqual(err.details,{'http_status':400})
        self.assertTrue(stream.closed)

    def test_http_details_reach_report(self):
        with patch('main.request_ai',side_effect=main.AIError('not_found',{'http_status':404,'api_error_code':'model_not_found'})), patch.dict('os.environ',{'OPENAI_API_KEY':'fixture-key'}), patch('builtins.print'):
            self.rep['ai']=main.run_optional_ai(self.rep,confirm=lambda _: 'ENVIAR')
        self.assertEqual(self.rep['ai']['error_details']['http_status'],404)
        self.assertIn('model_not_found',d.render(self.rep))
        self.assertNotIn('fixture-key',d.render(self.rep))

    def test_consent_case_variants(self):
        for value in ('ENVIAR', 'Enviar', 'enviar', ' enviar '):
            with self.subTest(value=value), patch('main.request_ai',return_value={'status':'ok'}) as req, patch.dict('os.environ',{'OPENAI_API_KEY':'fixture-key'}), patch('builtins.print'):
                self.assertEqual(main.run_optional_ai(self.rep,confirm=lambda _: value)['status'],'ok')
                req.assert_called_once_with(self.rep,'fixture-key')

    def test_consent_rejects_other_inputs(self):
        for value in ('', 'sim', 'não', 'enviar agora', 'ENVIAR NÃO'):
            with self.subTest(value=value), patch('main.request_ai') as req, patch('builtins.print'):
                self.assertEqual(main.run_optional_ai(self.rep,confirm=lambda _: value,secret=lambda _: self.fail('no key prompt expected'))['status'],'cancelled')
                req.assert_not_called()

    def test_prompt_distinguishes_coverage(self):
        with patch('main.opener') as op:
            self.response(op,{'status':'completed','output':[{'type':'message','content':[{'type':'output_text','text':'Revisão manual.'}]}]})
            main.request_ai(self.rep,'fixture-key')
            instructions=json.loads(op.return_value.open.call_args.args[0].data)['instructions']
            self.assertIn('ok significa apenas coleta concluída',instructions)
            self.assertIn('Não infira integridade',instructions)

    def test_http_status_classification(self):
        for status,reason in ((401,'authentication'),(403,'permission'),(404,'not_found'),(429,'rate_or_quota'),(500,'server_error')):
            with self.subTest(status=status):
                stream=io.BytesIO(b'{}')
                err=main.classify_http_error(HTTPError('https://api.openai.com/v1/responses',status,'PRIVATE',{},stream))
                self.assertEqual(str(err),reason)
                self.assertEqual(err.details,{'http_status':status})
                self.assertTrue(stream.closed)

    def test_ai_report_coverage_notice(self):
        self.rep['ai']={'status':'ok','text':'<script>unsafe</script>','requested_model':'gpt-4o-mini','usage':{}}
        rendered=d.render(self.rep)
        self.assertIn('OK indica coleta, não saúde',rendered)
        self.assertIn('&lt;script&gt;unsafe&lt;/script&gt;',rendered)
        self.assertNotIn('<script>unsafe</script>',rendered)

if __name__=='__main__': unittest.main()
