# -*- coding: utf-8 -*-
from odoo import Command, release
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestPosCategoryAvailability(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Category = cls.env["pos.category"]
        # On repart d'une liste de catégories maîtrisée
        cls.drinks = Category.create({"name": "PCA Boissons"})
        cls.beers = Category.create({"name": "PCA Bières", "parent_id": cls.drinks.id})
        cls.softs = Category.create({"name": "PCA Softs", "parent_id": cls.drinks.id})
        cls.food = Category.create({"name": "PCA Finger food"})
        cls.ours = cls.drinks | cls.beers | cls.softs | cls.food

        cls.bar = cls.env["pos.config"].create({"name": "PCA Bar"})
        cls.resto = cls.env["pos.config"].create({"name": "PCA Restaurant"})

    # ------------------------------------------------------------------
    def _visible(self, config):
        return config._pca_effective_categories() & self.ours

    def test_01_unrestricted_pos_shows_everything(self):
        self.assertFalse(self.bar.limit_categories)
        self.assertEqual(self._visible(self.bar), self.ours)
        self.assertIn(self.bar, self.softs.available_in_pos_ids)

    def test_02_uncheck_keeps_the_others(self):
        """Premier décochage : toutes les autres catégories restent cochées."""
        self.bar._set_categories_availability(self.softs, False)
        self.assertTrue(self.bar.limit_categories)
        self.assertEqual(self._visible(self.bar), self.ours - self.softs)
        # l'autre POS n'est pas touché
        self.assertFalse(self.resto.limit_categories)

    def test_03_uncheck_parent_unchecks_children(self):
        self.bar._set_categories_availability(self.drinks, False)
        self.assertEqual(self._visible(self.bar), self.food)

    def test_04_check_child_checks_parent_only(self):
        self.bar._set_categories_availability(self.drinks, False)
        self.bar._set_categories_availability(self.beers, True)
        self.assertEqual(self._visible(self.bar), self.food | self.drinks | self.beers)

    def test_05_check_parent_checks_children(self):
        self.bar._set_categories_availability(self.drinks, False)
        self.bar._set_categories_availability(self.drinks, True)
        self.assertEqual(self._visible(self.bar), self.ours)

    def test_06_cannot_remove_last_category(self):
        all_categories = self.env["pos.category"].search([])
        with self.assertRaises(UserError):
            self.bar._set_categories_availability(all_categories, False)

    def test_07_field_inverse_from_list_view(self):
        """Écrire le champ sur la catégorie = même logique que la matrice."""
        self.drinks.available_in_pos_ids = [Command.unlink(self.bar.id)]
        self.assertNotIn(self.bar, self.beers.available_in_pos_ids)
        self.assertIn(self.resto, self.beers.available_in_pos_ids)
        found = self.env["pos.category"].search([
            ("available_in_pos_ids", "in", [self.bar.id]), ("id", "in", self.ours.ids)])
        self.assertEqual(found, self.food)

    def test_08_products_filtered_in_pos_loading(self):
        """Le domaine natif de chargement des produits exclut la catégorie."""
        product = self.env["product.product"].create({
            "name": "PCA Coca", "available_in_pos": True, "sale_ok": True,
            "pos_categ_ids": [Command.set(self.softs.ids)],
        })
        burger = self.env["product.product"].create({
            "name": "PCA Burger", "available_in_pos": True, "sale_ok": True,
            "pos_categ_ids": [Command.set(self.food.ids)],
        })
        self.bar._set_categories_availability(self.softs, False)
        if hasattr(self.bar, "_get_available_product_domain"):  # Odoo 17 / 18
            loaded = self.env["product.product"].search(
                self.bar._get_available_product_domain())
            self.assertNotIn(product, loaded)
            self.assertIn(burger, loaded)
        else:  # Odoo 19
            domain = self.env["product.template"]._load_pos_data_domain({}, self.bar)
            loaded = self.env["product.template"].search(domain)
            self.assertNotIn(product.product_tmpl_id, loaded)
            self.assertIn(burger.product_tmpl_id, loaded)

    def test_09_odoo18_no_automatic_descendants(self):
        """En Odoo 18, décocher un enfant doit vraiment le masquer."""
        if release.version_info[0] != 18:
            self.skipTest("Spécifique à Odoo 18")
        self.bar._set_categories_availability(self.softs, False)
        self.assertNotIn(self.softs, self.bar._get_available_categories())
        self.assertIn(self.drinks, self.bar._get_available_categories())

    def test_10_matrix_api(self):
        matrix = self.env["pos.config"].set_category_availability(
            [self.bar.id], [self.softs.id], False)
        self.assertNotIn(self.softs.id, matrix["available"][str(self.bar.id)])
        self.assertIn(self.softs.id, matrix["available"][str(self.resto.id)])
        depths = {c["id"]: c["depth"] for c in matrix["categories"]}
        self.assertEqual(depths[self.softs.id], depths[self.drinks.id] + 1)
        matrix = self.env["pos.config"].reset_category_availability([self.bar.id])
        self.assertFalse(self.bar.limit_categories)

    def test_11_access_rights(self):
        Users = self.env["res.users"].with_context(no_reset_password=True)
        groups_field = "groups_id" if "groups_id" in Users._fields else "group_ids"
        cashier = Users.create({
            "name": "PCA Caissier", "login": "pca_cashier",
            groups_field: [Command.set([self.env.ref("point_of_sale.group_pos_user").id])],
        })
        floor = Users.create({
            "name": "PCA Responsable", "login": "pca_floor",
            groups_field: [Command.set([self.env.ref(
                "pos_category_availability.group_pos_category_availability").id])],
        })
        with self.assertRaises(AccessError):
            self.env["pos.config"].with_user(cashier).get_category_availability_matrix()
        # Le responsable de salle peut régler la disponibilité...
        self.env["pos.config"].with_user(floor).set_category_availability(
            [self.bar.id], [self.softs.id], False)
        self.assertNotIn(self.softs, self._visible(self.bar))
        # ... y compris via la vue liste
        self.drinks.with_user(floor).available_in_pos_ids = [Command.unlink(self.resto.id)]
        self.assertNotIn(self.softs, self._visible(self.resto))

    def test_12_new_category(self):
        """Nouvelle catégorie : visible dans un POS non restreint, absente
        d'un POS restreint (à cocher), et sans effet sur les autres."""
        self.bar._set_categories_availability(self.softs, False)
        before = self.bar.iface_available_categ_ids
        dessert = self.env["pos.category"].create({"name": "PCA Desserts"})
        self.assertEqual(self.bar.iface_available_categ_ids, before)
        self.assertNotIn(self.bar, dessert.available_in_pos_ids)
        self.assertIn(self.resto, dessert.available_in_pos_ids)
