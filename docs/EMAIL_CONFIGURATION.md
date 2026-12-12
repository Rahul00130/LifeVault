# Email configuration

Native development defaults to private local mail capture under the Windows user profile. Run the initializer from the owning Windows account. Inspect synthetic messages locally using a text editor or MIME reader. Links contain single-use credentials and should stay out of logs, screenshots, and chat.

Production requires explicitly configured SMTP and HTTPS. Configure SMTP host, port, sender, and server credentials in the protected auth environment file. Port 465 uses implicit TLS. Other supported submission ports use STARTTLS. Verify delivery with a synthetic account in the intended deployment and configure domain authentication with the chosen provider.

The capture directory inherits no access entries when prepared on Windows. Owner rights, SYSTEM and Administrators have access. Local capture does not deliver outside the machine. SMTP retry and delivery observability beyond the safe failure event are future work.
