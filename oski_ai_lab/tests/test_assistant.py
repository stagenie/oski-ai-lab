from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged


def open_request_fields(env):
    """Le fichier de données est en noupdate : sur une base mise à jour depuis le chapitre 6,
    les champs modifiables ne sont pas cochés. Les tests posent donc leur propre réglage."""
    env.ref('oski_ai_lab.ailab_exposed_request').write_field_ids = (
        env.ref('oski_ai_lab.field_ailab_request__state') + env.ref('oski_ai_lab.field_ailab_request__category'))


class TestProposals(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['ailab.provider'].search([('kind', '!=', 'simulated')]).active = False
        open_request_fields(cls.env)
        cls.employee = new_test_user(cls.env, login='ailab_assist_employee', groups='base.group_user')
        cls.portal = new_test_user(cls.env, login='ailab_assist_portal', groups='base.group_portal')
        cls.request = cls.env['ailab.request'].create({'name': "Tiroir bloqué"})
        cls.agent = cls.env['ailab.agent'].with_user(cls.employee)

    def test_the_tool_proposes_and_does_not_write(self):
        result = self.agent.ask(
            'outil:update_record {"model": "ailab.request", "id": %s, "values": {"state": "done"}}' % self.request.id)
        self.assertEqual(result['proposals'], [{
            'model': 'ailab.request', 'id': self.request.id, 'values': {'state': 'done'},
            'summary': "Tiroir bloqué : État → Traitée",
        }])
        self.assertEqual(self.request.state, 'new')

    def test_apply_writes_as_the_user(self):
        summary = self.agent.apply('ailab.request', self.request.id, {'state': 'done'})
        self.assertEqual(self.request.state, 'done')
        self.assertEqual(summary, "Tiroir bloqué : État → Traitée")
        self.assertEqual(self.request.write_uid, self.employee)

    def test_a_selection_label_is_accepted(self):
        self.agent.apply('ailab.request', self.request.id, {'state': "Traitée"})
        self.assertEqual(self.request.state, 'done')

    def test_apply_checks_again(self):
        for values in ({'name': "Autre objet"}, {'state': 'inconnu'}, {'state': 1}, {}, {'description': "x"}):
            with self.assertRaises(UserError, msg=values):
                self.agent.apply('ailab.request', self.request.id, values)
        with self.assertRaises(UserError):
            self.agent.apply('res.users', self.employee.id, {'login': 'x'})
        with self.assertRaises(UserError):
            self.agent.apply('ailab.request', 0, {'state': 'done'})
        with self.assertRaises(AccessError):
            self.env['ailab.agent'].with_user(self.portal).apply('ailab.request', self.request.id, {'state': 'done'})
        self.assertEqual(self.request.state, 'new')

    def test_refused_proposal_goes_back_to_the_model(self):
        result = self.agent.ask(
            'outil:update_record {"model": "ailab.request", "id": %s, "values": {"name": "x"}}' % self.request.id)
        self.assertEqual(result['proposals'], [])
        self.assertIn("n'est pas modifiable", result['steps'][0]['error'])


@tagged('post_install', '-at_install')
class TestAssistantTour(HttpCase):

    def test_assistant_tour(self):
        self.env['ailab.provider'].search([('kind', '!=', 'simulated')]).active = False
        open_request_fields(self.env)
        request = self.env['ailab.request'].create({'name': "Demande du tour"})
        self.start_tour("/odoo/ai-lab/%s" % request.id, 'ailab_assistant_tour', login='admin')
        self.assertEqual(request.state, 'done')
