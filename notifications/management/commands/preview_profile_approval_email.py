import base64
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.template.loader import render_to_string

from notifications.emailing import (
    build_profile_approval_email,
    profile_approval_email_context,
    profile_approval_logo_path,
)


class Command(BaseCommand):
    help = "Render a profile approval email preview, or send it to a test address."

    def add_arguments(self, parser):
        parser.add_argument("--name", default="Sample Member")
        parser.add_argument("--output", default="profile_approval_preview.html")
        parser.add_argument(
            "--send-to",
            default="",
            help="Optional test recipient; uses the configured Django email backend.",
        )

    def handle(self, *args, **options):
        name = options["name"]
        context = profile_approval_email_context(name, updated=True)
        html = render_to_string(
            "notifications/profile_approval_email.html",
            context,
        )
        logo_data = base64.b64encode(
            profile_approval_logo_path().read_bytes()
        ).decode("ascii")
        html = html.replace(
            f'src="cid:{context["logo_cid"]}"',
            f'src="data:image/png;base64,{logo_data}"',
        )

        output_path = Path(options["output"])
        output_path.write_text(html, encoding="utf-8")
        self.stdout.write(self.style.SUCCESS(f"Email preview written to {output_path.resolve()}"))

        recipient = options["send_to"].strip()
        if recipient:
            email = build_profile_approval_email(
                name,
                recipient,
                updated=True,
            )
            sent_count = email.send(fail_silently=False)
            if sent_count != 1:
                raise CommandError(
                    "The configured email backend did not accept the test email."
                )
            self.stdout.write(self.style.SUCCESS(f"Test email sent to {recipient}."))
