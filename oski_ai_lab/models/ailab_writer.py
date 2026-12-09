from odoo import api, models
from odoo.exceptions import UserError
from odoo.tools import html2plaintext

MAX_MESSAGES = 5       # derniers échanges du fil donnés au modèle
MAX_CHARS = 1500       # par message : un fil long ne doit pas faire exploser la demande

SYSTEM_PROMPT = (
    "Tu rédiges des messages professionnels pour l'utilisateur d'un logiciel de gestion. "
    "Tu écris en français, sur un ton courtois et direct, sans formule creuse. "
    "Tu n'inventes ni date, ni montant, ni nom : si une information manque, tu laisses un blanc entre crochets. "
    "Tu réponds par le texte du message seul, sans titre ni commentaire."
)


class AilabWriter(models.AbstractModel):
    _name = 'ailab.writer'
    _description = "Rédaction assistée par l'IA"

    @api.model
    def draft_message(self, res_model, res_id, instruction):
        """Propose un texte pour le fil de discussion d'un document.

        Appelée par le bouton du compositeur. Tout ce qui part vers le modèle
        est lu ici avec les droits de l'utilisateur : pas de sudo.
        """
        instruction = (instruction or '').strip()
        if not instruction:
            raise UserError(self.env._("Dites en une phrase ce que le message doit dire."))
        if res_model not in self.env or not issubclass(
                self.env.registry[res_model], self.env.registry['mail.thread']):
            raise UserError(self.env._("Ce document n'a pas de fil de discussion."))
        record = self.env[res_model].browse(res_id).exists()
        record.check_access('read')
        answer = self.env['ailab.provider']._get_default().with_context(ailab_origin='writer')._chat([
            {'role': 'system', 'content': SYSTEM_PROMPT},
            {'role': 'user', 'content': self._draft_context(record, instruction)},
        ])
        return {'text': answer['content'].strip()}

    @api.model
    def _draft_context(self, record, instruction):
        lines = ["Document : %s (%s)" % (record.display_name, record._description)]
        # Les notes internes restent dans la base : seuls les messages échangés avec le client partent.
        messages = record.message_ids.filtered(
            lambda m: m.message_type in ('comment', 'email') and m.body
            and not m.subtype_id.internal)[:MAX_MESSAGES]
        if messages:
            lines.append("Derniers échanges, du plus ancien au plus récent :")
            for message in messages.sorted('id'):
                lines.append("- %s : %s" % (
                    message.author_id.name or message.email_from or "?",
                    html2plaintext(message.body)[:MAX_CHARS]))
        lines.append("Consigne : %s" % instruction)
        return "\n".join(lines)
