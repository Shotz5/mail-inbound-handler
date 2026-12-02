"""Receiver for the akitsul.dev Email Worker.

Accepts raw messages over HTTP from the Cloudflare Email Worker and hands them
to Mailcow's Postfix over SMTP. The status code tells the Worker what to do:
200 delivered, 422 permanently refused (bounce), anything else means use the
fallback address.
"""
import hmac
import os
import smtplib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SECRET = os.environ["INBOUND_SECRET"].encode()
DOMAIN = os.environ.get("MAIL_DOMAIN", "akitsul.dev").lower()
SMTP_HOST = os.environ.get("SMTP_HOST", "postfix-mailcow")
SMTP_PORT = int(os.environ.get("SMTP_PORT", "25"))
MAX_BYTES = 30 * 1024 * 1024  # Cloudflare Email Routing caps messages at 25 MiB


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        given = self.headers.get("X-Inbound-Secret", "").encode()
        if not hmac.compare_digest(given, SECRET):
            return self.reply(403, "forbidden")
        if "Content-Length" not in self.headers:
            return self.reply(411, "length required")
        length = int(self.headers["Content-Length"])
        if not 0 < length <= MAX_BYTES:
            return self.reply(413, "bad length")
        sender = self.headers.get("X-Envelope-From", "")
        rcpt = self.headers.get("X-Envelope-To", "")
        # Postfix may trust this container as a local network, so never let it
        # relay to anything outside the domain.
        if not rcpt.lower().endswith("@" + DOMAIN):
            return self.reply(422, f"550 not a {DOMAIN} recipient")
        raw = self.rfile.read(length)
        try:
            with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=60) as smtp:
                smtp.sendmail(sender, [rcpt], raw)
        except smtplib.SMTPRecipientsRefused as e:
            code, msg = next(iter(e.recipients.values()))
            return self.smtp_failure(code, msg)
        except smtplib.SMTPResponseException as e:
            return self.smtp_failure(e.smtp_code, e.smtp_error)
        except (OSError, smtplib.SMTPException) as e:
            return self.reply(503, f"smtp unavailable: {e}")
        self.reply(200, "queued")

    def smtp_failure(self, code, msg):
        text = msg.decode(errors="replace") if isinstance(msg, bytes) else str(msg)
        self.reply(422 if code >= 500 else 503, f"{code} {text}")

    def reply(self, status, text):
        body = text.encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8025), Handler).serve_forever()
