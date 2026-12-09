{
    'name': 'OSki AI Lab',
    'version': '20.0.1.10.0',
    'category': 'Productivity',
    'summary': "Module compagnon du livre « L'IA à l'intérieur, côté code »",
    'description': """
Module fil rouge du livre OdooSkills « L'IA à l'intérieur, côté code » (Odoo 20 Community).
Construit chapitre par chapitre : fournisseur d'IA, bouton de rédaction, champ rempli par l'IA,
action serveur, outils, assistant, serveur MCP minimal. Un fournisseur simulé permet de tout
tester sans clé d'API ni réseau.
    """,
    'author': 'OdooSkills',
    'website': 'https://odooskills.com',
    'license': 'LGPL-3',
    'depends': ['web', 'mail', 'base_automation'],
    'data': [
        'security/ir.access.csv',
        'views/ailab_request_views.xml',
        'views/ailab_provider_views.xml',
        'views/ailab_field_rule_views.xml',
        'views/ir_actions_server_views.xml',
        'views/ailab_exposed_model_views.xml',
        'views/ailab_call_views.xml',
        'data/ailab_provider_data.xml',
        'data/ailab_field_rule_data.xml',
        'data/ailab_exposed_model_data.xml',
        'data/ailab_config_data.xml',
    ],
    'demo': [
        'demo/ailab_request_demo.xml',
        'demo/ailab_automation_demo.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'oski_ai_lab/static/src/**/*',
        ],
        'web.assets_tests': [
            'oski_ai_lab/static/tests/tours/**/*',
        ],
    },
    'installable': True,
    'application': True,
}
