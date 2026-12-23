# -*- coding: utf-8 -*-
"""Tests de la contrainte d'unicité du nom des groupes de taxes."""

from odoo.tests.common import TransactionCase
from odoo.tests import tagged
from odoo.exceptions import UserError


@tagged("post_install", "-at_install")
class TestTaxGroupNameUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.TaxGroup = cls.env["account.tax.group"]
        cls.company = cls.env.company

    def _create(self, name):
        return self.TaxGroup.create({"name": name, "company_id": self.company.id})

    def test_unique_name_ok(self):
        """Un nom unique peut être créé."""
        self._create("TVA")

    def test_duplicate_case_insensitive_blocked(self):
        """Un doublon insensible à la casse est bloqué."""
        self._create("TVA")
        with self.assertRaises(UserError):
            self._create("tva")

    def test_duplicate_with_spaces_blocked(self):
        """Un doublon après trim est bloqué (espaces ignorés)."""
        self._create("  TVA  ")
        with self.assertRaises(UserError):
            self._create("Tva")

    def test_different_company_allowed(self):
        """Le même nom est autorisé dans deux sociétés différentes."""
        self._create("TVA")
        other_company = self.env["res.company"].create({"name": "SARL Test"})
        self.TaxGroup.create({"name": "TVA", "company_id": other_company.id})

    def test_same_record_rewrite_allowed(self):
        """Réécrire le même nom sur un enregistrement existant est autorisé."""
        group = self._create("TVA")
        group.write({"name": "TVA"})

    def test_archived_duplicate_blocked(self):
        """Un doublon sur un enregistrement archivé est bloqué (active_test=False)."""
        if not self.TaxGroup._fields.get("active"):
            self.skipTest("account.tax.group ne possède pas de champ active")
        group = self._create("TVA")
        group.write({"active": False})
        with self.assertRaises(UserError):
            self._create("tva")

    def test_empty_name_not_blocked_by_our_constraint(self):
        """Le nom vide n'est pas traité comme un doublon par notre contrainte.

        Si le core rend le champ name requis, la création échoue avant notre
        contrainte : ce n'est pas une violation de notre contrainte d'unicité.
        """
        try:
            self._create("")
        except UserError:
            self.fail("Un nom vide ne doit pas lever UserError (contrainte d'unicité).")
        except Exception:
            # Blocage du core (ex. champ requis) avant notre contrainte : hors périmètre.
            pass
