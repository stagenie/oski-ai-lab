from unittest.mock import patch

from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged


def answer(text):
    return {'content': text, 'tool_calls': [], 'tokens_in': 0, 'tokens_out': 0}


class TestFieldRule(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['ailab.provider'].search([('kind', '!=', 'simulated')]).active = False
        cls.Provider = cls.env.registry['ailab.provider']
        cls.summary_rule = cls.env.ref('oski_ai_lab.ailab_rule_request_summary')
        cls.category_rule = cls.env.ref('oski_ai_lab.ailab_rule_request_category')
        cls.employee = new_test_user(cls.env, login='ailab_rule_employee', groups='base.group_user')
        cls.request = cls.env['ailab.request'].create({
            'name': "Tiroir bloqué", 'description': "La serrure tourne dans le vide.",
            'partner_id': cls.env['res.partner'].create({'name': "Client Secret"}).id,
        })

    def test_only_source_fields_are_sent(self):
        with patch.object(self.Provider, '_chat_simulated', autospec=True, return_value=answer("x")) as chat:
            self.summary_rule._generate(self.request)
        sent = chat.call_args.args[1][1]['content']
        self.assertIn("Objet : Tiroir bloqué", sent)
        self.assertIn("Demande : La serrure tourne dans le vide.", sent)
        self.assertNotIn("Client Secret", sent)

    def test_nothing_to_send_nothing_asked(self):
        self.summary_rule.source_field_ids = self.env.ref('oski_ai_lab.field_ailab_request__description')
        self.request.description = False
        with patch.object(self.Provider, '_chat_simulated', autospec=True,
                          side_effect=AssertionError("aucun appel attendu")):
            self.assertFalse(self.summary_rule._generate(self.request))

    def test_char_is_cleaned(self):
        with patch.object(self.Provider, '_chat_simulated', autospec=True,
                          return_value=answer(' « Serrure du tiroir\n cassée. » ')):
            self.assertEqual(self.summary_rule._generate(self.request), "Serrure du tiroir cassée.")

    def test_selection_accepts_key_or_label_only(self):
        for text, expected in (("incident", 'incident'), ("Incident.", 'incident'),
                               ("Demande de devis", 'quote'), ("C'est un incident de livraison", False)):
            with patch.object(self.Provider, '_chat_simulated', autospec=True, return_value=answer(text)):
                self.assertEqual(self.category_rule._generate(self.request), expected, text)

    def test_propose_does_not_write(self):
        with patch.object(self.Provider, '_chat_simulated', autospec=True, return_value=answer("incident")):
            result = self.env['ailab.field.rule'].with_user(self.employee).propose(
                'ailab.request', self.request.id, 'category')
        self.assertEqual(result, {'value': 'incident'})
        self.assertFalse(self.request.category)

    def test_propose_needs_write_access_and_a_rule(self):
        portal = new_test_user(self.env, login='ailab_rule_portal', groups='base.group_portal')
        with self.assertRaises(AccessError):
            self.env['ailab.field.rule'].with_user(portal).propose('ailab.request', self.request.id, 'summary')
        with self.assertRaises(UserError):
            self.env['ailab.field.rule'].with_user(self.employee).propose('ailab.request', self.request.id, 'name')

    def test_cron_fills_empty_fields_only(self):
        self.env['ailab.request'].search([]).write({'summary': "déjà là", 'category': 'other'})
        self.request.write({'summary': False, 'category': False})
        kept = self.env['ailab.request'].create({'name': "Autre", 'description': "x", 'summary': "gardé"})
        with patch.object(self.Provider, '_chat_simulated', autospec=True, return_value=answer("incident")):
            self.env['ailab.field.rule']._cron_fill()
        self.assertEqual(self.request.summary, "incident")
        self.assertEqual(self.request.category, 'incident')
        self.assertEqual(kept.summary, "gardé")
        self.assertEqual(kept.category, 'incident')

    def test_cron_survives_a_provider_failure(self):
        self.request.summary = False
        with patch.object(self.Provider, '_chat_simulated', autospec=True, side_effect=UserError("panne")):
            self.env['ailab.field.rule']._cron_fill()
        self.assertFalse(self.request.summary)


@tagged('post_install', '-at_install')
class TestFillTour(HttpCase):

    def test_fill_tour(self):
        self.env['ailab.provider'].search([('kind', '!=', 'simulated')]).active = False
        request = self.env['ailab.request'].create({'name': "Demande du tour", 'description': "Un texte."})
        self.start_tour("/odoo/ai-lab/%s" % request.id, 'ailab_fill_tour', login='admin')
        self.assertTrue(request.summary.startswith("Réponse simulée"))
