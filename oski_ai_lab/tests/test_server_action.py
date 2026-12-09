from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import TransactionCase, new_test_user


def answer(text):
    return {'content': text, 'tool_calls': [], 'tokens_in': 0, 'tokens_out': 0}


class TestServerAction(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['ailab.provider'].search([('kind', '!=', 'simulated')]).active = False
        cls.Provider = cls.env.registry['ailab.provider']
        cls.rule = cls.env.ref('oski_ai_lab.ailab_rule_request_category')
        # Les tests posent leur propre règle d'automatisation : celle de la démonstration est écartée.
        cls.env['base.automation'].search([('model_id.model', '=', 'ailab.request')]).active = False
        cls.action = cls.env['ir.actions.server'].create({
            'name': "Classer", 'model_id': cls.env.ref('oski_ai_lab.model_ailab_request').id,
            'state': 'ailab', 'ailab_rule_id': cls.rule.id,
        })
        cls.employee = new_test_user(cls.env, login='ailab_action_employee', groups='base.group_user')

    def _run(self, request):
        return self.action.with_context(active_model='ailab.request', active_id=request.id).run()

    def test_action_fills_the_field(self):
        request = self.env['ailab.request'].create({'name': "Tiroir bloqué", 'description': "Serrure cassée."})
        with patch.object(self.Provider, '_chat_simulated', autospec=True, return_value=answer("incident")):
            self._run(request)
        self.assertEqual(request.category, 'incident')

    def test_unusable_answer_leaves_the_field_empty(self):
        request = self.env['ailab.request'].create({'name': "Tiroir bloqué", 'description': "Serrure cassée."})
        with patch.object(self.Provider, '_chat_simulated', autospec=True, return_value=answer("Je ne sais pas.")):
            self._run(request)
        self.assertFalse(request.category)

    def test_rule_on_another_model_is_a_warning(self):
        self.action.model_id = self.env.ref('base.model_res_partner')
        self.assertIn("autre modèle", self.action.warning)

    def test_automation_classifies_on_create(self):
        self.env['base.automation'].create({
            'name': "Classer à la création", 'model_id': self.action.model_id.id,
            'trigger': 'on_create', 'action_server_ids': [(4, self.action.id)],
        })
        with patch.object(self.Provider, '_chat_simulated', autospec=True, return_value=answer("quote")):
            request = self.env['ailab.request'].with_user(self.employee).create(
                {'name': "Tarif", 'description': "Un prix pour 40 bureaux ?"})
        self.assertEqual(request.category, 'quote')

    def test_provider_failure_does_not_block_the_creation(self):
        self.env['base.automation'].create({
            'name': "Classer à la création", 'model_id': self.action.model_id.id,
            'trigger': 'on_create', 'action_server_ids': [(4, self.action.id)],
        })
        with patch.object(self.Provider, '_chat_simulated', autospec=True, side_effect=UserError("panne")), \
                self.assertLogs('odoo.addons.oski_ai_lab.models.ir_actions_server', level='WARNING'):
            request = self.env['ailab.request'].with_user(self.employee).create(
                {'name': "Tarif", 'description': "Un prix ?"})
        self.assertTrue(request.exists())
        self.assertFalse(request.category)
