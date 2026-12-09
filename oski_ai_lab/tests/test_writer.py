from unittest.mock import patch

from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged


class TestWriter(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['ailab.provider'].search([('kind', '!=', 'simulated')]).active = False
        cls.employee = new_test_user(cls.env, login='ailab_writer', groups='base.group_user')
        cls.request = cls.env['ailab.request'].create({'name': "Tarif pour 40 bureaux"})
        cls.request.message_post(body="Pouvez-vous m'envoyer le devis ?", message_type='comment',
                                 subtype_xmlid='mail.mt_comment')
        cls.request.message_post(body="Marge minimale : 12 %.", message_type='comment',
                                 subtype_xmlid='mail.mt_note')

    def test_draft_uses_thread_and_instruction(self):
        Provider = self.env.registry['ailab.provider']
        with patch.object(Provider, '_chat_simulated', autospec=True,
                          return_value={'content': " Bonjour. ", 'tool_calls': [], 'tokens_in': 0, 'tokens_out': 0}) as chat:
            result = self.env['ailab.writer'].with_user(self.employee).draft_message(
                'ailab.request', self.request.id, "Répondre que le devis part demain")
        self.assertEqual(result, {'text': "Bonjour."})
        messages = chat.call_args.args[1]
        self.assertEqual([m['role'] for m in messages], ['system', 'user'])
        self.assertIn("Tarif pour 40 bureaux (Demande client)", messages[1]['content'])
        self.assertIn("m'envoyer le devis", messages[1]['content'])
        self.assertNotIn("Marge minimale", messages[1]['content'])
        self.assertIn("Consigne : Répondre que le devis part demain", messages[1]['content'])

    def test_empty_instruction(self):
        with self.assertRaises(UserError):
            self.env['ailab.writer'].draft_message('ailab.request', self.request.id, "  ")

    def test_model_without_thread(self):
        with self.assertRaises(UserError):
            self.env['ailab.writer'].draft_message('res.country', self.env.ref('base.fr').id, "x")

    def test_no_read_access_no_draft(self):
        portal = new_test_user(self.env, login='ailab_portal', groups='base.group_portal')
        with self.assertRaises(AccessError):
            self.env['ailab.writer'].with_user(portal).draft_message('ailab.request', self.request.id, "x")


@tagged('post_install', '-at_install')
class TestDraftTour(HttpCase):

    def test_draft_tour(self):
        self.env['ailab.provider'].search([('kind', '!=', 'simulated')]).active = False
        request = self.env['ailab.request'].create({'name': "Demande du tour"})
        self.start_tour("/odoo/ai-lab/%s" % request.id, 'ailab_draft_tour', login='admin')
