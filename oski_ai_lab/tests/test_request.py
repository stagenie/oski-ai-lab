from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, new_test_user


class TestRequest(TransactionCase):

    def test_employee_works_on_requests_portal_does_not(self):
        employee = new_test_user(self.env, login='ailab_req_employee', groups='base.group_user')
        portal = new_test_user(self.env, login='ailab_req_portal', groups='base.group_portal')
        request = self.env['ailab.request'].with_user(employee).create({'name': "Essai"})
        request.action_done()
        self.assertEqual(request.state, 'done')
        with self.assertRaises(AccessError):
            request.with_user(portal).read(['name'])
