"""
dubizzle_parser.py
============================================================
Lightweight, 100% free background script to parse incoming 
Dubizzle lead emails via IMAP and push them to the CRM webhook.

Run:
  python dubizzle_parser.py
"""

import os
import re
import time
import imaplib
import email
from email.header import decode_header
import requests
from dotenv import load_dotenv

load_dotenv()

# IMAP Configuration (e.g., Gmail, Outlook, cPanel)
IMAP_HOST = os.getenv("IMAP_HOST", "imap.gmail.com")
IMAP_PORT = int(os.getenv("IMAP_PORT", "993"))
IMAP_USER = os.getenv("IMAP_USER", "")
IMAP_PASS = os.getenv("IMAP_PASS", "")  # Use App Password for Gmail

# CRM Integration Webhook URL
WEBHOOK_URL = os.getenv("DUBIZZLE_WEBHOOK_URL", "")

POLL_INTERVAL = int(os.getenv("EMAIL_POLL_INTERVAL", "60"))  # Check every 60 seconds

def clean_phone(phone_str):
    """Normalize phone number to digits only."""
    return re.sub(r"\D", "", phone_str)

def parse_dubizzle_email(body_text):
    """
    Parse Dubizzle lead emails to extract Name, Phone, and Email.
    Adapt regex patterns to match the typical Dubizzle email format.
    """
    lead_data = {}
    
    # Try parsing Name
    name_match = re.search(r"Name:\s*(.*)", body_text, re.IGNORECASE)
    if name_match:
        lead_data['name'] = name_match.group(1).strip()
        
    # Try parsing Phone
    phone_match = re.search(r"Phone:\s*([\d\s+-]+)", body_text, re.IGNORECASE)
    if phone_match:
        lead_data['phone'] = clean_phone(phone_match.group(1))
        
    # Try parsing Email
    email_match = re.search(r"Email:\s*([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})", body_text, re.IGNORECASE)
    if email_match:
        lead_data['email'] = email_match.group(1).strip()
        
    # Fallback to general text scan if format varies
    if not lead_data.get('phone'):
        # Search for UAE phone numbers as fallback
        phone_fallback = re.search(r"(?:\+971|00971|0)?(?:50|51|52|54|55|56|58)\d{7}", body_text)
        if phone_fallback:
            lead_data['phone'] = clean_phone(phone_fallback.group(0))

    return lead_data

def check_emails():
    if not IMAP_USER or not IMAP_PASS or not WEBHOOK_URL:
        print("❌ IMAP credentials or Webhook URL missing in .env")
        return

    try:
        # Connect to server
        mail = imaplib.IMAP4_SSL(IMAP_HOST, IMAP_PORT)
        mail.login(IMAP_USER, IMAP_PASS)
        mail.select("inbox")
        
        # Search for unread emails from Dubizzle
        # Dubizzle emails usually come from 'no-reply@dubizzle.com' or contain 'dubizzle'
        status, messages = mail.search(None, '(UNSEEN FROM "dubizzle")')
        if status != "OK":
            return

        email_ids = messages[0].split()
        if not email_ids:
            return

        print(f"📧 Found {len(email_ids)} unread Dubizzle emails. Parsing...")

        for e_id in email_ids:
            res, msg_data = mail.fetch(e_id, "(RFC822)")
            if res != "OK":
                continue
                
            for response_part in msg_data:
                if not isinstance(response_part, tuple):
                    continue
                    
                msg = email.message_from_bytes(response_part[1])
                
                # Get Subject
                subject, encoding = decode_header(msg["Subject"])[0]
                if isinstance(subject, bytes):
                    subject = subject.decode(encoding or "utf-8", errors="ignore")
                
                # Extract Email Body
                body = ""
                if msg.is_multipart():
                    for part in msg.walk():
                        content_type = part.get_content_type()
                        content_disposition = str(part.get("Content-Disposition"))
                        if content_type == "text/plain" and "attachment" not in content_disposition:
                            payload = part.get_payload(decode=True)
                            body = payload.decode("utf-8", errors="ignore")
                            break
                else:
                    body = msg.get_payload(decode=True).decode("utf-8", errors="ignore")

                # Parse lead data
                lead = parse_dubizzle_email(body)
                
                if lead.get('phone'):
                    # Push to CRM Webhook
                    payload = {
                        "phone": lead['phone'],
                        "name": lead.get('name', 'Dubizzle Lead'),
                        "email": lead.get('email', ''),
                        "source": "dubizzle",
                        "notes": f"Automated import from email subject: {subject}"
                    }
                    
                    try:
                        resp = requests.post(WEBHOOK_URL, json=payload, timeout=10)
                        if resp.status_code in (200, 201):
                            print(f"✅ Successfully imported: {lead['phone']} ({lead.get('name')})")
                            # Mark email as read
                            mail.store(e_id, '+FLAGS', '\\Seen')
                        else:
                            print(f"⚠️ CRM Webhook rejected lead: {resp.status_code} - {resp.text}")
                    except Exception as req_err:
                        print(f"❌ Failed to send request to CRM: {req_err}")
                else:
                    print(f"⚠️ Could not parse phone number from email subject: '{subject}'")

        mail.logout()
    except Exception as e:
        print(f"❌ Error checking emails: {e}")

if __name__ == "__main__":
    print(f"🤖 Dubizzle Email Parser started. Checking inbox every {POLL_INTERVAL} seconds...")
    while True:
        check_emails()
        time.sleep(POLL_INTERVAL)
