# -*- coding: utf-8 -*-
"""Logique centrale de disponibilité des catégories par point de vente.

Principe
--------
Le module ne crée AUCUN stockage propre. Il pilote les deux champs natifs
de ``pos.config`` que le POS utilise déjà pour filtrer ce qu'il charge :

* ``limit_categories``           (case « Restreindre les catégories »)
* ``iface_available_categ_ids``  (liste des catégories autorisées)

Côté serveur, Odoo ne charge dans la session POS que ces catégories et
les produits dont au moins une catégorie POS (``pos_categ_ids``) en fait
partie. Le frontend n'a donc pas besoin d'être modifié.

Règles parents / enfants (appliquées à chaque modification)
-----------------------------------------------------------
* cocher une catégorie coche aussi tous ses parents et tous ses enfants ;
* décocher une catégorie décoche aussi tous ses enfants.
=> Une catégorie cochée a toujours tous ses parents cochés : un enfant ne
   peut jamais apparaître sous un parent masqué.

Point de vente « non restreint »
--------------------------------
Tant qu'un POS n'est pas restreint, il affiche tout : toutes ses cases
apparaissent cochées. Au premier décochage, le module coche explicitement
toutes les autres catégories puis active la restriction. On évite ainsi
le piège natif où cocher UNE catégorie masque brutalement toutes les autres.
"""

from odoo import _, api, fields, models, release
from odoo.exceptions import AccessError, UserError

# Odoo 19 : limit_categories=True avec une liste vide => le POS n'affiche RIEN.
# Odoo 17/18 : même configuration => le POS affiche TOUT.
_EMPTY_LIST_SHOWS_NOTHING = release.version_info[0] >= 19

MANAGER_GROUPS = (
    "point_of_sale.group_pos_manager",
    "pos_category_availability.group_pos_category_availability",
)


class PosConfig(models.Model):
    _inherit = "pos.config"

    # ------------------------------------------------------------------
    # Cohérence du cache : pos.category.available_in_pos_ids est calculé à
    # partir de ces deux champs ; on l'invalide dès qu'ils changent.
    # ------------------------------------------------------------------
    _PCA_FIELDS = ("limit_categories", "iface_available_categ_ids", "active", "company_id")

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        self.env["pos.category"].invalidate_model(["available_in_pos_ids"])
        return records

    def write(self, vals):
        res = super().write(vals)
        if any(f in vals for f in self._PCA_FIELDS):
            self.env["pos.category"].invalidate_model(["available_in_pos_ids"])
        return res

    # ------------------------------------------------------------------
    # Lecture de l'état effectif
    # ------------------------------------------------------------------
    def _pca_is_restricted(self):
        """True si le POS filtre réellement ses catégories."""
        self.ensure_one()
        if not self.limit_categories:
            return False
        return bool(self.iface_available_categ_ids) or _EMPTY_LIST_SHOWS_NOTHING

    def _pca_effective_categories(self, all_categories=None):
        """Catégories réellement visibles dans ce POS."""
        self.ensure_one()
        if all_categories is None:
            all_categories = self.env["pos.category"].search([])
        if self._pca_is_restricted():
            return self.iface_available_categ_ids
        return all_categories

    def _pca_has_open_session(self):
        self.ensure_one()
        return bool(self.session_ids.filtered(lambda s: s.state != "closed"))

    # ------------------------------------------------------------------
    # Écriture (point d'entrée unique, utilisé par la matrice ET la liste)
    # ------------------------------------------------------------------
    def _set_categories_availability(self, categories, available):
        """Rend ``categories`` disponibles (ou non) dans les POS de ``self``.

        :param categories: recordset pos.category
        :param available: bool
        """
        Category = self.env["pos.category"]
        all_categories = Category.search([])
        if available:
            impacted = categories | categories._pca_get_ancestors() | categories._pca_get_descendants()
        else:
            impacted = categories | categories._pca_get_descendants()

        for config in self:
            current = config._pca_effective_categories(all_categories)
            new = (current | impacted) if available else (current - impacted)
            if not new:
                raise UserError(_(
                    "Le point de vente « %(pos)s » doit garder au moins une "
                    "catégorie disponible.",
                    pos=config.name,
                ))
            if config.limit_categories and new == config.iface_available_categ_ids:
                continue  # rien ne change
            vals = {
                "limit_categories": True,
                "iface_available_categ_ids": [fields.Command.set(new.ids)],
            }
            # Odoo 17 : la catégorie de départ doit rester dans la liste.
            if "iface_start_categ_id" in config._fields and \
                    config.iface_start_categ_id and config.iface_start_categ_id not in new:
                vals["iface_start_categ_id"] = False
            # Odoo 17/18 interdisent de modifier ces champs pendant une session
            # ouverte, sauf avec ce contexte (prévu par Odoo). La modification
            # s'applique alors au prochain rechargement de la caisse.
            config.with_context(bypass_categories_forbidden_change=True).write(vals)
        return True

    def _pca_reset_restriction(self):
        """Repasse les POS en mode « tout afficher »."""
        self.with_context(bypass_categories_forbidden_change=True).write({
            "limit_categories": False,
            "iface_available_categ_ids": [fields.Command.clear()],
        })

    # ------------------------------------------------------------------
    # Surcharge Odoo 18 : liste EXACTE, sans ajout automatique des enfants
    # ------------------------------------------------------------------
    def _get_available_categories(self):
        """Odoo 18 ajoute nativement tous les descendants des catégories
        cochées : décocher un enfant n'aurait alors aucun effet. On renvoie
        la liste exacte (comportement d'Odoo 17 et 19). La règle parents /
        enfants est garantie par ``_set_categories_availability``.
        Méthode inutilisée (donc sans effet) en Odoo 17 et 19.
        """
        domain = []
        if self.limit_categories and self.iface_available_categ_ids:
            domain = [("id", "in", self.iface_available_categ_ids.ids)]
        return self.env["pos.category"].search(domain, order="sequence")

    # ------------------------------------------------------------------
    # API appelée par la matrice (JS)
    # ------------------------------------------------------------------
    @api.model
    def _pca_check_access(self):
        if not any(self.env.user.has_group(g) for g in MANAGER_GROUPS):
            raise AccessError(_(
                "Vous n'avez pas le droit de gérer la disponibilité des catégories."))

    @api.model
    def _pca_configs(self):
        """POS actifs des sociétés sélectionnées par l'utilisateur."""
        return self.sudo().search(
            [("company_id", "in", self.env.companies.ids)], order="id")

    @api.model
    def get_category_availability_matrix(self):
        """Données de la matrice : POS (colonnes), catégories (lignes, en
        arbre) et catégories disponibles par POS."""
        self._pca_check_access()
        configs = self._pca_configs()
        all_categories = self.env["pos.category"].sudo().search([])
        categories = all_categories._pca_tree_order()
        return {
            "configs": [{
                "id": c.id,
                "name": c.name,
                "restricted": c._pca_is_restricted(),
                "open_session": c._pca_has_open_session(),
            } for c in configs],
            "categories": [{
                "id": cat.id,
                "name": cat.name,
                "parent_id": cat.parent_id.id or False,
                "depth": depth,
            } for cat, depth in categories],
            "available": {
                str(c.id): c._pca_effective_categories(all_categories).ids
                for c in configs
            },
        }

    @api.model
    def set_category_availability(self, config_ids, category_ids, available):
        """Coche/décoche en masse puis renvoie la matrice à jour."""
        self._pca_check_access()
        configs = self.sudo().browse(config_ids).exists()
        categories = self.env["pos.category"].sudo().browse(category_ids).exists()
        configs._set_categories_availability(categories, bool(available))
        return self.get_category_availability_matrix()

    @api.model
    def reset_category_availability(self, config_ids):
        """Bouton « Tout afficher » d'une colonne."""
        self._pca_check_access()
        self.sudo().browse(config_ids).exists()._pca_reset_restriction()
        return self.get_category_availability_matrix()
