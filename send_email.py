"""Send out/email.json via Gmail SMTP to the comma-separated RECIPIENTS."""
import json
import os
import smtplib
from email.message import EmailMessage

msg_data = json.load(open("out/email.json"))
sender = os.environ["GMAIL_ADDRESS"].strip()
to = [a.strip() for a in os.environ["RECIPIENTS"].split(",") if a.strip()]
msg = EmailMessage()
msg["Subject"], msg["From"], msg["To"] = msg_data["subject"], sender, sender
msg["Bcc"] = ", ".join(to)  # recipients don't see each other's addresses
msg.set_content("Open the dashboard: " + os.environ.get("PAGES_URL", ""))
msg.add_alternative(msg_data["html"], subtype="html")
password = "".join(os.environ["GMAIL_APP_PASSWORD"].split())  # Google shows app passwords with spaces
if "@" not in sender or len(password) != 16 or not to:
    raise SystemExit(f"Check secrets: GMAIL_ADDRESS has '@': {'@' in sender}, "
                     f"GMAIL_APP_PASSWORD is {len(password)} chars (want 16), RECIPIENTS count: {len(to)}")
with smtplib.SMTP_SSL("smtp.gmail.com", 465) as s:
    s.login(sender, password)
    s.send_message(msg)
print(f"sent to {len(to)} recipient(s)")
