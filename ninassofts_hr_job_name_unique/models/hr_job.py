from odoo import _, api, models
from odoo.exceptions import UserError


class HrJob(models.Model):
    _inherit = "hr.job"

    @api.constrains("name")
    def _check_unique_hr_job_name(self):
        """Block duplicate job position names (trimmed, case-insensitive).

        - Ignores empty names.
        - Searches across archived records (active_test=False) defensively.
        - Uses Python validation only (no SQL unique constraint) to avoid
          breaking existing databases that may already contain duplicates.
        """
        checked = self.filtered(lambda job: (job.name or "").strip())
        if not checked:
            return
        # sudo() is used only to read all job positions for duplicate detection;
        # no data is written with elevated privileges.
        all_jobs = self.sudo().with_context(active_test=False).search([])
        for job in checked:
            normalized_name = (job.name or "").strip().casefold()
            duplicates = all_jobs.filtered(
                lambda other, job_id=job.id, normalized_name=normalized_name: (
                    other.id != job_id
                    and (other.name or "").strip().casefold() == normalized_name
                )
            )
            if duplicates:
                names = ", ".join(duplicates[:3].mapped("display_name"))
                more = "" if len(duplicates) <= 3 else _(" (+%s more)") % (len(duplicates) - 3)
                raise UserError(
                    _(
                        "The job position name '%(name)s' is already used by: %(names)s%(more)s.\n"
                        "Please choose a unique job position name.",
                        name=(job.name or "").strip(),
                        names=names,
                        more=more,
                    )
                )
