from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, new_test_user


class TestCallLog(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['ailab.provider'].search([('kind', '!=', 'simulated')]).active = False
        cls.env['base.automation'].search([('model_id.model', '=', 'ailab.request')]).active = False
        cls.employee = new_test_user(cls.env, login='ailab_log_employee', groups='base.group_user')
        cls.other = new_test_user(cls.env, login='ailab_log_other', groups='base.group_user')
        cls.request = cls.env['ailab.request'].create({'name': "Tiroir bloqué", 'description': "Serrure cassée."})
        cls.Call = cls.env['ailab.call']
        cls.Call.search([]).unlink()

    def _age(self, calls, days):
        # create_date est posé par l'ORM et ne s'écrit pas : pour vieillir une ligne, on passe par SQL.
        calls.flush_recordset()
        self.env.cr.execute("UPDATE ailab_call SET create_date = create_date - %s * interval '1 day' WHERE id IN %s",
                            (days, tuple(calls.ids)))
        calls.invalidate_recordset()

    def _set_quota(self, value):
        self.env['ir.config_parameter'].set_int('oski_ai_lab.daily_quota', value)

    def test_each_entry_point_is_logged_with_its_origin(self):
        self.env['ailab.writer'].with_user(self.employee).draft_message('ailab.request', self.request.id, "Réponds.")
        self.env['ailab.field.rule'].with_user(self.employee).propose('ailab.request', self.request.id, 'summary')
        self.env['ailab.agent'].with_user(self.employee).ask("Bonjour")
        calls = self.Call.search([], order='id')
        self.assertEqual(calls.mapped('origin'), ['writer', 'field', 'assistant'])
        self.assertEqual(calls.user_id, self.employee)
        self.assertTrue(all(call.tokens_in > 0 for call in calls))

    def test_the_log_holds_no_text(self):
        text_fields = [name for name, field in self.Call._fields.items() if field.type in ('char', 'text', 'html')]
        self.assertEqual(text_fields, ['display_name'])

    def test_quota_is_per_user_and_per_day(self):
        self._set_quota(2)
        agent = self.env['ailab.agent'].with_user(self.employee)
        agent.ask("Un")
        agent.ask("Deux")
        with self.assertRaises(UserError):
            agent.ask("Trois")
        self.env['ailab.agent'].with_user(self.other).ask("Un")      # le plafond est par utilisateur
        self._age(self.Call.search([('user_id', '=', self.employee.id)]), 1)
        agent.ask("Le lendemain")

    def test_zero_means_no_quota_and_superuser_is_not_counted(self):
        self._set_quota(1)
        self.env['ailab.field.rule']._cron_fill()
        self.env['ailab.field.rule']._cron_fill()       # l'action planifiée tourne en superutilisateur
        self._set_quota(0)
        agent = self.env['ailab.agent'].with_user(self.employee)
        agent.ask("Un")
        agent.ask("Deux")

    def test_users_cannot_read_or_forge_the_log(self):
        self.env['ailab.agent'].with_user(self.employee).ask("Bonjour")
        with self.assertRaises(AccessError):
            self.Call.with_user(self.employee).search([])
        with self.assertRaises(AccessError):
            self.Call.with_user(self.employee).create({'user_id': self.other.id})

    def test_old_lines_are_removed(self):
        old, recent = self.Call.create([{'user_id': self.employee.id}, {'user_id': self.employee.id}])
        self._age(old, 91)
        self.Call._gc_calls()
        self.assertFalse(old.exists())
        self.assertTrue(recent.exists())
