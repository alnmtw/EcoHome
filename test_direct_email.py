import os
import smtplib
from email.message import EmailMessage
from dotenv import load_dotenv

load_dotenv()

def send_pickup_status_email(user_email: str, user_name: str, status: str):
    smtp_server = os.getenv("SMTP_SERVER")
    smtp_port = os.getenv("SMTP_PORT", "587")
    smtp_user = os.getenv("SMTP_USER")
    smtp_password = os.getenv("SMTP_PASSWORD")

    print(f"SMTP Config: Server={smtp_server}, Port={smtp_port}, User={smtp_user}, Pass loaded={'yes' if smtp_password else 'no'}")

    if not smtp_server or "your_email" in smtp_user:
        print(f"[WARN] SMTP Not Configured. Simulated sending status email to {user_email} for status {status}")
        return

    try:
        msg = EmailMessage()
        if status == "In Progress":
            subject = "Your EcoHome Pickup is on the way!"
            body = f"Hello {user_name},\n\nYour waste pickup is currently out for pickup. Our driver is on the way.\n\nThank you for using EcoHome!"
        elif status == "Completed":
            subject = "Your EcoHome Pickup is completed!"
            body = f"Hello {user_name},\n\nYour waste pickup has been successfully completed and confirmed by our driver.\n\nThank you for using EcoHome!"
        else:
            print("Invalid status")
            return

        msg["Subject"] = subject
        msg["From"] = smtp_user
        msg["To"] = user_email
        msg.set_content(body)

        with smtplib.SMTP(smtp_server, int(smtp_port)) as server:
            server.starttls()
            server.login(smtp_user, smtp_password)
            server.send_message(msg)
            
        print(f"[SUCCESS] Status update email sent to {user_email}")
    
    except Exception as e:
        print(f"[ERROR] Email Failed: {e}")

send_pickup_status_email("ecohomekerala@gmail.com", "Alan", "In Progress")
send_pickup_status_email("ecohomekerala@gmail.com", "Alan", "Completed")
