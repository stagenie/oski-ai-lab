import json
from urllib.parse import urlsplit

from odoo import http
from odoo.http import request


class AilabMcpController(http.Controller):

    # auth='bearer' : une clé d'API Odoo de portée « MCP » dans l'en-tête Authorization identifie
    # l'utilisateur, et tout ce que font les outils passe par ses droits. csrf=False : un client MCP n'a pas de jeton CSRF à présenter ;
    # la route exige donc l'en-tête Authorization, qu'un navigateur n'ajoute jamais de lui-même.
    @http.route('/ailab/mcp', type='http', auth='bearer', bearer_scope='ailab_mcp', methods=['POST'],
                csrf=False, readonly=True)
    def mcp(self):
        httprequest = request.httprequest
        if not httprequest.headers.get('Authorization'):
            return request.make_json_response({'error': "Clé d'API attendue."}, status=401)
        origin = httprequest.headers.get('Origin')
        if origin and urlsplit(origin).netloc != httprequest.host:
            return request.make_json_response({'error': "Origine refusée."}, status=403)
        try:
            message = json.loads(httprequest.get_data(as_text=True))
        except ValueError:
            message = None
        status, body = request.env['ailab.mcp']._handle(message, httprequest.headers)
        if body is None:
            return request.make_response('', status=status)
        return request.make_json_response(body, status=status)
