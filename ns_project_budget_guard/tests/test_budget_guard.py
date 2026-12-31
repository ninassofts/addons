from odoo import fields
from odoo.fields import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests.common import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestNsProjectBudgetGuard(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.partner = cls.env["res.partner"].create({"name": "Budget Vendor"})
        cls.product = cls.env["product.product"].create({
            "name": "Budget Service",
            "type": "service",
            "purchase_method": "purchase",
            "standard_price": 0.0,
        })
        cls.analytic_plan = cls.env["account.analytic.plan"].create({"name": "Projects"})
        cls.analytic_account = cls.env["account.analytic.account"].create({
            "name": "Project Analytic",
            "plan_id": cls.analytic_plan.id,
            "company_id": cls.company.id,
        })
        cls.project = cls.env["project.project"].create({
            "name": "Budgeted Project",
            "company_id": cls.company.id,
            "analytic_account_id": cls.analytic_account.id,
        })
        cls.budget_manager = new_test_user(
            cls.env,
            login="ns_budget_manager",
            groups="project.group_project_manager,ns_project_budget_guard.group_ns_budget_manager",
            company_id=cls.company.id,
        )
        cls.budget_user = new_test_user(
            cls.env,
            login="ns_budget_user",
            groups="project.group_project_user,ns_project_budget_guard.group_ns_budget_user",
            company_id=cls.company.id,
        )

    def _create_budget(self, amount=1000.0, **vals):
        values = {
            "name": "Project Budget",
            "project_id": self.project.id,
            "amount_planned_total": amount,
            "state": "active",
            "threshold_watch": 70,
            "threshold_risk": 90,
            "threshold_block": 100,
            "line_ids": [
                Command.create({
                    "category": "purchase_material",
                    "name": "Purchases",
                    "amount_planned": amount * 0.5,
                }),
                Command.create({
                    "category": "internal_time",
                    "name": "Internal time",
                    "amount_planned": amount * 0.5,
                }),
            ],
        }
        values.update(vals)
        return self.env["ns.project.budget"].create(values)

    def _analytic_distribution(self):
        return {str(self.analytic_account.id): 100.0}

    def _create_purchase_order(self, amount=1000.0, confirm=True):
        order = self.env["purchase.order"].create({
            "partner_id": self.partner.id,
            "company_id": self.company.id,
            "order_line": [
                Command.create({
                    "name": "Budget line",
                    "product_id": self.product.id,
                    "product_qty": 1.0,
                    "price_unit": amount,
                    "date_planned": fields.Datetime.now(),
                    "analytic_distribution": self._analytic_distribution(),
                }),
            ],
        })
        if confirm:
            order.button_confirm()
        return order

    def _create_vendor_bill(self, purchase_order, amount=400.0, post=True):
        move = self.env["account.move"].create({
            "move_type": "in_invoice",
            "partner_id": self.partner.id,
            "company_id": self.company.id,
            "invoice_date": fields.Date.today(),
            "invoice_line_ids": [
                Command.create({
                    "product_id": self.product.id,
                    "name": "Vendor bill line",
                    "quantity": 1.0,
                    "price_unit": amount,
                    "purchase_line_id": purchase_order.order_line[0].id,
                    "analytic_distribution": self._analytic_distribution(),
                }),
            ],
        })
        if post:
            move.action_post()
        return move

    def test_f1_create_budget_and_uniqueness(self):
        budget = self._create_budget(amount=1000.0)
        self.assertEqual(budget.analytic_account_id, self.analytic_account)
        self.assertEqual(budget.state, "active")
        with self.assertRaises(ValidationError):
            self._create_budget(amount=500.0, name="Second Active Budget")
        with self.assertRaises(Exception):
            self._create_budget(amount=0.0, name="Zero Budget", state="draft")

    def test_f2_budget_lines_and_negative_amount(self):
        budget = self._create_budget(amount=1500.0)
        self.assertEqual(len(budget.line_ids), 2)
        self.assertAlmostEqual(budget.amount_lines_total, 1500.0, places=2)
        with self.assertRaises(Exception):
            self.env["ns.project.budget.line"].create({
                "budget_id": budget.id,
                "category": "other",
                "name": "Invalid",
                "amount_planned": -1.0,
            })

    def test_f3_committed_and_actual_from_po_and_bill(self):
        budget = self._create_budget(amount=1000.0)
        order = self._create_purchase_order(amount=1000.0, confirm=True)
        budget.invalidate_recordset()
        self.assertAlmostEqual(budget.amount_committed, 1000.0, places=2)
        self.assertAlmostEqual(budget.amount_actual_purchase, 0.0, places=2)

        self._create_vendor_bill(order, amount=400.0, post=True)
        budget.invalidate_recordset()
        self.assertAlmostEqual(budget.amount_committed, 600.0, places=2)
        self.assertAlmostEqual(budget.amount_actual_purchase, 400.0, places=2)
        self.assertAlmostEqual(budget.amount_consumed, 1000.0, places=2)

    # TODO(M2): add runtime test proving timesheet actuals do not double-count
    # vendor-bill analytic lines under the `move_line_id = False` filter across
    # real accounting configurations (costed employees, vendor bills, refunds).

    def test_f4_threshold_status(self):
        budget = self._create_budget(amount=1000.0)
        self._create_purchase_order(amount=700.0, confirm=True)
        budget.invalidate_recordset()
        self.assertEqual(budget.status, "watch")

        self._create_purchase_order(amount=200.0, confirm=True)
        budget.invalidate_recordset()
        self.assertEqual(budget.status, "risk")

        self._create_purchase_order(amount=100.0, confirm=True)
        budget.invalidate_recordset()
        self.assertEqual(budget.status, "over")

        with self.assertRaises(ValidationError):
            budget.write({"threshold_watch": 90, "threshold_risk": 80, "threshold_block": 100})

    def test_f5_blocking_on_and_off(self):
        budget = self._create_budget(amount=1000.0, block_enabled=False)
        order = self._create_purchase_order(amount=1200.0, confirm=True)
        self.assertEqual(order.state, "purchase")
        budget.invalidate_recordset()
        self.assertEqual(budget.status, "over")

        budget2_project = self.env["project.project"].create({
            "name": "Budgeted Project 2",
            "company_id": self.company.id,
            "analytic_account_id": self.env["account.analytic.account"].create({
                "name": "Project Analytic 2",
                "plan_id": self.analytic_plan.id,
                "company_id": self.company.id,
            }).id,
        })
        budget2 = self.env["ns.project.budget"].create({
            "name": "Budget 2",
            "project_id": budget2_project.id,
            "amount_planned_total": 500.0,
            "state": "active",
            "block_enabled": True,
            "threshold_watch": 70,
            "threshold_risk": 90,
            "threshold_block": 100,
            "line_ids": [Command.create({"category": "purchase_material", "name": "Purchases", "amount_planned": 500.0})],
        })
        with self.assertRaises(UserError):
            self.env["purchase.order"].create({
                "partner_id": self.partner.id,
                "company_id": self.company.id,
                "order_line": [
                    Command.create({
                        "name": "Too much",
                        "product_id": self.product.id,
                        "product_qty": 1.0,
                        "price_unit": 600.0,
                        "date_planned": fields.Datetime.now(),
                        "analytic_distribution": {str(budget2_project.analytic_account_id.id): 100.0},
                    }),
                ],
            }).button_confirm()

    def test_f8_basic_access_rights(self):
        budget = self._create_budget(amount=1000.0)
        budget_as_user = budget.with_user(self.budget_user)
        self.assertEqual(budget_as_user.name, "Project Budget")
        with self.assertRaises(AccessError):
            budget_as_user.write({"name": "Changed"})
        with self.assertRaises(AccessError):
            self.env["ns.project.budget"].with_user(self.budget_user).create({
                "name": "User Budget",
                "project_id": self.project.id,
                "amount_planned_total": 100.0,
                "state": "draft",
            })
