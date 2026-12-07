# -*- coding: utf-8 -*-
{
    "name": "POS - Disponibilité des catégories",
    "summary": "Matrice catégories x points de vente pour activer/désactiver "
               "les catégories POS en un clic.",
    "description": """
Gère depuis un écran unique la disponibilité des catégories POS dans
chaque point de vente. Le module pilote le filtrage natif d'Odoo
(restriction des catégories sur le point de vente) : aucun patch du
frontend POS n'est nécessaire.
""",
    # Version volontairement sans préfixe de série : Odoo la complète
    # automatiquement (18.0.1.0.0 ou 19.0.1.0.0).
    "version": "1.0.0",
    "category": "Sales/Point of Sale",
    "license": "LGPL-3",
    "author": "Magic Parc",
    "depends": ["point_of_sale"],
    "data": [
        "security/security.xml",
        "security/ir.model.access.csv",
        "views/pos_category_views.xml",
        "views/menus.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "pos_category_availability/static/src/matrix/*",
        ],
    },
    "installable": True,
    "application": False,
}
