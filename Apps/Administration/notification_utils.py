import logging
import os
import base64
from email.mime.image import MIMEImage
from django.core.mail import EmailMultiAlternatives
from django.conf import settings
from django.template.loader import render_to_string
from Apps.Administration.services.bulksms import send_sms

logger = logging.getLogger(__name__)

def mask_phone(phone):
    """
    Mask phone number: e.g. '9823456781' -> '982******1'
    """
    if not phone:
        return "N/A"
    clean_phone = str(phone).strip()
    if len(clean_phone) <= 4:
        return clean_phone
    # First 3 chars, middle masked with *, last 1 char visible
    prefix = clean_phone[:3]
    suffix = clean_phone[-1]
    masked_count = len(clean_phone) - 4
    return f"{prefix}{'*' * masked_count}{suffix}"

def mask_email(email):
    """
    Mask email address: e.g. 'pawkumarsingh@gmail.com' -> 'paw*************h@gmail.com'
    """
    if not email:
        return "N/A"
    email = str(email).strip()
    if "@" not in email:
        return email
    username, domain = email.split("@", 1)
    if len(username) <= 4:
        masked_user = username[0] + ("*" * (len(username) - 1))
    else:
        # First 3 characters, middle masked with *, last 1 character visible
        prefix = username[:3]
        suffix = username[-1]
        masked_count = len(username) - 4
        return f"{prefix}{'*' * masked_count}{suffix}@{domain}"
    return f"{masked_user}@{domain}"

def notify_agent_on_inquiry(property_obj, customer_name, customer_email, customer_phone, customer_message):
    seller = getattr(property_obj, 'seller', None)
    if not seller:
        print(f"[NOTIFICATION] Property {property_obj.id} has no seller assigned.")
        return

    agent_email = seller.email
    agent_phone = getattr(getattr(seller, 'agent_profile', None), 'phone', None)
    agent_name = seller.get_full_name() or seller.username
    property_title = property_obj.title

    masked_customer_phone = mask_phone(customer_phone)
    masked_customer_email = mask_email(customer_email)


    # Pre-build the simple message used in both webpush and in-app notification
    _c_name = customer_name.strip() if customer_name else "A customer"
    simple_message = f"{_c_name} sent an inquiry on your property '{property_title}'."

    # 4. Web Push Notification to Agent's Mobile / Browser
    try:
        from pywebpush import webpush, WebPushException
        from Apps.Administration.models import WebPushSubscription
        import json

        subscriptions = WebPushSubscription.objects.filter(user=seller)
        if subscriptions.exists():
            payload = json.dumps({
                'title': f"New Inquiry: {property_title}",
                'body': simple_message,
                'icon': 'https://hhectare.com/static/img/logo.png',
                'url': '/agent/leads/',
                'tag': f"inquiry-{property_obj.id}"
            })

            from urllib.parse import urlparse

            vapid_priv = getattr(settings, 'VAPID_PRIVATE_KEY', None)

            for sub in subscriptions:
                try:
                    parsed_endpoint = urlparse(sub.endpoint)
                    device_claims = {
                        'sub': f"mailto:{getattr(settings, 'VAPID_ADMIN_EMAIL', 'admin@hhectare.com')}",
                        'aud': f"{parsed_endpoint.scheme}://{parsed_endpoint.netloc}"
                    }
                    sub_info = {
                        'endpoint': sub.endpoint,
                        'keys': {
                            'p256dh': sub.p256dh,
                            'auth': sub.auth
                        }
                    }
                    webpush(
                        subscription_info=sub_info,
                        data=payload,
                        vapid_private_key=vapid_priv,
                        vapid_claims=device_claims
                    )
                    print(f"[WEBPUSH SENT TO AGENT DEVICE]: {sub.endpoint[:40]}...")
                except WebPushException as ex:
                    print(f"[WEBPUSH FAILED FOR DEVICE]: {ex}")
                    if ex.response and ex.response.status_code in (404, 410):
                        sub.delete()
        else:
            print(f"[WEBPUSH SKIPPED]: No mobile/browser push subscription registered for agent {seller.username}.")
    except Exception as e:
        print(f"[WEBPUSH ERROR]: {e}")

    print("==================================================")


    print("[AGENT NOTIFICATION TRIGGERED]")
    print(f"Property: {property_title} (ID: {property_obj.id})")
    print(f"Agent: {agent_name} | Email: {agent_email} | Phone: {agent_phone}")
    print(f"Customer: {customer_name} | Phone: {masked_customer_phone} | Email: {masked_customer_email}")
    print(f"Message: {customer_message}")

    # 1. Send Email Notification to Agent
    if agent_email:
        subject = f"New Inquiry Received for {property_title}"

        # Plain text fallback
        plain_message = (
            f"Hello {agent_name},\n\n"
            f"You have received a new inquiry on your property listing: '{property_title}'.\n\n"
            f"Inquiry Details:\n"
            f"- Customer Name: {customer_name or 'N/A'}\n"
            f"- Phone Number: {masked_customer_phone}\n"
            f"- Email: {masked_customer_email}\n"
            f"- Message: {customer_message or 'N/A'}\n\n"
            f"Please log in to your dashboard to view and manage this lead.\n\n"
            f"Regards,\nHhectare Team"
        )

        try:
            domain = getattr(settings, 'SITE_DOMAIN', '127.0.0.1:8000')
            protocol = 'https' if getattr(settings, 'SECURE_SSL_REDIRECT', False) else 'http'
            dashboard_url = f"{protocol}://{domain}/dashboard/"

            html_message = render_to_string('emails/inquiry_notification_agent.html', {
                'agent_name': agent_name,
                'property_title': property_title,
                'customer_name': customer_name,
                'customer_email': masked_customer_email,
                'customer_phone': masked_customer_phone,
                'customer_message': customer_message,
                'dashboard_url': dashboard_url,
            })
        except Exception as e:
            print(f"[HTML TEMPLATE ERROR]: {e}")
            html_message = None

        try:
            from_email = getattr(settings, 'DEFAULT_FROM_EMAIL', 'noreply@hhectare.com')
            msg = EmailMultiAlternatives(
                subject=subject,
                body=plain_message,
                from_email=from_email,
                to=[agent_email]
            )

            if html_message:
                msg.attach_alternative(html_message, "text/html")

            msg.send(fail_silently=False)
            print(f"[EMAIL SENT TO AGENT]: {agent_email}")
        except Exception as e:
            print(f"[EMAIL FAILED]: {e}")
    else:
        print(f"[EMAIL SKIPPED]: Agent {seller.username} has no email.")

    # 2. Send SMS Notification to Agent
    if agent_phone:
        sms_text = (
            f"New property inquiry for '{property_title}' from {customer_name or 'Customer'}. "
            f"Phone: {masked_customer_phone}. Check your agent dashboard. - Hhectare"
        )
        try:
            result = send_sms(agent_phone, sms_text)
            print(f"[SMS RESULT FOR AGENT {agent_phone}]: {result}")
        except Exception as e:
            print(f"[SMS FAILED]: {e}")
    else:
        print(f"[SMS SKIPPED]: Agent {seller.username} has no phone.")

    # 3. In-App Dashboard Notification for Agent (Facebook-style notification)
    try:
        from Apps.Administration.models import Notification
        # simple_message already defined above
        
        notification = Notification.objects.create(
            title=simple_message,
            message=simple_message,
            notification_type='info',
            is_active=True,
            created_by=seller
        )
        notification.target_users.add(seller)
        print(f"[IN-APP NOTIFICATION CREATED FOR AGENT {seller.username}]: {simple_message}")
    except Exception as e:
        print(f"[IN-APP NOTIFICATION FAILED]: {e}")

    print("==================================================")


def notify_customer_on_property_inquiry(inquiry, event='submitted'):
    """Create an in-app customer alert for an inquiry event."""
    customer = inquiry.customer
    if not customer:
        return

    property_title = inquiry.related_property.title if inquiry.related_property else 'a property'
    agent_user = inquiry.agent_profile.user if inquiry.agent_profile_id else None

    if event == 'viewed':
        title = f"Your inquiry on '{property_title}' was viewed"
        agent_name = (agent_user.get_full_name() or agent_user.username) if agent_user else 'The property advisor'
        message = f"{agent_name} viewed your inquiry."
        created_by = agent_user
    else:
        title = f"Inquiry submitted: {property_title}"
        agent_name = (agent_user.get_full_name() or agent_user.username) if agent_user else 'the property advisor'
        message = f"Your inquiry was sent to {agent_name}. Reference: {inquiry.enquiry_id}."
        created_by = customer

    try:
        from Apps.Administration.models import Notification

        notification = Notification.objects.create(
            title=title,
            message=message,
            notification_type='info',
            is_active=True,
            created_by=created_by,
        )
        notification.target_users.add(customer)
    except Exception as exc:
        print(f"[CUSTOMER INQUIRY NOTIFICATION FAILED]: {exc}")
