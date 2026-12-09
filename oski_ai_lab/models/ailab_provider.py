import logging

import requests

from odoo import api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class AilabProvider(models.Model):
    _name = 'ailab.provider'
    _description = "Fournisseur d'IA"
    _order = 'sequence, id'

    name = fields.Char("Nom", required=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    kind = fields.Selection(
        [('simulated', "Simulé (tests, sans réseau)"),
         ('openai', "API compatible OpenAI")],
        string="Type", required=True, default='simulated')
    base_url = fields.Char(
        "Adresse de l'API",
        help="Adresse de base, sans « /chat/completions ». "
             "Modèle local Ollama : http://127.0.0.1:11434/v1")
    api_key = fields.Char("Clé d'API", groups='base.group_system')
    model = fields.Char("Modèle", help="Nom du modèle chez le fournisseur, par exemple qwen2.5:3b.")
    timeout = fields.Integer("Délai maximal (s)", default=60)

    _timeout_positive = models.Constraint(
        'CHECK(timeout > 0)', "Le délai maximal doit être supérieur à zéro.")

    @api.model
    def _get_default(self):
        """Le fournisseur actif de plus petite séquence.

        Lu en sudo : c'est de la configuration, pas une donnée métier, et
        l'utilisateur qui demande un texte n'a pas à pouvoir lire la clé.
        """
        provider = self.sudo().search([], limit=1)
        if not provider:
            raise UserError(self.env._("Aucun fournisseur d'IA n'est configuré."))
        return provider

    def _chat(self, messages):
        """Envoie une conversation, rend le texte de la réponse.

        :param list messages: [{'role': 'system'|'user'|'assistant', 'content': str}, ...]
        :return: {'content': str, 'tokens_in': int, 'tokens_out': int}
        """
        self.ensure_one()
        return getattr(self, f'_chat_{self.kind}')(messages)

    def _chat_simulated(self, messages):
        """Réponse fixe, calculée sans réseau : c'est elle que les tests appellent."""
        last = next((m['content'] for m in reversed(messages) if m['role'] == 'user'), '')
        content = "Réponse simulée à : %s" % last[:200]
        return {
            'content': content,
            'tokens_in': sum(len(m['content'].split()) for m in messages),
            'tokens_out': len(content.split()),
        }

    def _chat_openai(self, messages):
        """POST <base_url>/chat/completions, le format que parlent la plupart des fournisseurs."""
        if not self.base_url or not self.model:
            raise UserError(self.env._("Le fournisseur « %s » n'a pas d'adresse ou pas de modèle.", self.name))
        headers = {'Content-Type': 'application/json'}
        if self.api_key:
            headers['Authorization'] = 'Bearer %s' % self.api_key
        try:
            response = requests.post(
                self.base_url.rstrip('/') + '/chat/completions',
                json={'model': self.model, 'messages': messages},
                headers=headers, timeout=self.timeout)
            response.raise_for_status()
            data = response.json()
            content = data['choices'][0]['message']['content']
        except requests.exceptions.Timeout:
            raise UserError(self.env._("Le fournisseur d'IA n'a pas répondu en %s secondes.", self.timeout))
        except requests.exceptions.RequestException as error:
            # Le détail va au journal du serveur : il peut contenir l'adresse et un extrait de la demande.
            _logger.warning("ailab: appel au fournisseur %s en échec : %s", self.name, error)
            raise UserError(self.env._("Le fournisseur d'IA est injoignable ou a refusé la demande."))
        except (ValueError, KeyError, IndexError, TypeError):
            raise UserError(self.env._("La réponse du fournisseur d'IA n'a pas la forme attendue."))
        usage = data.get('usage') or {}
        return {
            'content': content or '',
            'tokens_in': usage.get('prompt_tokens', 0),
            'tokens_out': usage.get('completion_tokens', 0),
        }

    def action_test(self):
        """Bouton « Tester » de la fiche : une question, la réponse en notification."""
        self.ensure_one()
        answer = self._chat([{'role': 'user', 'content': "Réponds par un seul mot : prêt."}])
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'type': 'success',
                'title': self.env._("Le fournisseur répond"),
                'message': answer['content'][:300],
            },
        }
