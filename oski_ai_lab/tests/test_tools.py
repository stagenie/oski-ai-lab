from unittest.mock import patch

import requests

from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, new_test_user


class TestTools(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['ailab.provider'].search([('kind', '!=', 'simulated')]).active = False
        cls.env['base.automation'].search([('model_id.model', '=', 'ailab.request')]).active = False
        cls.employee = new_test_user(cls.env, login='ailab_tool_employee', groups='base.group_user')
        cls.portal = new_test_user(cls.env, login='ailab_tool_portal', groups='base.group_portal')
        cls.env['ailab.request'].search([]).unlink()
        cls.env['ailab.request'].create([
            {'name': "Tiroir bloqué", 'category': 'incident', 'description': "TEXTE NON EXPOSÉ"},
            {'name': "Livraison incomplète", 'category': 'incident', 'state': 'done'},
            {'name': "Tarif pour 40 bureaux", 'category': 'quote'},
        ])
        cls.toolbox = cls.env['ailab.toolbox'].with_user(cls.employee)

    def test_describe_gives_exposed_fields_and_selection_values(self):
        result = self.toolbox._call('describe_model', {'model': 'ailab.request'})
        names = [field['name'] for field in result['fields']]
        self.assertIn('category', names)
        self.assertNotIn('description', names)
        category = next(field for field in result['fields'] if field['name'] == 'category')
        self.assertEqual(category['values']['quote'], "Demande de devis")

    def test_count_and_search_with_filters(self):
        self.assertEqual(self.toolbox._call('count_records', {'model': 'ailab.request'}), {'count': 3})
        self.assertEqual(self.toolbox._call(
            'count_records', {'model': 'ailab.request', 'filters': {'category': 'incident', 'state': 'new'}}),
            {'count': 1})
        rows = self.toolbox._call('search_records', {'model': 'ailab.request', 'filters': {'name': 'tiroir'}})['records']
        self.assertEqual([row['name'] for row in rows], ["Tiroir bloqué"])
        self.assertNotIn('description', rows[0])

    def test_selection_filter_accepts_the_label_and_refuses_the_unknown(self):
        count = self.toolbox._call('count_records', {'model': 'ailab.request', 'filters': {'category': 'Incident'}})
        self.assertEqual(count, {'count': 2})
        with self.assertRaises(UserError) as error:
            self.toolbox._call('count_records', {'model': 'ailab.request', 'filters': {'category': 'panne'}})
        self.assertIn("incident", str(error.exception))

    def test_limit_is_capped(self):
        self.env['ailab.request'].create([{'name': "Demande %s" % i} for i in range(30)])
        rows = self.toolbox._call('search_records', {'model': 'ailab.request', 'limit': 500})['records']
        self.assertEqual(len(rows), 20)

    def test_whitelist(self):
        for arguments in ({'model': 'res.users'}, {'model': 'modele.inconnu'}):
            with self.assertRaises(UserError):
                self.toolbox._call('count_records', arguments)
        with self.assertRaises(UserError):
            self.toolbox._call('count_records', {'model': 'ailab.request', 'filters': {'description': 'x'}})
        with self.assertRaises(UserError):
            self.toolbox._call('unlink_records', {'model': 'ailab.request'})

    def test_user_rights_apply(self):
        with self.assertRaises(AccessError):
            self.env['ailab.toolbox'].with_user(self.portal)._call('count_records', {'model': 'ailab.request'})

    def test_agent_loop_with_simulated_provider(self):
        result = self.env['ailab.agent'].with_user(self.employee).ask(
            'outil:count_records {"model": "ailab.request", "filters": {"category": "incident"}}')
        self.assertEqual(result['proposals'], [])
        self.assertEqual(result['steps'], [{
            'tool': 'count_records',
            'arguments': {'model': 'ailab.request', 'filters': {'category': 'incident'}},
            'result': {'count': 2},
        }])
        self.assertEqual(result['answer'], 'Résultat : {"count": 2}')

    def test_agent_returns_tool_errors_to_the_model(self):
        result = self.env['ailab.agent'].with_user(self.employee).ask('outil:count_records {"model": "res.users"}')
        self.assertIn("n'est pas ouvert", result['steps'][0]['error'])
        self.assertIn("Erreur", result['answer'])

    def test_agent_stops_after_max_steps(self):
        Provider = self.env.registry['ailab.provider']
        loop = {'content': '', 'tokens_in': 0, 'tokens_out': 0,
                'tool_calls': [{'id': 'a', 'name': 'count_records', 'arguments': {'model': 'ailab.request'}}]}
        with patch.object(Provider, '_chat_simulated', autospec=True, return_value=loop) as chat:
            result = self.env['ailab.agent'].with_user(self.employee).ask("Combien de demandes ?")
        self.assertEqual(chat.call_count, 5)
        self.assertIn("5 étapes", result['answer'])

    def test_openai_tool_call_shape(self):
        remote = self.env['ailab.provider'].create({
            'name': "Distant", 'kind': 'openai', 'base_url': 'http://ia.exemple.test/v1', 'model': 'm'})

        class Response:
            def raise_for_status(self):
                pass

            def json(self):
                return {'choices': [{'message': {'content': None, 'tool_calls': [{
                    'id': 'call_1', 'type': 'function',
                    'function': {'name': 'count_records', 'arguments': '{"model": "ailab.request"}'}}]}}]}

        with patch.object(requests, 'post', return_value=Response()) as post:
            answer = remote._chat([{'role': 'user', 'content': "x"}], tools=self.env['ailab.toolbox']._specs())
        self.assertEqual(answer['tool_calls'], [
            {'id': 'call_1', 'name': 'count_records', 'arguments': {'model': 'ailab.request'}}])
        sent = post.call_args.kwargs['json']['tools']
        self.assertEqual(sent[0]['type'], 'function')
        self.assertEqual(sent[0]['function']['name'], 'describe_model')
