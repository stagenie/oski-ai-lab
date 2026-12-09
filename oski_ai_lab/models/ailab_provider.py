import json
import logging
import time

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

        Cherché en sudo : c'est de la configuration, pas une donnée métier. Mais rendu dans
        l'environnement de l'appelant : le sudo ne sort pas de cette méthode, et `_chat` sait
        encore qui demande (un utilisateur, ou le superutilisateur d'une action planifiée).
        """
        provider = self.sudo().search([], limit=1)
        if not provider:
            raise UserError(self.env._("Aucun fournisseur d'IA n'est configuré."))
        return self.browse(provider.id)

    def _chat(self, messages, tools=None):
        """Envoie une conversation, rend la réponse du modèle.

        :param list messages: la conversation, au format « chat completions » :
            [{'role': 'system'|'user'|'assistant'|'tool', 'content': str, ...}, ...]
        :param list tools: les outils que le modèle peut demander (chapitre 6), ou None
        :return: {'content': str, 'tool_calls': [{'id', 'name', 'arguments'}], 'tokens_in': int, 'tokens_out': int}
        """
        self.ensure_one()
        self._check_quota()
        start = time.monotonic()
        # L'adresse, le modèle et la clé se lisent en sudo, ici et seulement ici :
        # l'utilisateur qui demande un texte n'a pas à pouvoir lire la clé.
        config = self.sudo()
        answer = getattr(config, f'_chat_{config.kind}')(messages, tools=tools)
        self._log_call(answer, time.monotonic() - start)
        return answer

    # ------------------------------------------------------------------
    # Quota et journal (chapitre 9)
    # ------------------------------------------------------------------

    def _check_quota(self):
        """Nombre d'appels par utilisateur et par jour. Le superutilisateur (actions planifiées) n'est
        pas compté : ses traitements sont bornés autrement, par leur propre `limit`."""
        if self.env.su:
            return
        quota = self.env['ir.config_parameter'].sudo().get_int('oski_ai_lab.daily_quota', 200)
        if not quota:
            return      # 0 : pas de plafond
        today = fields.Datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        used = self.env['ailab.call'].sudo().search_count(
            [('user_id', '=', self.env.uid), ('create_date', '>=', today)])
        if used >= quota:
            raise UserError(self.env._("Vous avez atteint le plafond de %s appels à l'IA pour aujourd'hui.", quota))

    def _log_call(self, answer, duration):
        # sudo() : l'utilisateur n'a aucun droit sur le journal, ni pour le lire ni pour le réécrire.
        self.env['ailab.call'].sudo().create({
            'user_id': self.env.uid,
            'provider_id': self.id,
            'origin': self.env.context.get('ailab_origin', 'other'),
            'tokens_in': answer.get('tokens_in', 0),
            'tokens_out': answer.get('tokens_out', 0),
            'duration': duration,
        })

    def _chat_simulated(self, messages, tools=None):
        """Réponse fixe, calculée sans réseau : c'est elle que les tests appellent.

        Avec des outils, un message « outil:<nom> <arguments JSON> » fait demander cet outil,
        et le résultat de l'outil est répété tel quel : de quoi tester la boucle sans modèle.
        """
        last = messages[-1]
        text = last.get('content') or ''
        tool_calls = []
        if last['role'] == 'tool':
            content = "Résultat : %s" % text[:500]
        elif tools and text.startswith('outil:'):
            name, _sep, arguments = text[len('outil:'):].partition(' ')
            tool_calls = [{'id': 'simule-1', 'name': name, 'arguments': json.loads(arguments or '{}')}]
            content = ''
        else:
            content = "Réponse simulée à : %s" % text[:200]
        return {
            'content': content,
            'tool_calls': tool_calls,
            'tokens_in': sum(len((m.get('content') or '').split()) for m in messages),
            'tokens_out': len(content.split()),
        }

    def _chat_openai(self, messages, tools=None):
        """POST <base_url>/chat/completions, le format que parlent la plupart des fournisseurs."""
        if not self.base_url or not self.model:
            raise UserError(self.env._("Le fournisseur « %s » n'a pas d'adresse ou pas de modèle.", self.name))
        headers = {'Content-Type': 'application/json'}
        if self.api_key:
            headers['Authorization'] = 'Bearer %s' % self.api_key
        payload = {'model': self.model, 'messages': messages}
        if tools:
            payload['tools'] = [{'type': 'function', 'function': tool} for tool in tools]
        try:
            response = requests.post(
                self.base_url.rstrip('/') + '/chat/completions',
                json=payload, headers=headers, timeout=self.timeout)
            response.raise_for_status()
            data = response.json()
            message = data['choices'][0]['message']
            tool_calls = [{
                'id': call.get('id') or 'appel-%s' % index,
                'name': call['function']['name'],
                'arguments': self._parse_arguments(call['function'].get('arguments')),
            } for index, call in enumerate(message.get('tool_calls') or [])]
        except requests.exceptions.Timeout:
            raise UserError(self.env._("Le fournisseur d'IA n'a pas répondu en %s secondes.", self.timeout))
        except requests.exceptions.RequestException as error:
            # Le détail va au journal du serveur : il peut contenir l'adresse et un extrait de la demande.
            _logger.warning("ailab: appel au fournisseur %s en échec : %s", self.name, error)
            raise UserError(self.env._("Le fournisseur d'IA est injoignable ou a refusé la demande."))
        except (ValueError, KeyError, IndexError, TypeError, AttributeError):
            raise UserError(self.env._("La réponse du fournisseur d'IA n'a pas la forme attendue."))
        usage = data.get('usage') or {}
        return {
            'content': message.get('content') or '',
            'tool_calls': tool_calls,
            'tokens_in': usage.get('prompt_tokens', 0),
            'tokens_out': usage.get('completion_tokens', 0),
        }

    @api.model
    def _parse_arguments(self, arguments):
        """Les arguments d'un appel d'outil arrivent en texte JSON ; un modèle peut l'écrire mal."""
        if isinstance(arguments, dict):
            return arguments
        try:
            parsed = json.loads(arguments or '{}')
        except ValueError:
            return {}
        return parsed if isinstance(parsed, dict) else {}

    def action_test(self):
        """Bouton « Tester » de la fiche : une question, la réponse en notification."""
        self.ensure_one()
        answer = self.with_context(ailab_origin='test')._chat(
            [{'role': 'user', 'content': "Réponds par un seul mot : prêt."}])
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'type': 'success',
                'title': self.env._("Le fournisseur répond"),
                'message': answer['content'][:300],
            },
        }
