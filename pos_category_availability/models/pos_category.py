# -*- coding: utf-8 -*-
from collections.abc import Iterable

from odoo import api, fields, models


class PosCategory(models.Model):
    _inherit = "pos.category"

    # Champ calculé NON stocké : il reflète l'état réel lu sur pos.config
    # (limit_categories / iface_available_categ_ids). L'écrire passe par
    # pos.config._set_categories_availability(), qui applique les règles
    # parents/enfants. Il n'y a donc qu'une seule source de vérité.
    available_in_pos_ids = fields.Many2many(
        "pos.config",
        string="Disponible dans les Points de Vente",
        compute="_compute_available_in_pos_ids",
        inverse="_inverse_available_in_pos_ids",
        search="_search_available_in_pos_ids",
        compute_sudo=True,
        help="Points de vente dans lesquels cette catégorie (et ses produits) "
             "apparaît. Décocher une catégorie la retire aussi de ses "
             "sous-catégories ; cocher une catégorie coche aussi ses parents "
             "et ses sous-catégories.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        # Le champ calculé a pu être mis en cache à vide pendant la création
        records.invalidate_recordset(["available_in_pos_ids"])
        return records

    # ------------------------------------------------------------------
    # Hiérarchie
    # ------------------------------------------------------------------
    def _pca_get_ancestors(self):
        ancestors = self.browse()
        for cat in self:
            parent = cat.parent_id
            while parent and parent not in ancestors:
                ancestors |= parent
                parent = parent.parent_id
        return ancestors

    def _pca_get_descendants(self):
        descendants = self.browse()
        children = self.search([("parent_id", "in", self.ids)])
        while children:
            children -= descendants
            descendants |= children
            children = self.search([("parent_id", "in", children.ids)])
        return descendants

    def _pca_tree_order(self):
        """[(catégorie, profondeur)] en parcours d'arbre (sequence, nom)."""
        by_parent = {}
        for cat in self.sorted(lambda c: (c.sequence, c.name or "", c.id)):
            parent = cat.parent_id if cat.parent_id in self else self.browse()
            by_parent.setdefault(parent.id, []).append(cat)
        result = []

        def walk(parent_id, depth):
            for cat in by_parent.get(parent_id, []):
                result.append((cat, depth))
                walk(cat.id, depth + 1)

        walk(False, 0)
        return result

    # ------------------------------------------------------------------
    # Champ calculé
    # ------------------------------------------------------------------
    def _pca_effective_map(self):
        """{pos.config: catégories visibles} pour les POS des sociétés actives."""
        configs = self.env["pos.config"]._pca_configs()
        all_categories = self.env["pos.category"].sudo().search([])
        return {c: c._pca_effective_categories(all_categories) for c in configs}

    def _compute_available_in_pos_ids(self):
        effective = self._pca_effective_map()
        for cat in self:
            cat.available_in_pos_ids = self.env["pos.config"].browse(
                [c.id for c, cats in effective.items() if cat.id in cats.ids])

    def _inverse_available_in_pos_ids(self):
        PosConfig = self.env["pos.config"]
        PosConfig._pca_check_access()
        effective = self._pca_effective_map()
        for cat in self:
            before = PosConfig.browse(
                [c.id for c, cats in effective.items() if cat.id in cats.ids])
            after = cat.available_in_pos_ids
            added, removed = after - before, before - after
            if added:
                added.sudo()._set_categories_availability(cat.sudo(), True)
            if removed:
                removed.sudo()._set_categories_availability(cat.sudo(), False)
            if added or removed:
                effective = self._pca_effective_map()  # la cascade a pu changer l'état

    def _search_available_in_pos_ids(self, operator, value):
        if operator not in ("in", "=", "not in", "!="):
            return []
        # Odoo 19 passe un OrderedSet, Odoo 17/18 une liste ou un entier
        ids = list(value) if isinstance(value, Iterable) and not isinstance(value, str) else [value]
        configs = self.env["pos.config"].sudo().browse([i for i in ids if i]).exists()
        all_categories = self.sudo().search([])
        categ_ids = set()
        for config in configs:
            categ_ids.update(config._pca_effective_categories(all_categories).ids)
        positive = operator in ("in", "=")
        return [("id", "in" if positive else "not in", list(categ_ids))]
