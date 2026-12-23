from odoo.tests import TransactionCase, tagged
from odoo.exceptions import UserError


@tagged("post_install", "-at_install")
class TestStockPickingTypeNameUnique(TransactionCase):
    """Tests de la contrainte d'unicite des noms de types d'operations de stock."""

    def setUp(self):
        super().setUp()
        self.PickingType = self.env["stock.picking.type"]
        self.warehouse = self.env.ref("stock.warehouse0")

    def _create_picking_type(self, name, code="incoming"):
        return self.PickingType.create({
            "name": name,
            "warehouse_id": self.warehouse.id,
            "code": code,
        })

    def test_unique_name_allowed(self):
        """Creer un type avec un nom unique doit reussir."""
        self._create_picking_type("Reception Test", "incoming")
        self.assertTrue(True)

    def test_duplicate_name_blocked(self):
        """Creer un doublon exact doit lever une UserError."""
        self._create_picking_type("Expedition Test", "outgoing")
        with self.assertRaises(UserError):
            self._create_picking_type("Expedition Test", "outgoing")

    def test_case_insensitive_duplicate_blocked(self):
        """Difference de casse ne doit pas permettre de doublon."""
        self._create_picking_type("Transfert Test", "internal")
        with self.assertRaises(UserError):
            self._create_picking_type("transfert test", "internal")

    def test_trimmed_duplicate_blocked(self):
        """Espaces autour du nom ne doivent pas permettre de doublon."""
        self._create_picking_type("Reception", "incoming")
        with self.assertRaises(UserError):
            self._create_picking_type("  Reception  ", "incoming")

    def test_empty_name_allowed(self):
        """Nom vide ou blanc doit etre autorise (contrainte ignoree)."""
        self._create_picking_type("", "incoming")
        self._create_picking_type("   ", "outgoing")
        self.assertTrue(True)

    def test_archived_duplicate_blocked(self):
        """Un nom utilise par un enregistrement archive doit bloquer la creation."""
        pt = self._create_picking_type("Archive Test", "incoming")
        pt.write({"active": False})
        with self.assertRaises(UserError):
            self._create_picking_type("Archive Test", "incoming")

    def test_same_record_rename_allowed(self):
        """Renommer un enregistrement avec son propre nom doit etre autorise."""
        pt = self._create_picking_type("Unique Test", "incoming")
        pt.write({"name": "Unique Test"})
        self.assertTrue(True)

    def test_different_codes_same_name_allowed(self):
        """Meme nom avec des codes differents doit etre bloque (unicite globale sur le nom)."""
        self._create_picking_type("Double Test", "incoming")
        with self.assertRaises(UserError):
            self._create_picking_type("Double Test", "outgoing")
