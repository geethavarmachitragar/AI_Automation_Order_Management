import json
import smtplib
from datetime import datetime, timezone
from email.message import EmailMessage
import requests
from flask import current_app
from app.extensions import db
from app.models import Notification, Order, User


def _utcnow():
    return datetime.now(timezone.utc)


def dispatch_notification(
    message_type: str,
    subject: str,
    body: str,
    user: User | None = None,
    order: Order | None = None,
    recipient_email: str | None = None,
    extra_payload: dict | None = None,
) -> list[Notification]:
    """Creates in-app notification record and dispatches optional SMTP email / n8n webhook."""
    results: list[Notification] = []
    target_email = recipient_email or (user.email if user else None)

    # 1. Always persist In-App notification in metalworks_db
    in_app = Notification(
        user_id=user.id if user else None,
        order_id=order.id if order else None,
        message_type=message_type,
        channel="in_app",
        recipient=target_email or "system",
        subject=subject,
        body=body,
        status="sent",
        sent_at=_utcnow(),
    )
    db.session.add(in_app)
    results.append(in_app)

    # 2. Optional SMTP Email notification
    if current_app.config.get("ENABLE_EMAIL_NOTIFICATIONS") and target_email:
        email_notif = Notification(
            user_id=user.id if user else None,
            order_id=order.id if order else None,
            message_type=message_type,
            channel="email",
            recipient=target_email,
            subject=subject,
            body=body,
            status="pending",
        )
        try:
            msg = EmailMessage()
            msg["Subject"] = subject
            msg["From"] = f"{current_app.config['SMTP_FROM_NAME']} <{current_app.config['SMTP_FROM_EMAIL']}>"
            msg["To"] = target_email
            msg.set_content(body)

            with smtplib.SMTP(current_app.config["SMTP_HOST"], current_app.config["SMTP_PORT"], timeout=10) as smtp:
                if current_app.config.get("SMTP_USE_TLS"):
                    smtp.starttls()
                if current_app.config.get("SMTP_USERNAME"):
                    smtp.login(current_app.config["SMTP_USERNAME"], current_app.config["SMTP_PASSWORD"])
                smtp.send_message(msg)

            email_notif.status = "sent"
            email_notif.sent_at = _utcnow()
        except Exception as exc:
            email_notif.status = "failed"
            email_notif.error_message = str(exc)[:500]
        db.session.add(email_notif)
        results.append(email_notif)

    # 3. Optional n8n Webhook trigger
    webhook_url = current_app.config.get("N8N_WEBHOOK_URL", "")
    if current_app.config.get("ENABLE_N8N_WEBHOOK") and webhook_url:
        wh_notif = Notification(
            user_id=user.id if user else None,
            order_id=order.id if order else None,
            message_type=message_type,
            channel="n8n_webhook",
            recipient=webhook_url,
            subject=subject,
            body=body,
            status="pending",
        )
        payload = {
            "event": message_type,
            "timestamp": _utcnow().isoformat(),
            "subject": subject,
            "body": body,
            "recipient_email": target_email,
            "order_code": order.order_code if order else None,
            "current_status": order.status.label if order and order.status else None,
            "total_estimate": float(order.total_estimate) if order else None,
            "meta": extra_payload or {},
        }
        headers = {"Content-Type": "application/json"}
        secret = current_app.config.get("N8N_WEBHOOK_SECRET", "")
        if secret:
            headers["X-MetalWorks-Secret"] = secret
        try:
            resp = requests.post(webhook_url, data=json.dumps(payload), headers=headers, timeout=8)
            if 200 <= resp.status_code < 300:
                wh_notif.status = "sent"
                wh_notif.sent_at = _utcnow()
            else:
                wh_notif.status = "failed"
                wh_notif.error_message = f"HTTP {resp.status_code}: {resp.text[:300]}"
        except Exception as exc:
            wh_notif.status = "failed"
            wh_notif.error_message = str(exc)[:500]
        db.session.add(wh_notif)
        results.append(wh_notif)

    return results
