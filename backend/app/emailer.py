"""Order notification emails via Resend API or SMTP (optional; never blocks order storage)."""

from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage

import httpx

from config import Settings

logger = logging.getLogger("jyoti.emailer")


def _send_resend(api_key: str, from_addr: str, to_addr: str, subject: str, body: str) -> None:
    resp = httpx.post(
        "https://api.resend.com/emails",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={"from": from_addr, "to": [to_addr], "subject": subject, "text": body},
        timeout=10.0,
    )
    resp.raise_for_status()


def _send_smtp(settings: Settings, to_addr: str, subject: str, body: str) -> None:
    msg = EmailMessage()
    msg["From"] = settings.smtp_from
    msg["To"] = to_addr
    msg["Subject"] = subject
    msg.set_content(body)
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as server:
        if settings.smtp_user and settings.smtp_password:
            server.starttls()
            server.login(settings.smtp_user, settings.smtp_password)
        server.send_message(msg)


def compose_order_emails(order_dict: dict) -> tuple[str, str, str, str]:
    """Build (owner_subject, owner_body, customer_subject, customer_body) without side effects."""
    ref = order_dict.get("reference") or order_dict["id"]
    payment_id = order_dict.get("razorpay_payment_id")
    item_lines = "\n".join(
        f"- {it['name']} x {it['qty']} = INR {it['line_total']}"
        for it in order_dict["items"]
    )
    payment_note = (
        f"Payment Status: Paid (Payment ID: {payment_id})\n"
        if payment_id
        else "Payment Status: Order Request (no online payment taken)\n"
    )
    owner_subject = f"New JyotishGPT Order {ref} (INR {order_dict['total']})"
    owner_body = (
        f"Reference: {ref}\n"
        f"Order ID: {order_dict['id']}\n"
        f"Status: {order_dict['status']}\n"
        f"{payment_note}"
        f"Total: INR {order_dict['total']}\n"
        f"Language: {order_dict['language']}\n\n"
        f"Items:\n{item_lines}\n\n"
        f"Customer: {order_dict['name']}\n"
        f"Phone: {order_dict['phone']}\n"
        f"Email: {order_dict['email']}\n"
        f"Address: {order_dict['address']}\n"
    )
    cust_subject = f"JyotishGPT Order Confirmation - {ref}"
    if payment_id:
        cust_footer = (
            f"Payment received (Payment ID: {payment_id}).\n"
            "We will prepare your order and share dispatch updates shortly.\n"
        )
    else:
        cust_footer = (
            "No payment is taken online. We will contact you to confirm your order and delivery.\n"
        )
    cust_body = (
        f"Thank you for your order (Reference: {ref}).\n\n"
        f"Items:\n{item_lines}\n"
        f"Total: INR {order_dict['total']}\n\n"
        f"{cust_footer}"
    )
    return owner_subject, owner_body, cust_subject, cust_body


def send_order_emails(order_dict: dict, settings: Settings) -> bool:
    """Send owner notification and customer confirmation.
    Logs only non-PII reference when email is not configured."""
    ref = order_dict.get("reference") or order_dict["id"]
    has_resend = bool(settings.resend_api_key)
    has_smtp = bool(settings.smtp_host)
    if not (has_resend or has_smtp) or not settings.owner_email:
        logger.info("Order %s stored; email notification skipped (email provider not configured).", ref)
        return False

    owner_subject, owner_body, cust_subject, cust_body = compose_order_emails(order_dict)

    try:
        if has_resend:
            _send_resend(settings.resend_api_key, settings.smtp_from, settings.owner_email, owner_subject, owner_body)
            _send_resend(settings.resend_api_key, settings.smtp_from, order_dict["email"], cust_subject, cust_body)
        else:
            _send_smtp(settings, settings.owner_email, owner_subject, owner_body)
            _send_smtp(settings, order_dict["email"], cust_subject, cust_body)
        logger.info("Order %s notification dispatched.", ref)
        return True
    except Exception:
        logger.warning("Order %s stored; email delivery failed.", ref)
        return False
