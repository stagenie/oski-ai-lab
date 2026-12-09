from datetime import timedelta

from odoo import api, fields, models

RETENTION_DAYS = 90


class AilabCall(models.Model):
    """Une ligne par appel à un fournisseur d'IA : qui, d'où, combien. Pas le texte échangé."""
    _name = 'ailab.call'
    _description = "Appel à l'IA"
    _order = 'id desc'

    user_id = fields.Many2one('res.users', string="Utilisateur", required=True, index=True, ondelete='cascade')
    provider_id = fields.Many2one('ailab.provider', string="Fournisseur", ondelete='set null')
    origin = fields.Selection([
        ('writer', "Rédaction d'un message"),
        ('field', "Champ rempli"),
        ('action', "Action serveur"),
        ('assistant', "Assistant"),
        ('test', "Bouton Tester"),
        ('other', "Autre"),
    ], string="Origine", required=True, default='other')
    tokens_in = fields.Integer("Jetons envoyés")
    tokens_out = fields.Integer("Jetons reçus")
    duration = fields.Float("Durée (s)", digits=(8, 2))

    _create_date_idx = models.Index("(create_date)")

    @api.autovacuum
    def _gc_calls(self):
        limit = fields.Datetime.now() - timedelta(days=RETENTION_DAYS)
        self.search([('create_date', '<', limit)]).unlink()
