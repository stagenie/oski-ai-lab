from odoo import fields, models


class ResUsersApikeysDescription(models.TransientModel):
    _inherit = 'res.users.apikeys.description'

    # Une portée à soi : une clé « MCP » n'ouvre que /ailab/mcp, et une clé « RPC » ne l'ouvre pas.
    scope = fields.Selection(selection_add=[('ailab_mcp', "MCP (AI Lab)")], ondelete={'ailab_mcp': 'cascade'})
