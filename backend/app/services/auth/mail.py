import logging
import smtplib
import ssl
from email.message import EmailMessage
from html import escape

from app.core.settings import PROJECT_ROOT
from app.services.storage.local import LocalObjectStore

logger = logging.getLogger("lifevault.auth.mail")


class Mailer:
    def __init__(self, settings, environment: str):
        self.settings = settings
        self.store = None
        if not settings.smtp_host:
            if environment == "production" or not settings.mail_directory:
                raise ValueError("Configure authentication email delivery")
            directory = settings.mail_directory
            resolved = directory.resolve()
            if resolved.is_relative_to(PROJECT_ROOT) or resolved in PROJECT_ROOT.parents:
                raise ValueError("Email captures must be outside the workspace")
            self.store = LocalObjectStore(directory)

    def send(self, recipient: str, subject: str, message: str, link: str | None = None) -> None:
        note = "If you did not request this, you can ignore this message or review your account activity."
        mail = EmailMessage()
        mail["From"], mail["To"], mail["Subject"] = self.settings.mail_from, recipient, subject
        mail.set_content(f"LifeVault\n\n{message}\n\n{link or ''}\n\n{note}")
        action = f'<p><a style="color:#9d174d" href="{escape(link, quote=True)}">Continue to LifeVault</a></p>' if link else ""
        mail.add_alternative(
            f'<main style="background:#fff0f6;color:#180c24;padding:32px;font-family:sans-serif">'
            f'<h1>LifeVault</h1><h2>{escape(subject)}</h2><p>{escape(message)}</p>{action}<p>{note}</p></main>',
            subtype="html",
        )
        try:
            if self.store:
                self.store.prepare()
                self.store.put(mail.as_bytes())
            elif self.settings.smtp_port == 465:
                with smtplib.SMTP_SSL(self.settings.smtp_host, self.settings.smtp_port, timeout=6,
                                      context=ssl.create_default_context()) as client:
                    self.deliver(client, mail)
            else:
                with smtplib.SMTP(self.settings.smtp_host, self.settings.smtp_port, timeout=6) as client:
                    client.starttls(context=ssl.create_default_context())
                    self.deliver(client, mail)
        except (OSError, smtplib.SMTPException, ValueError) as error:
            logger.warning("auth_mail_delivery_failed", extra={"error_type": type(error).__name__})

    def deliver(self, client, mail):
        if self.settings.smtp_username:
            client.login(self.settings.smtp_username, self.settings.smtp_password.get_secret_value())
        client.send_message(mail)
