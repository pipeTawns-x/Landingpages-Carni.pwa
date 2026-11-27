"""`manage.py expire_unpaid_orders`: the sweep of contract §2.7 without a cap, for a cron.

The same service each checkout runs before its payment (`ventas.payments.sweep`): cancels the
pending orders whose payment expired (releasing their reservation), confirms the sessions Stripe
completed whose webhook was lost, and retries the refunds still pending. A refund owed without a
payment_intent is reported for manual action. Idempotent: a second run changes nothing more.
"""

from django.core.management.base import BaseCommand

from ventas.payments import sweep


class Command(BaseCommand):
    help = "Cancel the unpaid orders whose payment expired and retry the pending refunds."

    def add_arguments(self, parser):
        parser.add_argument(
            "--limit",
            type=int,
            default=None,
            help="Payments looked at per step (default: no cap).",
        )

    def handle(self, *args, limit=None, **options):
        report = sweep.sweep(limit=limit)
        self.stdout.write(
            f"{len(report.expired)} expired, {len(report.abandoned)} abandoned, "
            f"{len(report.confirmed)} confirmed (lost webhook), {len(report.refunded)} refunded, "
            f"{len(report.mismatched)} mismatched (review), "
            f"{len(report.manual)} need a manual refund, "
            f"{len(report.failed)} failed (retried next run)."
        )
