import json
from datetime import timedelta

from odoo import fields
from odoo.tests import HttpCase, new_test_user, tagged

MODERN = '2026-07-28'


@tagged('post_install', '-at_install')
class TestMcp(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.employee = new_test_user(cls.env, login='ailab_mcp_employee', groups='base.group_user')
        cls.portal = new_test_user(cls.env, login='ailab_mcp_portal', groups='base.group_portal')
        Keys = cls.env['res.users.apikeys']
        expiration = fields.Datetime.now() + timedelta(days=1)    # Odoo 20 refuse une clé sans échéance
        cls.key = Keys.with_user(cls.employee)._generate('ailab_mcp', "MCP", expiration)
        cls.portal_key = Keys.with_user(cls.portal)._generate('ailab_mcp', "MCP", expiration)
        cls.rpc_key = Keys.with_user(cls.employee)._generate('rpc', "RPC", expiration)
        cls.env['ailab.provider'].search([('kind', '!=', 'simulated')]).active = False
        cls.env['ailab.request'].search([]).unlink()
        cls.env['ailab.request'].create([{'name': "Tiroir bloqué"}, {'name': "Tarif pour 40 bureaux"}])

    def _post(self, method, params=None, *, key=None, modern=True, headers=None, request_id=1):
        params = dict(params or {})
        sent = {'Content-Type': 'application/json', 'Authorization': 'Bearer %s' % (key or self.key)}
        if modern:
            params['_meta'] = {'io.modelcontextprotocol/protocolVersion': MODERN,
                               'io.modelcontextprotocol/clientCapabilities': {}}
            sent.update({'MCP-Protocol-Version': MODERN, 'Mcp-Method': method})
            if method == 'tools/call':
                sent['Mcp-Name'] = params.get('name', '')
        sent.update(headers or {})
        message = {'jsonrpc': '2.0', 'method': method, 'params': params}
        if request_id is not None:
            message['id'] = request_id
        return self.url_open('/ailab/mcp', data=json.dumps(message), headers=sent)

    def test_key_is_required(self):
        response = self.url_open('/ailab/mcp', data='{}', headers={'Content-Type': 'application/json'})
        self.assertEqual(response.status_code, 401)
        self.assertEqual(self._post('tools/list', key='mauvaise-cle').status_code, 401)
        self.assertEqual(self._post('tools/list', key=self.rpc_key).status_code, 401)   # portée RPC : refusée ici
        self.authenticate('admin', 'admin')     # une session ouverte ne remplace pas la clé
        response = self.url_open('/ailab/mcp', data='{}', headers={'Content-Type': 'application/json'})
        self.assertEqual(response.status_code, 401)

    def test_mcp_key_does_not_open_rpc(self):
        response = self.url_open('/json/2/res.partner/search_count', data='{}', headers={
            'Content-Type': 'application/json', 'Authorization': 'Bearer %s' % self.key})
        self.assertEqual(response.status_code, 401)

    def test_scope_is_offered_in_the_key_wizard(self):
        scopes = dict(self.env['res.users.apikeys.description']._fields['scope']._description_selection(self.env))
        self.assertIn('ailab_mcp', scopes)

    def test_get_is_refused(self):
        self.assertEqual(self.url_open('/ailab/mcp', headers={'Authorization': 'Bearer %s' % self.key}).status_code, 405)

    def test_foreign_origin_is_refused(self):
        self.assertEqual(self._post('tools/list', headers={'Origin': 'https://ailleurs.example'}).status_code, 403)

    def test_discover(self):
        result = self._post('server/discover').json()['result']
        self.assertEqual(result['supportedVersions'], [MODERN])
        self.assertEqual(result['resultType'], 'complete')
        self.assertEqual(result['_meta']['io.modelcontextprotocol/serverInfo']['name'], 'oski_ai_lab')

    def test_tools_list_has_no_write_tool(self):
        tools = self._post('tools/list').json()['result']['tools']
        self.assertEqual([tool['name'] for tool in tools], ['describe_model', 'count_records', 'search_records'])
        self.assertEqual(tools[1]['inputSchema']['required'], ['model'])

    def test_tools_call(self):
        result = self._post('tools/call', {'name': 'count_records', 'arguments': {'model': 'ailab.request'}}).json()['result']
        self.assertFalse(result['isError'])
        self.assertEqual(result['structuredContent'], {'count': 2})
        self.assertEqual(json.loads(result['content'][0]['text']), {'count': 2})

    def test_tool_errors(self):
        # Erreur d'exécution : un résultat isError, que le modèle peut lire.
        result = self._post('tools/call', {'name': 'count_records', 'arguments': {'model': 'res.users'}}).json()['result']
        self.assertTrue(result['isError'])
        self.assertIn("n'est pas ouvert", result['content'][0]['text'])
        # Les droits sont ceux du propriétaire de la clé.
        result = self._post('tools/call', {'name': 'count_records', 'arguments': {'model': 'ailab.request'}},
                            key=self.portal_key).json()['result']
        self.assertTrue(result['isError'])
        # Outil inconnu, ou outil d'écriture : erreur de protocole.
        for name in ('update_record', 'inconnu'):
            body = self._post('tools/call', {'name': name, 'arguments': {}}).json()
            self.assertEqual(body['error']['code'], -32602, name)

    def test_modern_protocol_errors(self):
        response = self._post('tools/list', headers={'Mcp-Method': 'tools/call'})
        self.assertEqual((response.status_code, response.json()['error']['code']), (400, -32020))
        response = self._post('prompts/list')
        self.assertEqual((response.status_code, response.json()['error']['code']), (404, -32601))
        response = self.url_open('/ailab/mcp', headers={
            'Content-Type': 'application/json', 'Authorization': 'Bearer %s' % self.key,
        }, data=json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list', 'params': {
            '_meta': {'io.modelcontextprotocol/protocolVersion': '2030-01-01'}}}))
        self.assertEqual((response.status_code, response.json()['error']['code']), (400, -32022))
        self.assertEqual(response.json()['error']['data']['supported'], [MODERN])

    def test_encoded_tool_name_header(self):
        response = self._post('tools/call', {'name': 'count_records', 'arguments': {'model': 'ailab.request'}},
                              headers={'Mcp-Name': '=?base64?Y291bnRfcmVjb3Jkcw==?='})
        self.assertEqual(response.json()['result']['structuredContent'], {'count': 2})

    def test_legacy_client(self):
        result = self._post('initialize', {'protocolVersion': '2025-06-18', 'capabilities': {}}, modern=False).json()['result']
        self.assertEqual(result['protocolVersion'], '2025-06-18')
        self.assertNotIn('resultType', result)
        self.assertEqual(self._post('notifications/initialized', modern=False, request_id=None).status_code, 202)
        self.assertEqual(self._post('ping', modern=False).json()['result'], {})
        tools = self._post('tools/list', modern=False).json()['result']['tools']
        self.assertEqual(len(tools), 3)
        response = self._post('prompts/list', modern=False)
        self.assertEqual((response.status_code, response.json()['error']['code']), (200, -32601))
