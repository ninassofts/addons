from datetime import timedelta

from odoo import fields
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestDormantVendorCleanup(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Partner = cls.env["res.partner"]
        cls.PurchaseOrder = cls.env["purchase.order"]
        cls.Wizard = cls.env["ninassofts.dormant.vendor.cleanup.wizard"]
        cls.Log = cls.env["ninassofts.dormant.vendor.cleanup.log"]

        cls.country_be = cls.env.ref("base.be")
        cls.country_fr = cls.env.ref("base.fr")

        cls.vendor_dormant = cls.Partner.create(
            {
                "name": "Dormant Vendor BE",
                "supplier_rank": 1,
                "country_id": cls.country_be.id,
            }
        )
        cls.vendor_recent = cls.Partner.create(
            {
                "name": "Recent Vendor BE",
                "supplier_rank": 1,
                "country_id": cls.country_be.id,
            }
        )
        cls.vendor_open_rfq = cls.Partner.create(
            {
                "name": "Open RFQ Vendor BE",
                "supplier_rank": 1,
                "country_id": cls.country_be.id,
            }
        )
        cls.vendor_user_linked = cls.Partner.create(
            {
                "name": "User Linked Vendor",
                "supplier_rank": 1,
                "country_id": cls.country_be.id,
            }
        )
        cls.vendor_fr = cls.Partner.create(
            {
                "name": "Dormant Vendor FR",
                "supplier_rank": 1,
                "country_id": cls.country_fr.id,
            }
        )
        cls.customer = cls.Partner.create(
            {
                "name": "Customer Only",
                "customer_rank": 1,
                "supplier_rank": 0,
            }
        )

        # Link a user to a vendor partner (must be excluded by default).
        cls.linked_user = cls.env["res.users"].create(
            {
                "name": "Vendor User",
                "login": "vendor_user_dormant_cleanup_test@example.com",
                "email": "vendor_user_dormant_cleanup_test@example.com",
                "partner_id": cls.vendor_user_linked.id,
            }
        )

        cls.product = cls.env["product.product"].create(
            {
                "name": "Dormant Cleanup Test Product",
                "type": "consu",
                "purchase_ok": True,
            }
        )

        cls.now = fields.Datetime.now()
        cls.old_date = cls.now - timedelta(days=400)
        cls.recent_date = cls.now - timedelta(days=10)

        cls._create_confirmed_po(cls.vendor_recent, cls.recent_date)
        cls._create_confirmed_po(cls.vendor_dormant, cls.old_date)
        cls._create_open_rfq(cls.vendor_open_rfq, cls.old_date)
        # vendor_fr has no PO at all -> dormant.
        # vendor_user_linked has no PO but is linked to a user -> excluded by default.

    @classmethod
    def _create_po(cls, partner, date_order, state):
        po = cls.PurchaseOrder.create(
            {
                "partner_id": partner.id,
                "date_order": date_order,
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "name": cls.product.display_name,
                            "product_id": cls.product.id,
                            "product_qty": 1.0,
                            "product_uom": cls.product.uom_po_id.id,
                            "price_unit": 10.0,
                            "date_planned": date_order,
                        },
                    )
                ],
            }
        )
        # Set state/date_order directly for deterministic domain tests (no stock workflow dependency).
        po.write({"date_order": date_order, "state": state})
        return po

    @classmethod
    def _create_confirmed_po(cls, partner, date_order, state="purchase"):
        return cls._create_po(partner, date_order, state)

    @classmethod
    def _create_open_rfq(cls, partner, date_order, state="draft"):
        return cls._create_po(partner, date_order, state)

    def _run_preview(self, **vals):
        defaults = {
            "threshold_days": 365,
            "exclude_user_partners": True,
            "exclude_open_rfqs": True,
        }
        defaults.update(vals)
        wizard = self.Wizard.create(defaults)
        wizard.action_preview()
        return wizard

    def test_preview_finds_dormant_vendor(self):
        wizard = self._run_preview(country_id=self.country_be.id)
        partner_ids = set(wizard.line_ids.mapped("partner_id").ids)
        self.assertIn(self.vendor_dormant.id, partner_ids)
        self.assertNotIn(self.vendor_recent.id, partner_ids)
        self.assertNotIn(self.customer.id, partner_ids)

    def test_excludes_user_linked_partner_by_default(self):
        wizard = self._run_preview()
        partner_ids = set(wizard.line_ids.mapped("partner_id").ids)
        self.assertNotIn(self.vendor_user_linked.id, partner_ids)

        wizard_including = self._run_preview(exclude_user_partners=False)
        partner_ids_including = set(wizard_including.line_ids.mapped("partner_id").ids)
        self.assertIn(self.vendor_user_linked.id, partner_ids_including)

    def test_excludes_recent_buyer(self):
        wizard = self._run_preview(country_id=self.country_be.id)
        partner_ids = set(wizard.line_ids.mapped("partner_id").ids)
        self.assertNotIn(self.vendor_recent.id, partner_ids)

    def test_excludes_open_rfq_when_option_enabled(self):
        wizard = self._run_preview(country_id=self.country_be.id, exclude_open_rfqs=True)
        partner_ids = set(wizard.line_ids.mapped("partner_id").ids)
        self.assertNotIn(self.vendor_open_rfq.id, partner_ids)

        wizard_including = self._run_preview(country_id=self.country_be.id, exclude_open_rfqs=False)
        partner_ids_including = set(wizard_including.line_ids.mapped("partner_id").ids)
        self.assertIn(self.vendor_open_rfq.id, partner_ids_including)

    def test_archive_selected_archives_and_logs(self):
        wizard = self._run_preview(country_id=self.country_be.id)
        dormant_line = wizard.line_ids.filtered(lambda l: l.partner_id == self.vendor_dormant)
        self.assertTrue(dormant_line)
        # Keep only the dormant vendor selected.
        wizard.line_ids.filtered(lambda l: l.partner_id != self.vendor_dormant).write({"selected": False})

        wizard.action_archive_selected()

        self.assertFalse(self.vendor_dormant.active, "Dormant vendor should be archived")
        self.assertTrue(self.vendor_recent.active, "Recent vendor must remain active")
        self.assertTrue(self.vendor_open_rfq.active, "Open RFQ vendor must remain active")

        log = self.Log.search([("partner_id", "=", self.vendor_dormant.id)], limit=1)
        self.assertTrue(log, "An audit log entry should be created")
        self.assertEqual(log.threshold_days, 365)
        self.assertEqual(log.archived_by_id, self.env.user)
        self.assertEqual(log.country_id, self.country_be)

    def test_server_side_recheck_blocks_recent_buyer(self):
        wizard = self._run_preview(country_id=self.country_be.id, exclude_open_rfqs=False)
        line = wizard.line_ids.filtered(lambda l: l.partner_id == self.vendor_dormant)
        self.assertTrue(line)
        wizard.line_ids.filtered(lambda l: l.partner_id != self.vendor_dormant).write({"selected": False})

        # Make the vendor "recent" after preview to simulate race condition.
        self._create_confirmed_po(self.vendor_dormant, fields.Datetime.now() - timedelta(days=1))

        wizard.action_archive_selected()

        self.assertTrue(self.vendor_dormant.active, "Vendor with recent confirmed PO must not be archived")
        log = self.Log.search([("partner_id", "=", self.vendor_dormant.id)])
        self.assertFalse(log, "No log should be created when archive is blocked by recheck")
