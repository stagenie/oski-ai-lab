from odoo import fields, models

READABLE_TYPES = ('char', 'text', 'selection', 'many2one', 'date', 'datetime', 'integer', 'float', 'boolean', 'monetary')


class AilabExposedModel(models.Model):
    _name = 'ailab.exposed.model'
    _description = "Modèle ouvert à l'IA"
    _order = 'model_name'

    model_id = fields.Many2one('ir.model', string="Modèle", required=True, ondelete='cascade')
    model_name = fields.Char(related='model_id.model', store=True, string="Nom technique")
    field_ids = fields.Many2many(
        'ir.model.fields', string="Champs lisibles", required=True,
        domain="[('model_id', '=', model_id), ('store', '=', True), ('ttype', 'in', %s)]" % (READABLE_TYPES,))
    write_field_ids = fields.Many2many(
        'ir.model.fields', 'ailab_exposed_model_write_field_rel', string="Champs modifiables",
        domain="[('model_id', '=', model_id), ('store', '=', True), ('readonly', '=', False), "
               "('ttype', 'in', ('char', 'text', 'selection'))]",
        help="L'IA peut proposer de modifier ces champs ; rien n'est écrit sans confirmation de l'utilisateur.")
    active = fields.Boolean(default=True)

    _model_unique = models.Constraint('UNIQUE(model_id)', "Ce modèle est déjà ouvert à l'IA.")
