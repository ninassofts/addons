from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStaleIncotermCleanup(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Incoterm = cls.env["account.incoterms"]
        cls.Wizard = cls.env["ninassofts.stale.incoterm.cleanup.wizard"]
        cls.Log = cls.env["ninassofts.stale.incoterm.cleanup.log"]

        # Create isolated incoterms for tests.
        cls.unused_incoterm = cls.Incoterm.create(
            {
                "name": "ZZ UNUSED TEST INCOTERM",
                "code": "ZZU",
            }
        )
        cls.used_incoterm = cls.Incoterm.create(
            {
                "name": "ZZ USED TEST INCOTERM",
                "code": "ZZS",
            }
        )

        # Create a reference on account.move if the field exists (defensive).
        cls.move = False
        cls.move_incoterm_field = cls._find_move_incoterm_field()
        if cls.move_incoterm_field:
            partner = cls.env["res.partner"].create({"name": "ZZ Incoterm Test Partner"})
            move_vals = {
                "move_type": "out_invoice",
                "partner_id": partner.id,
                cls.move_incoterm_field: cls.used_incoterm.id,
            }
            cls.move = cls.env["account.move"].create(move_vals)

    @classmethod
    def _find_move_incoterm_field(cls):
        move_model = cls.env["account.move"]
        for field_name in ("invoice_incoterm_id", "incoterm_id"):
            field = move_model._fields.get(field_name)
            if field and getattr(field, "type", None) == "many2one" and getattr(field, "comodel_name", None) == "account.incoterms":
                return field_name
        # Defensive fallback: any stored many2one to account.incoterms on account.move.
        for field_name, field in move_model._fields.items():
            if (
                getattr(field, "type", None) == "many2one"
                and getattr(field, "comodel_name", None) == "account.incoterms"
                and getattr(field, "store", False)
            ):
                return field_name
        return False

    def test_scan_finds_unused_and_excludes_used(self):
        wizard = self.Wizard.create({})
        wizard.action_scan()

        line_incoterm_ids = wizard.line_ids.mapped("incoterm_id").ids
        self.assertIn(self.unused_incoterm.id, line_incoterm_ids)

        if self.move and self.move_incoterm_field:
            self.assertNotIn(self.used_incoterm.id, line_incoterm_ids)
            used_line = wizard.line_ids.filtered(lambda l: l.incoterm_id == self.used_incoterm)
            self.assertFalse(used_line)
        else:
            # If no reference field was available on account.move in this environment,
            # at least ensure the scan behaves and created a candidate for the unused one.
            self.assertTrue(wizard.scanned)

    def test_cleanup_archives_unused_incoterm_safely(self):
        wizard = self.Wizard.create({})
        wizard.action_scan()
        line = wizard.line_ids.filtered(lambda l: l.incoterm_id == self.unused_incoterm)
        self.assertTrue(line)
        line.selected = True
        # Ensure only this line is selected to keep test focused.
        (wizard.line_ids - line).write({"selected": False})

        wizard.action_clean()

        if "active" in self.unused_incoterm._fields:
            self.assertFalse(self.unused_incoterm.active)
            self.assertEqual(line.result, "archived")
        else:
            self.assertFalse(self.unused_incoterm.exists())
            self.assertEqual(line.result, "unlinked")

        log = self.Log.search(
            [
                ("incoterm_id_display", "=", self.unused_incoterm.id),
                ("action", "in", ["archive", "unlink"]),
            ],
            limit=1,
        )
        self.assertTrue(log)

    def test_cleanup_skips_when_reference_appears_after_scan(self):
        """Server-side recheck must block cleanup if a reference is created after scan."""
        if not self.move_incoterm_field:
            self.skipTest("No account.move incoterm field available to create a reference.")

        wizard = self.Wizard.create({})
        wizard.action_scan()
        line = wizard.line_ids.filtered(lambda l: l.incoterm_id == self.unused_incoterm)
        self.assertTrue(line)
        (wizard.line_ids - line).write({"selected": False})
        line.selected = True

        # Create a reference AFTER scan to simulate race / stale preview.
        partner = self.env["res.partner"].create({"name": "ZZ Incoterm Late Ref Partner"})
        self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": partner.id,
                self.move_incoterm_field: self.unused_incoterm.id,
            }
        )

        wizard.action_clean()

        self.assertTrue(self.unused_incoterm.exists())
        if "active" in self.unused_incoterm._fields:
            self.assertTrue(self.unused_incoterm.active)
        self.assertEqual(line.result, "skipped")
        self.assertIn("recheck", (line.result_message or "").lower())
