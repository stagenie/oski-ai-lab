from odoo import fields, models


class AilabRequest(models.Model):
    _name = 'ailab.request'
    _description = "Demande client"
    _inherit = ['mail.thread']
    _order = 'id desc'

    name = fields.Char("Objet", required=True, tracking=True)
    partner_id = fields.Many2one('res.partner', string="Client", tracking=True)
    user_id = fields.Many2one('res.users', string="Responsable", default=lambda self: self.env.user, tracking=True)
    description = fields.Text("Demande")
    summary = fields.Char("Résumé")
    category = fields.Selection(
        [('question', "Question"),
         ('incident', "Incident"),
         ('quote', "Demande de devis"),
         ('other', "Autre")],
        string="Catégorie", tracking=True)
    state = fields.Selection(
        [('new', "Nouvelle"), ('done', "Traitée")],
        string="État", default='new', required=True, tracking=True)

    def action_done(self):
        self.state = 'done'
