import logging

from odoo import fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class IrActionsServer(models.Model):
    _inherit = 'ir.actions.server'

    state = fields.Selection(
        selection_add=[('ailab', "Remplir un champ avec l'IA")],
        ondelete={'ailab': 'cascade'})
    ailab_rule_id = fields.Many2one(
        'ailab.field.rule', string="Champ rempli par l'IA",
        domain="[('model_id', '=', model_id)]", ondelete='restrict')

    def _get_warning_messages(self):
        warnings = super()._get_warning_messages()
        if self.state == 'ailab' and self.ailab_rule_id and self.ailab_rule_id.model_id != self.model_id:
            warnings.append(self.env._("La consigne choisie porte sur un autre modèle que l'action."))
        return warnings

    def _warning_depends(self):
        return super()._warning_depends() + ['state', 'ailab_rule_id', 'model_id']

    def _run_action_ailab(self, eval_context=None):
        """Appelée une fois par enregistrement par ir.actions.server._run()."""
        record = (eval_context or {}).get('record')
        rule = self.ailab_rule_id
        if not record or not rule:
            return False
        try:
            value = rule.with_context(ailab_origin='action')._generate(record)
        except UserError as error:
            # Une panne du fournisseur ne doit pas empêcher d'enregistrer la fiche qui a déclenché l'action :
            # le champ reste vide, l'action planifiée du chapitre 4 repassera.
            _logger.warning("ailab: action « %s » sans effet sur %s : %s", self.name, record, error)
            return False
        if value:
            record[rule.field_id.name] = value
        return False
