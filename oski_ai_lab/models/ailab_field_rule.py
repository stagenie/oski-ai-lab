import logging

from odoo import api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

SOURCE_TYPES = ('char', 'text', 'selection', 'many2one', 'date', 'integer', 'float')
MAX_CHARS = 2000      # par champ source envoyé au modèle
CHAR_LIMIT = 200      # longueur gardée pour un champ Char rempli

SYSTEM_PROMPT = (
    "Tu remplis un champ d'une fiche de gestion à partir des autres champs de cette fiche. "
    "Tu t'appuies seulement sur ce qui est écrit dans la fiche. "
    "Tu réponds par la valeur du champ seule, sans guillemets, sans phrase d'introduction."
)


class AilabFieldRule(models.Model):
    _name = 'ailab.field.rule'
    _description = "Champ rempli par l'IA"
    _order = 'model_id, id'

    name = fields.Char("Nom", required=True)
    active = fields.Boolean(default=True)
    model_id = fields.Many2one('ir.model', string="Modèle", required=True, ondelete='cascade')
    model_name = fields.Char(related='model_id.model', store=True, string="Nom technique du modèle")
    field_id = fields.Many2one(
        'ir.model.fields', string="Champ à remplir", required=True, ondelete='cascade',
        domain="[('model_id', '=', model_id), ('store', '=', True), ('ttype', 'in', ('char', 'text', 'selection'))]")
    source_field_ids = fields.Many2many(
        'ir.model.fields', string="Champs donnés au modèle",
        domain="[('model_id', '=', model_id), ('ttype', 'in', %s)]" % (SOURCE_TYPES,),
        help="Seuls ces champs partent chez le fournisseur d'IA.")
    prompt = fields.Text("Consigne", required=True)

    _field_unique = models.Constraint('UNIQUE(field_id)', "Ce champ a déjà une consigne.")

    # ------------------------------------------------------------------
    # De la fiche à la valeur
    # ------------------------------------------------------------------

    def _build_messages(self, record):
        self.ensure_one()
        lines = []
        for source in self.source_field_ids:
            field = record._fields[source.name]
            value = record[source.name]
            if field.type == 'many2one':
                value = value.display_name
            elif field.type == 'selection':
                value = dict(field._description_selection(record.env)).get(value)
            if value:
                lines.append("%s : %s" % (field._description_string(record.env), str(value)[:MAX_CHARS]))
        if not lines:
            return None
        instruction = self.prompt
        target = record._fields[self.field_id.name]
        if target.type == 'selection':
            choices = ", ".join(key for key, _label in target._description_selection(record.env))
            instruction += "\nRéponds par une seule de ces valeurs, écrite telle quelle : %s." % choices
        return [
            {'role': 'system', 'content': SYSTEM_PROMPT},
            {'role': 'user', 'content': "Fiche :\n%s\n\nConsigne : %s" % ("\n".join(lines), instruction)},
        ]

    def _parse_answer(self, record, text):
        """Ramène la réponse du modèle à une valeur que le champ accepte, ou False."""
        self.ensure_one()
        text = (text or '').strip().strip('"«»').strip()
        target = record._fields[self.field_id.name]
        if target.type == 'selection':
            wanted = text.lower().rstrip('.')
            for key, label in target._description_selection(record.env):
                if wanted in (key.lower(), label.lower()):
                    return key
            return False
        if target.type == 'char':
            return " ".join(text.split())[:CHAR_LIMIT]
        return text

    def _generate(self, record):
        """La valeur proposée pour `record`, ou False s'il n'y a rien à dire."""
        self.ensure_one()
        messages = self._build_messages(record)
        if not messages:
            return False
        provider = self.env['ailab.provider']._get_default()
        if 'ailab_origin' not in self.env.context:
            provider = provider.with_context(ailab_origin='field')
        answer = provider._chat(messages)
        return self._parse_answer(record, answer['content'])

    # ------------------------------------------------------------------
    # Entrée 1 : le bouton à côté du champ
    # ------------------------------------------------------------------

    @api.model
    def propose(self, res_model, res_id, field_name):
        """Appelée par le widget. Rend une proposition, n'écrit rien."""
        rule = self.sudo().search([('model_name', '=', res_model), ('field_id.name', '=', field_name)], limit=1)
        if not rule:
            raise UserError(self.env._("Aucune consigne n'est réglée pour ce champ."))
        record = self.env[res_model].browse(res_id).exists()
        record.check_access('write')
        # Deux jeux d'enregistrements, deux régimes : `rule` est de la configuration, lue en sudo ;
        # `record` vient de self.env, il est lu avec les droits de l'utilisateur.
        return {'value': rule._generate(record)}

    # ------------------------------------------------------------------
    # Entrée 2 : l'action planifiée
    # ------------------------------------------------------------------

    @api.model
    def _cron_fill(self, limit=20):
        """Remplit les champs encore vides, `limit` fiches par règle et par passage."""
        for rule in self.search([]):
            field_name = rule.field_id.name
            records = self.env[rule.model_name].search([(field_name, '=', False)], limit=limit)
            done = 0
            for record in records:
                try:
                    value = rule._generate(record)
                except UserError as error:
                    _logger.warning("ailab: règle %s arrêtée : %s", rule.name, error)
                    break
                if value:
                    record[field_name] = value
                    done += 1
            _logger.info("ailab: règle %s, %s fiche(s) remplie(s) sur %s", rule.name, done, len(records))
