from unittest.mock import patch

import requests

from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, new_test_user


class TestProvider(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.simulated = cls.env.ref('oski_ai_lab.ailab_provider_simulated')
        # La base de travail peut porter d'autres fiches : le test ne garde que les siennes.
        (cls.env['ailab.provider'].search([]) - cls.simulated).active = False
        cls.remote = cls.env['ailab.provider'].create({
            'name': "Distant", 'kind': 'openai', 'sequence': 1,
            'base_url': 'http://ia.exemple.test/v1/', 'model': 'modele-test', 'api_key': 'cle-secrete',
        })
        cls.employee = new_test_user(cls.env, login='ailab_employee', groups='base.group_user')

    def test_simulated_answers_without_network(self):
        with patch.object(requests, 'post', side_effect=AssertionError("aucun appel réseau attendu")):
            answer = self.simulated._chat([{'role': 'user', 'content': "Bonjour"}])
        self.assertEqual(answer['content'], "Réponse simulée à : Bonjour")
        self.assertEqual(answer['tokens_in'], 1)

    def test_default_is_lowest_sequence(self):
        self.assertEqual(self.env['ailab.provider']._get_default(), self.remote)
        self.remote.active = False
        self.assertEqual(self.env['ailab.provider']._get_default(), self.simulated)

    def test_no_provider(self):
        self.env['ailab.provider'].search([]).active = False
        with self.assertRaises(UserError):
            self.env['ailab.provider']._get_default()

    def test_openai_call_shape(self):
        class Response:
            def raise_for_status(self):
                pass

            def json(self):
                return {'choices': [{'message': {'content': "Bonjour."}}],
                        'usage': {'prompt_tokens': 7, 'completion_tokens': 2}}

        with patch.object(requests, 'post', return_value=Response()) as post:
            answer = self.remote._chat([{'role': 'user', 'content': "Dis bonjour"}])
        self.assertEqual(answer, {'content': "Bonjour.", 'tool_calls': [], 'tokens_in': 7, 'tokens_out': 2})
        args, kwargs = post.call_args
        self.assertEqual(args[0], 'http://ia.exemple.test/v1/chat/completions')
        self.assertEqual(kwargs['headers']['Authorization'], 'Bearer cle-secrete')
        self.assertEqual(kwargs['json']['model'], 'modele-test')
        self.assertEqual(kwargs['timeout'], 60)

    def test_openai_errors_become_user_errors(self):
        for error in (requests.exceptions.Timeout(), requests.exceptions.ConnectionError("refus")):
            with patch.object(requests, 'post', side_effect=error), self.assertRaises(UserError) as caught:
                self.remote._chat([{'role': 'user', 'content': "x"}])
            self.assertNotIn('exemple.test', str(caught.exception))

    def test_employee_reads_neither_provider_nor_key(self):
        with self.assertRaises(AccessError):
            self.remote.with_user(self.employee).read(['name'])
        # ... mais le fournisseur par défaut lui est rendu, en sudo, pour l'appel.
        provider = self.env['ailab.provider'].with_user(self.employee)._get_default()
        self.assertEqual(provider, self.remote)
        with self.assertRaises(AccessError):
            self.remote.with_user(self.employee).api_key
