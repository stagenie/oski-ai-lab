from odoo import api, models
from odoo.exceptions import AccessError, UserError
from odoo.fields import Domain

MAX_LIMIT = 20


class AilabToolbox(models.AbstractModel):
    """Les outils que le modèle de langage peut demander.

    Trois garde-fous, dans cet ordre :
    1. la liste blanche : seuls les modèles et les champs de « Modèles ouverts à l'IA » existent pour l'IA ;
    2. les droits de l'utilisateur : chaque lecture passe par self.env, jamais par sudo() ;
    3. la taille : au plus MAX_LIMIT lignes par appel.
    """
    _name = 'ailab.toolbox'
    _description = "Outils de l'IA"

    # ------------------------------------------------------------------
    # Ce que le modèle voit : la description des outils
    # ------------------------------------------------------------------

    @api.model
    def _specs(self):
        model_param = {'type': 'string', 'description': "Nom technique du modèle, par exemple ailab.request"}
        filters_param = {
            'type': 'object',
            'description': "Filtres d'égalité, un par champ : {\"state\": \"new\"}. Vide pour tout prendre.",
        }
        return [{
            'name': 'describe_model',
            'description': "Donne les champs lisibles d'un modèle, leur type et leurs valeurs possibles. "
                           "À appeler avant de filtrer sur un champ.",
            'parameters': {'type': 'object', 'properties': {'model': model_param}, 'required': ['model']},
        }, {
            'name': 'count_records',
            'description': "Compte les enregistrements d'un modèle qui passent les filtres.",
            'parameters': {'type': 'object', 'properties': {'model': model_param, 'filters': filters_param},
                           'required': ['model']},
        }, {
            'name': 'search_records',
            'description': "Rend les enregistrements d'un modèle qui passent les filtres, %s au plus." % MAX_LIMIT,
            'parameters': {'type': 'object', 'properties': {
                'model': model_param, 'filters': filters_param,
                'limit': {'type': 'integer', 'description': "Nombre de lignes voulu"},
            }, 'required': ['model']},
        }]

    @api.model
    def _models_summary(self):
        """Une ligne par modèle ouvert, pour la consigne système."""
        exposed = self.env['ailab.exposed.model'].sudo().search([])
        return "\n".join("- %s : %s" % (line.model_name, line.model_id.name) for line in exposed)

    # ------------------------------------------------------------------
    # L'exécution d'un appel
    # ------------------------------------------------------------------

    @api.model
    def _call(self, name, arguments):
        """Exécute un outil pour l'utilisateur courant. Lève UserError ou AccessError."""
        if name not in {spec['name'] for spec in self._specs()}:
            raise UserError(self.env._("Outil inconnu : %s", name))
        if not isinstance(arguments, dict):
            raise UserError(self.env._("Les arguments de l'outil doivent être un objet."))
        return getattr(self, '_tool_' + name)(**arguments)

    @api.model
    def _exposed(self, model):
        """(Model de l'utilisateur, noms des champs lisibles) ou UserError."""
        line = self.env['ailab.exposed.model'].sudo().search([('model_name', '=', model)], limit=1)
        if not line or model not in self.env:
            # Même message que le modèle existe ou non : la liste blanche ne renseigne pas sur le reste de la base.
            raise UserError(self.env._("Le modèle %s n'est pas ouvert à l'IA.", model))
        Model = self.env[model]
        Model.check_access('read')
        names = []
        for name in line.field_ids.mapped('name'):
            try:
                Model.check_field_access(Model._fields[name], 'read')
            except AccessError:
                continue    # champ réservé à un groupe que l'utilisateur n'a pas : il n'existe pas pour l'IA
            names.append(name)
        return Model, names

    @api.model
    def _domain(self, Model, names, filters):
        domain = Domain.TRUE
        for name, value in (filters or {}).items():
            if name not in names:
                raise UserError(self.env._("Le champ %s n'est pas lisible.", name))
            field = Model._fields[name]
            if field.type == 'selection':
                value = self._selection_key(field, value)
            operator = 'ilike' if field.type in ('char', 'text', 'many2one') else '='
            domain &= Domain(name, operator, value)
        return domain

    @api.model
    def _selection_key(self, field, value):
        """Un modèle de langage filtre volontiers sur le libellé (« Incident ») plutôt que sur la clé
        (`incident`). Le libellé est accepté ; une valeur inconnue est une erreur qui donne les bonnes,
        pas un filtre qui ne trouve rien : zéro résultat serait pris pour une réponse."""
        selection = dict(field._description_selection(self.env))
        if value in selection:
            return value
        labels = {str(label).lower(): key for key, label in selection.items()}
        key = labels.get(str(value).strip().lower())
        if key is None:
            raise UserError(self.env._(
                "Valeur inconnue pour %(field)s : %(value)s. Valeurs possibles : %(values)s.",
                field=field.name, value=value, values=", ".join(selection)))
        return key

    @api.model
    def _tool_describe_model(self, model):
        Model, names = self._exposed(model)
        fields_info = []
        for name in names:
            field = Model._fields[name]
            info = {'name': name, 'label': field._description_string(self.env), 'type': field.type}
            if field.type == 'selection':
                info['values'] = dict(field._description_selection(self.env))
            fields_info.append(info)
        return {'model': model, 'fields': fields_info}

    @api.model
    def _tool_count_records(self, model, filters=None):
        Model, names = self._exposed(model)
        return {'count': Model.search_count(self._domain(Model, names, filters))}

    @api.model
    def _tool_search_records(self, model, filters=None, limit=10):
        Model, names = self._exposed(model)
        try:
            limit = max(1, min(int(limit), MAX_LIMIT))
        except (TypeError, ValueError):
            limit = 10
        records = Model.search(self._domain(Model, names, filters), limit=limit)
        rows = []
        for record in records:
            row = {'id': record.id}
            for name in names:
                value = record[name]
                if Model._fields[name].type == 'many2one':
                    value = value.display_name or False
                elif Model._fields[name].type in ('date', 'datetime'):
                    value = value and str(value)
                row[name] = value
            rows.append(row)
        return {'records': rows}
