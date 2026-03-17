from fastapi import FastAPI, HTTPException, Depends, status, File, UploadFile, Form, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from typing import List, Optional
from datetime import date, datetime
from bson import ObjectId
import random
import string
import smtplib
from email.message import EmailMessage
import os
from pathlib import Path
from dotenv import load_dotenv

# ✅ AUTH IMPORTS
from app.auth import get_current_user, create_access_token, verify_password, get_password_hash

# ✅ IMPORT DB
from app.database.connection import (
    user_collection, pickup_collection, ward_collection, 
    report_collection, contact_collection, verification_collection, 
    locality_collection, config_collection
)
from app.routes import payment

load_dotenv()

app = FastAPI()

# ================= 🛡️ CORS FIX =================
origins = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "*"
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"]
)

# ================= 📁 STATIC FILES =================
UPLOAD_DIR = Path("backend/uploads")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/api/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")

# ================= MODELS =================
class LoginRequest(BaseModel):
    email: str
    password: str

class LoginResponse(BaseModel):
    token: str
    role: str
    email: str

class RegisterRequest(BaseModel):
    email: str
    password: str
    role: str
    ward: Optional[str] = None 
    locality: Optional[str] = None
    otp: Optional[str] = None

class VerifyRequest(BaseModel):
    email: str
    type: str = "register" # register or reset

class ResetPasswordRequest(BaseModel):
    email: str
    otp: str
    new_password: str 

class SystemConfig(BaseModel):
    driver_commission: float = 15.0

class ProfileUpdate(BaseModel): 
    name: str
    phone: str
    address: str
    ward: Optional[str] = None
    locality: Optional[str] = None
    email: Optional[str] = None 

class AdminUserUpdate(BaseModel):
    locality: Optional[str] = None

class UserOut(BaseModel):
    id: str
    email: str
    role: str
    active: bool
    ward: Optional[str] = None
    locality: Optional[str] = None
    name: Optional[str] = None    
    phone: Optional[str] = None   
    address: Optional[str] = None
    approval_status: Optional[str] = None
    license_url: Optional[str] = None
    resume_url: Optional[str] = None 

class LocalityCreate(BaseModel):
    name: str
    pincode: str

class LocalityOut(BaseModel):
    id: str
    name: str
    pincode: str

class WardCreate(BaseModel):
    name: str
    area_code: str
    locality: str

class WardUpdate(BaseModel):
    name: Optional[str] = None
    area_code: Optional[str] = None
    locality: Optional[str] = None
    status: Optional[str] = None

class WardOut(BaseModel):
    id: str
    name: str
    area_code: str
    locality: Optional[str] = None
    status: str = "active"

class PickupRequestCreate(BaseModel):
    address: str
    waste_type: str
    preferred_date: date
    notes: Optional[str] = None
    user_type: str
    is_recurring: bool = False

class PickupRequestOut(BaseModel):
    id: str
    email: str
    address: str
    waste_type: str
    preferred_date: str | date
    notes: Optional[str] = None
    status: str
    payment_status: str
    driver_email: Optional[str] = None
    ward: Optional[str] = None
    is_recurring: bool = False
    commission_earned: Optional[float] = 0.0
    name: Optional[str] = None
    phone: Optional[str] = None

class ReportCreate(BaseModel):
    ward: str
    description: str
    location: str

class ContactCreate(BaseModel):
    subject: str
    message: str

class PublicContactCreate(BaseModel):
    name: str
    email: str
    phone: str
    message: str

class ContactOut(BaseModel):
    id: str
    email: str
    name: Optional[str] = None
    phone: Optional[str] = None
    subject: Optional[str] = None
    message: str
    created_at: str
    status: Optional[str] = "Pending"

class UserActiveUpdate(BaseModel):
    active: bool

class DriverAssign(BaseModel):
    driver_email: str

class PickupStatusUpdate(BaseModel):
    status: str

class ReplyCreate(BaseModel):
    reply_message: str

# ================= HELPERS =================
def oid(s):
    return ObjectId(s)

def user_out(u):
    return {
        "id": str(u["_id"]),
        "email": u["email"],
        "role": u["role"],
        "active": u.get("active", True),
        "ward": u.get("ward"),
        "locality": u.get("locality"),
        "name": u.get("name"),
        "phone": u.get("phone"),
        "address": u.get("address"),
        "approval_status": u.get("approval_status"),
        "license_url": u.get("license_url"),
        "resume_url": u.get("resume_url")
    }

def locality_out(l):
    return {
        "id": str(l["_id"]),
        "name": l["name"],
        "pincode": l["pincode"]
    }

def ward_out(w):
    return {
        "id": str(w["_id"]),
        "name": w["name"],
        "area_code": w["area_code"],
        "locality": w.get("locality")
    }

def pickup_out(p):
    return {
        "id": str(p["_id"]),
        "email": p["email"],
        "address": p["address"],
        "waste_type": p["waste_type"],
        "preferred_date": p.get("preferred_date") if isinstance(p.get("preferred_date"), str) else p.get("preferred_date", "").isoformat() if p.get("preferred_date") else None,
        "notes": p.get("notes"),
        "status": p.get("status", "Pending"),
        "payment_status": p.get("payment_status", "unpaid"),
        "driver_email": p.get("driver_email"),
        "ward": p.get("ward"),
        "is_recurring": p.get("is_recurring", False),
        "commission_earned": p.get("commission_earned", 0.0),
        "name": p.get("name"),
        "phone": p.get("phone")
    }

# ================= AUTH ROUTES =================
@app.post("/api/auth/send-otp")
def send_otp(req: VerifyRequest):
    # Check if user exists for registration (should NOT exist)
    if req.type == "register" and user_collection.find_one({"email": req.email, "status": {"$ne": "trash"}}):
        raise HTTPException(400, "Email already registered")

    # Check if user exists for reset (SHOULD exist and not be trashed)
    if req.type == "reset" and not user_collection.find_one({"email": req.email, "status": {"$ne": "trash"}}):
        raise HTTPException(404, "Email not found")

    code = "".join(random.choices(string.digits, k=6))
    
    # Upsert code
    verification_collection.update_one(
        {"email": req.email, "type": req.type},
        {"$set": {"code": code, "created_at": datetime.utcnow()}},
        upsert=True
    )
    
    # --- SEND EMAIL LOGIC ---
    smtp_server = os.getenv("SMTP_SERVER")
    smtp_port = os.getenv("SMTP_PORT")
    smtp_user = os.getenv("SMTP_USER")
    smtp_password = os.getenv("SMTP_PASSWORD")

    if not smtp_server or "your_email" in smtp_user:
        print(f"[WARN] SMTP Not Configured. Simulated OTP: {code}")
        return {"message": "SMTP not configured. Check console for OTP."}

    try:
        msg = EmailMessage()
        msg["Subject"] = "Your Verification Code - EcoHome"
        msg["From"] = smtp_user
        msg["To"] = req.email
        msg.set_content(f"Hello,\n\nYour EcoHome verification code is: {code}\n\nThis code expires in 10 minutes.\n\nRegards,\nThe EcoHome Team")

        html_content = f"""\
        <html>
          <body style="font-family: 'Helvetica Neue', Helvetica, Arial, sans-serif; line-height: 1.6; color: #333333; max-width: 600px; margin: 0 auto; padding: 20px; background-color: #f4f7f6;">
            <div style="background-color: #ffffff; border-radius: 12px; overflow: hidden; box-shadow: 0 4px 15px rgba(0,0,0,0.05); border: 1px solid #eef2f5;">
              
              <!-- Header -->
              <div style="background: linear-gradient(135deg, #198754 0%, #2e7d32 100%); padding: 30px 20px; text-align: center;">
                <h2 style="color: #ffffff; margin: 0; font-size: 26px; font-weight: bold; letter-spacing: 0.5px;">EcoHome Verification</h2>
              </div>
              
              <!-- Body -->
              <div style="padding: 40px 30px;">
                <p style="font-size: 16px; margin-top: 0; color: #333333;">Welcome to <strong style="color: #198754;">EcoHome</strong>!</p>
                <p style="font-size: 16px; color: #555555; margin-bottom: 25px;">Please use the verification code below to securely complete your registration or login process.</p>
                
                <!-- Code Box -->
                <div style="text-align: center; margin: 40px 0;">
                  <div style="background-color: #f8faf9; padding: 25px 40px; border-radius: 8px; border: 2px dashed #a2e9c1; display: inline-block;">
                    <span style="font-size: 42px; font-weight: 800; color: #198754; letter-spacing: 12px; margin: 0;">{code}</span>
                  </div>
                </div>
                
                <div style="margin-top: 40px; padding-top: 25px; border-top: 1px solid #eeeeee;">
                  <h4 style="margin: 0 0 10px 0; font-size: 14px; color: #888888; text-transform: uppercase; letter-spacing: 0.5px;">Security Notice</h4>
                  <div style="background-color: #fff5f5; padding: 15px; border-radius: 6px; border-left: 4px solid #e53e3e;">
                    <p style="color: #c53030; font-size: 14px; font-weight: bold; margin: 0 0 5px 0;">⏳ This code securely expires in 10 minutes.</p>
                    <p style="font-size: 13px; color: #666666; margin: 0;">If you did not request this verification code, you can safely ignore this email.</p>
                  </div>
                </div>
                
                <!-- Footer Info -->
                <p style="margin-top: 45px; font-size: 15px; color: #555555;">Best Regards,<br><strong style="color: #198754;">The EcoHome Team</strong></p>
              </div>
            </div>
            
            <!-- Bottom Footer -->
            <div style="text-align: center; margin-top: 25px; font-size: 12px; color: #999999;">
              <p style="margin: 0;">&copy; {datetime.utcnow().year} EcoHome App Platform. All rights reserved.</p>
              <p style="margin: 5px 0 0 0;">Confidential & Secure Automated Message</p>
            </div>
          </body>
        </html>
        """
        msg.add_alternative(html_content, subtype='html')

        with smtplib.SMTP(smtp_server, int(smtp_port)) as server:
            server.starttls()
            server.login(smtp_user, smtp_password)
            server.send_message(msg)
            
        print(f"[SUCCESS] OTP sent to {req.email}")
        return {"message": "OTP sent to email successfully"}
    
    except Exception as e:
        print(f"[ERROR] Email Failed: {e}")
        raise HTTPException(500, f"Failed to send email: {str(e)}")

@app.post("/api/auth/register", response_model=LoginResponse)
def register(user: RegisterRequest):
    if user.role not in ["citizen", "commercial"]:
        raise HTTPException(status_code=403, detail="Public registration restricted to Citizens and Commercial users.")

    if user_collection.find_one({"email": user.email, "status": {"$ne": "trash"}}):
        raise HTTPException(status_code=400, detail="Email already registered")
    
    # 🔒 Verify OTP
    if not user.otp:
        raise HTTPException(400, "OTP is required")
        
    record = verification_collection.find_one({"email": user.email, "type": "register"})
    if not record or record["code"] != user.otp:
        raise HTTPException(400, "Invalid or expired OTP")

    # Cleanup OTP
    verification_collection.delete_one({"_id": record["_id"]})
    
    hashed_password = get_password_hash(user.password)
    user_doc = {
        "email": user.email,
        "password": hashed_password,
        "role": user.role,
        "active": True,
        "ward": user.ward,
        "locality": user.locality,
        "created_at": datetime.utcnow()
    }
    user_collection.insert_one(user_doc)
    access_token = create_access_token({"sub": user.email, "role": user.role})
    return {"token": access_token, "role": user.role, "email": user.email}

@app.post("/api/auth/register-driver")
async def register_driver(
    email: str = Form(...),
    password: str = Form(...),
    locality: str = Form(...),
    otp: str = Form(...),
    license: UploadFile = File(...),
    resume: UploadFile = File(...)
):
    if user_collection.find_one({"email": email, "status": {"$ne": "trash"}}):
        raise HTTPException(status_code=400, detail="Email already registered")
    
    # 🔒 Verify OTP
    record = verification_collection.find_one({"email": email, "type": "register"})
    if not record or record["code"] != otp:
        raise HTTPException(400, "Invalid or expired OTP")

    # Cleanup OTP
    verification_collection.delete_one({"_id": record["_id"]})

    # Save Files
    drivers_dir = UPLOAD_DIR / "drivers"
    drivers_dir.mkdir(parents=True, exist_ok=True)
    
    # Secure filenames
    license_ext = license.filename.split('.')[-1] if '.' in license.filename else 'pdf'
    resume_ext = resume.filename.split('.')[-1] if '.' in resume.filename else 'pdf'
    
    # Use email to create unique names
    safe_email = email.replace('@', '_').replace('.', '_')
    license_filename = f"{safe_email}_license_{ObjectId()}.{license_ext}"
    resume_filename = f"{safe_email}_resume_{ObjectId()}.{resume_ext}"
    
    license_path = drivers_dir / license_filename
    resume_path = drivers_dir / resume_filename
    
    with open(license_path, "wb") as buffer:
        buffer.write(await license.read())
        
    with open(resume_path, "wb") as buffer:
        buffer.write(await resume.read())
        
    license_url = f"/api/uploads/drivers/{license_filename}"
    resume_url = f"/api/uploads/drivers/{resume_filename}"

    hashed_password = get_password_hash(password)
    user_doc = {
        "email": email,
        "password": hashed_password,
        "role": "driver",
        "active": False,  # Pending approval
        "approval_status": "pending",
        "locality": locality,
        "license_url": license_url,
        "resume_url": resume_url,
        "created_at": datetime.utcnow()
    }
    user_collection.insert_one(user_doc)
    return {"message": "Driver registered successfully. Pending admin approval."}

@app.post("/api/auth/reset-password")
def reset_password(req: ResetPasswordRequest):
    record = verification_collection.find_one({"email": req.email, "type": "reset"})
    if not record or record["code"] != req.otp:
        raise HTTPException(400, "Invalid or expired OTP")

    hashed = get_password_hash(req.new_password)
    user_collection.update_one({"email": req.email}, {"$set": {"password": hashed}})
    verification_collection.delete_one({"_id": record["_id"]})
    return {"message": "Password reset successfully"}

@app.post("/api/auth/login", response_model=LoginResponse)
def login(user: LoginRequest):
    db_user = user_collection.find_one({"email": user.email})
    if not db_user:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    if not verify_password(user.password, db_user["password"]):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    
    if not db_user.get("active", True):
        raise HTTPException(status_code=403, detail="Account is disabled")

    access_token = create_access_token({"sub": db_user["email"], "role": db_user["role"]})
    return {"token": access_token, "role": db_user["role"], "email": db_user["email"]}

# ================= SUPPORT ROUTES =================
def send_support_email(user_email: str, name: str, subject: str, message: str, is_public: bool = False, phone: str = None):
    smtp_server = os.getenv("SMTP_SERVER")
    smtp_port = os.getenv("SMTP_PORT")
    smtp_user = os.getenv("SMTP_USER")
    smtp_password = os.getenv("SMTP_PASSWORD")

    if not smtp_server or "your_email" in smtp_user:
        print(f"[WARN] SMTP Not Configured. Simulated sending support email.")
        return

    try:
        # Email to Admin/Support Team
        msg_to_admin = EmailMessage()
        msg_to_admin["Subject"] = f"New Support Ticket: {subject}"
        msg_to_admin["From"] = smtp_user
        msg_to_admin["To"] = smtp_user # Send to self/admin team
        admin_body = f"New support query received.\n\nFrom: {name} ({user_email})\n"
        if phone:
            admin_body += f"Phone: {phone}\n"
        admin_body += f"\nMessage:\n{message}\n"
        msg_to_admin.set_content(admin_body)

        # Confirmation Email to User
        msg_to_user = EmailMessage()
        msg_to_user["Subject"] = "EcoHome Support: We received your request"
        msg_to_user["From"] = smtp_user
        msg_to_user["To"] = user_email
        user_body = f"Hello {name},\n\nThank you for contacting EcoHome. We have received your message regarding '{subject}'. Our support team is reviewing it and will get back to you shortly.\n\nYour message:\n{message}\n\nBest regards,\nEcoHome Support Team"
        msg_to_user.set_content(user_body)

        with smtplib.SMTP(smtp_server, int(smtp_port)) as server:
            server.starttls()
            server.login(smtp_user, smtp_password)
            server.send_message(msg_to_admin)
            server.send_message(msg_to_user)
            
        print(f"[SUCCESS] Support emails sent for {user_email}")
    
    except Exception as e:
        print(f"[ERROR] Support Email Failed: {e}")

def send_driver_status_email(user_email: str, status: str):
    smtp_server = os.getenv("SMTP_SERVER")
    smtp_port = os.getenv("SMTP_PORT")
    smtp_user = os.getenv("SMTP_USER")
    smtp_password = os.getenv("SMTP_PASSWORD")

    if not smtp_server or "your_email" in smtp_user:
        print(f"[WARN] SMTP Not Configured. Simulated sending driver status email to {user_email}.")
        return

    try:
        msg_to_user = EmailMessage()
        subject_status = "Approved" if status == "approved" else "Rejected"
        msg_to_user["Subject"] = f"EcoHome Driver Application {subject_status}"
        msg_to_user["From"] = smtp_user
        msg_to_user["To"] = user_email
        
        user_body = f"Hello,\n\nYour application to become an EcoHome Driver has been {status}.\n"
        if status == "approved":
            user_body += "\nYou can now log in to the EcoHome driver portal to start accepting pickups.\n"
        else:
            user_body += "\nUnfortunately, your application did not meet our requirements at this time. Please contact support if you have any questions.\n"
            
        user_body += "\nBest regards,\nEcoHome Team"
        msg_to_user.set_content(user_body)

        with smtplib.SMTP(smtp_server, int(smtp_port)) as server:
            server.starttls()
            server.login(smtp_user, smtp_password)
            server.send_message(msg_to_user)
            
        print(f"[SUCCESS] Driver status email sent for {user_email}")
    
    except Exception as e:
        print(f"[ERROR] Driver Status Email Failed: {e}")

@app.post("/api/support/public-contact")
def public_contact(contact: PublicContactCreate):
    doc = contact.dict()
    doc["created_at"] = datetime.utcnow().isoformat()
    doc["email"] = doc["email"].lower()
    contact_collection.insert_one(doc)
    
    # Trigger email
    send_support_email(doc["email"], doc["name"], "General Inquiry", doc["message"], True, doc["phone"])
    return {"message": "Message sent successfully"}

def contact_out(c):
    return {
        "id": str(c["_id"]),
        "email": c["email"],
        "name": c.get("name"),
        "phone": c.get("phone"),
        "subject": c.get("subject"),
        "message": c["message"],
        "created_at": c.get("created_at", datetime.utcnow().isoformat()),
        "status": c.get("status", "Pending")
    }

# ================= PROTECTION MIDDLEWARE APPLIED BELOW =================

# ✅ UPDATE PROFILE ROUTE (SECURE)
@app.patch("/api/profile/me")
def update_profile(profile: ProfileUpdate, current_user: dict = Depends(get_current_user)):
    email = current_user["email"]
    
    update_data = {
        "name": profile.name,
        "phone": profile.phone,
        "address": profile.address
    }

    # Handle Ward Update
    if profile.ward:
        update_data["ward"] = profile.ward

    # Handle Email Update
    if profile.email and profile.email != email:
        if user_collection.find_one({"email": profile.email}):
            raise HTTPException(400, "Email already in use")
        update_data["email"] = profile.email

    user_collection.update_one(
        {"email": email},
        {"$set": update_data}
    )
    return {"message": "Profile updated successfully"}

@app.get("/api/profile/me", response_model=UserOut)
def my_profile(current_user: dict = Depends(get_current_user)):
    return user_out(current_user)

# --- LOCALITY ROUTES ---
@app.post("/api/localities", response_model=LocalityOut)
def create_locality(loc: LocalityCreate, current_user: dict = Depends(get_current_user)):
    if current_user["role"] != "admin":
        raise HTTPException(403, "Admins only")
        
    if current_user.get("locality") and current_user.get("locality") != "All":
        raise HTTPException(403, "Only Super Admins can create a new locality")

    if locality_collection.find_one({"name": loc.name}):
        raise HTTPException(400, "Locality already exists")
    
    res = locality_collection.insert_one(loc.dict())
    return locality_out(locality_collection.find_one({"_id": res.inserted_id}))

@app.get("/api/localities", response_model=List[LocalityOut])
def list_localities():
    return [locality_out(l) for l in locality_collection.find()]

@app.patch("/api/localities/{loc_id}", response_model=LocalityOut)
def update_locality(loc_id: str, loc: LocalityCreate, current_user: dict = Depends(get_current_user)):
    if current_user["role"] != "admin":
        raise HTTPException(403, "Admins only")
        
    if current_user.get("locality") and current_user.get("locality") != "All":
        raise HTTPException(403, "Only Super Admins can update a locality")

    existing_loc = locality_collection.find_one({"_id": ObjectId(loc_id)})
    if not existing_loc:
        raise HTTPException(404, "Locality not found")

    # Check for name collision if renaming
    if loc.name != existing_loc["name"]:
        if locality_collection.find_one({"name": loc.name}):
            raise HTTPException(400, "Locality name already exists")
    
    locality_collection.update_one({"_id": ObjectId(loc_id)}, {"$set": loc.dict()})
    return locality_out(locality_collection.find_one({"_id": ObjectId(loc_id)}))

@app.delete("/api/localities/{loc_id}")
def delete_locality(loc_id: str, current_user: dict = Depends(get_current_user)):
    if current_user["role"] != "admin":
        raise HTTPException(403, "Admins only")
        
    if current_user.get("locality") and current_user.get("locality") != "All":
        raise HTTPException(403, "Only Super Admins can delete a locality")
        
    result = locality_collection.delete_one({"_id": ObjectId(loc_id)})
    if result.deleted_count == 0:
        raise HTTPException(404, "Locality not found")
        
    # Optional: Disable or warn about wards that used this locality?
    # For now, simplest approach is just deleting the locality itself.
    return {"message": "Locality deleted successfully"}

# --- WARD ROUTES ---
@app.get("/api/public/wards", response_model=List[WardOut])
def list_public_wards():
    return [ward_out(w) for w in ward_collection.find()]

@app.post("/api/wards", response_model=WardOut)
def create_ward(ward: WardCreate, current_user: dict = Depends(get_current_user)):
    if current_user["role"] != "admin":
        raise HTTPException(403, "Admins only")
        
    admin_loc = current_user.get("locality")
    if admin_loc and admin_loc != "All" and ward.locality != admin_loc:
        raise HTTPException(403, f"Restricted admin can only create wards in locality '{admin_loc}'")
        
    if ward_collection.find_one({"area_code": ward.area_code, "locality": ward.locality}):
        raise HTTPException(400, f"Area code '{ward.area_code}' already exists in locality '{ward.locality}'")
    
    doc = ward.dict()
    doc["status"] = "active"
    res = ward_collection.insert_one(doc)
    return ward_out(ward_collection.find_one({"_id": res.inserted_id}))

@app.get("/api/wards", response_model=List[WardOut])
def list_wards(current_user: dict = Depends(get_current_user)):
    admin_loc = current_user.get("locality")
    match_query = {}
    
    if current_user["role"] == "admin" and admin_loc and admin_loc != "All":
        match_query["locality"] = admin_loc
        
    return [ward_out(w) for w in ward_collection.find(match_query)]

@app.patch("/api/wards/{ward_id}", response_model=WardOut)
def update_ward(ward_id: str, ward: WardUpdate, current_user: dict = Depends(get_current_user)):
    if current_user["role"] != "admin":
        raise HTTPException(403, "Admins only")
    
    update_data = {k: v for k, v in ward.dict().items() if v is not None}
    
    # Needs to check area_code uniqueness within the locality (either the new one being updated, or the existing one)
    existing_ward = ward_collection.find_one({"_id": ObjectId(ward_id)})
    if not existing_ward:
        raise HTTPException(404, "Ward not found")

    admin_loc = current_user.get("locality")
    if admin_loc and admin_loc != "All" and existing_ward.get("locality") != admin_loc:
        raise HTTPException(403, "Cannot modify wards outside your assigned locality")

    new_area_code = update_data.get("area_code", existing_ward.get("area_code"))
    new_locality = update_data.get("locality", existing_ward.get("locality"))

    if new_area_code and new_locality:
        conflict = ward_collection.find_one({"area_code": new_area_code, "locality": new_locality})
        if conflict and str(conflict["_id"]) != ward_id:
            raise HTTPException(400, f"Area code '{new_area_code}' already exists in locality '{new_locality}'")

    if not update_data:
        raise HTTPException(400, "No fields to update")

    result = ward_collection.update_one({"_id": ObjectId(ward_id)}, {"$set": update_data})
        
    return ward_out(ward_collection.find_one({"_id": ObjectId(ward_id)}))

@app.delete("/api/wards/{ward_id}")
def delete_ward(ward_id: str, current_user: dict = Depends(get_current_user)):
    if current_user["role"] != "admin":
        raise HTTPException(403, "Admins only")
        
    existing_ward = ward_collection.find_one({"_id": ObjectId(ward_id)})
    if not existing_ward:
        raise HTTPException(404, "Ward not found")
        
    admin_loc = current_user.get("locality")
    if admin_loc and admin_loc != "All" and existing_ward.get("locality") != admin_loc:
        raise HTTPException(403, "Cannot delete wards outside your assigned locality")
        
    result = ward_collection.delete_one({"_id": ObjectId(ward_id)})
    if result.deleted_count == 0:
        raise HTTPException(404, "Ward not found")
        
    return {"message": "Ward deleted successfully"}

# --- Citizen Routes ---
@app.post("/api/citizen/requests", response_model=PickupRequestOut)
def create_request(req: PickupRequestCreate, current_user: dict = Depends(get_current_user)):
    doc = req.dict()
    doc["email"] = current_user["email"]
    doc["preferred_date"] = req.preferred_date.isoformat()
    doc["status"] = "Pending"
    doc["payment_status"] = "unpaid"
    doc["driver_email"] = None
    doc["ward"] = current_user.get("ward", "Unknown")
    res = pickup_collection.insert_one(doc)
    return pickup_out(pickup_collection.find_one({"_id": res.inserted_id}))

@app.get("/api/citizen/requests", response_model=List[PickupRequestOut])
def list_requests(current_user: dict = Depends(get_current_user)):
    return [pickup_out(d) for d in pickup_collection.find({"email": current_user["email"]})]

@app.delete("/api/citizen/requests/{request_id}")
def delete_request(request_id: str, current_user: dict = Depends(get_current_user)):
    try:
        req = pickup_collection.find_one({"_id": ObjectId(request_id)})
    except:
        raise HTTPException(400, "Invalid Request ID")
    
    if not req:
        raise HTTPException(404, "Request not found")

    if req["email"] != current_user["email"] and current_user["role"] != "admin":
        raise HTTPException(403, "Not authorized to delete this request")

    if req.get("payment_status") == "paid":
        raise HTTPException(400, "Cannot delete a paid request")

    pickup_collection.update_one({"_id": ObjectId(request_id)}, {"$set": {"status": "trash"}})
    return {"message": "Request moved to trash successfully"}

# ✅ REPORT & SUPPORT ROUTES
@app.post("/api/citizen/reports")
def create_report(report: ReportCreate, current_user: dict = Depends(get_current_user)):
    doc = report.dict()
    doc["email"] = current_user["email"]
    report_collection.insert_one(doc)
    return {"message": "Report submitted successfully"}

@app.post("/api/support/contact")
def create_contact(contact: ContactCreate, current_user: dict = Depends(get_current_user)):
    doc = contact.dict()
    doc["email"] = current_user["email"]
    doc["created_at"] = datetime.utcnow().isoformat()
    contact_collection.insert_one(doc)
    name = current_user.get("name", "Citizen")
    send_support_email(doc["email"], name, doc["subject"], doc["message"])
    return {"message": "Message sent successfully"}

# ================= ADMIN CONFIG ENDPOINTS =================
@app.get("/api/admin/config", response_model=SystemConfig)
def get_config(current_user: dict = Depends(get_current_user)):
    if current_user["role"] != "admin":
        raise HTTPException(403, "Admins only")
    
    conf = config_collection.find_one({"_id": "global_settings"})
    if not conf:
        return SystemConfig()
    return SystemConfig(driver_commission=conf.get("driver_commission", 15.0))

@app.patch("/api/admin/config")
def update_config(config: SystemConfig, current_user: dict = Depends(get_current_user)):
    if current_user["role"] != "admin":
        raise HTTPException(403, "Admins only")
        
    config_collection.update_one(
        {"_id": "global_settings"},
        {"$set": {"driver_commission": config.driver_commission}},
        upsert=True
    )
    return {"message": "Configuration updated"}

# --- Admin Routes ---
@app.post("/api/admin/users", response_model=UserOut)
def create_staff(user: RegisterRequest, current_user: dict = Depends(get_current_user)):
    if current_user["role"] != "admin":
        raise HTTPException(403, "Admins only")
    
    if user_collection.find_one({"email": user.email, "status": {"$ne": "trash"}}):
        raise HTTPException(400, "Email already registered")

    # 🔒 Verify OTP
    if not user.otp:
        raise HTTPException(400, "OTP is required")
        
    record = verification_collection.find_one({"email": user.email, "type": "register"})
    if not record or record["code"] != user.otp:
        raise HTTPException(400, "Invalid or expired OTP")

    # Cleanup OTP
    verification_collection.delete_one({"_id": record["_id"]})

    hashed_password = get_password_hash(user.password)
    user_doc = {
        "email": user.email,
        "password": hashed_password,
        "role": user.role,
        "active": True,
        "ward": user.ward,
        "locality": user.locality,
        "created_at": datetime.utcnow()
    }
    res = user_collection.insert_one(user_doc)
    return user_out(user_collection.find_one({"_id": res.inserted_id}))

# 🗑️ HARD DELETE USER (Clear all data)
@app.delete("/api/admin/users/{user_id}")
def delete_user(user_id: str, current_user: dict = Depends(get_current_user)):
    if current_user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Admins only")

    # 🛡️ PROTECTED ACCOUNTS
    PROTECTED_EMAILS = ["admin@city.com", "driver@city.com", "citizen@city.com"]
    
    user = user_collection.find_one({"_id": ObjectId(user_id)})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
        
    user_email = user.get("email")
    if user_email in PROTECTED_EMAILS:
        raise HTTPException(status_code=400, detail="Cannot delete Demo Accounts!")

    # Hard Delete: Completely scrub user and all associated data from the database
    if user_email:
        pickup_collection.delete_many({"email": user_email})
        contact_collection.delete_many({"email": user_email})
        report_collection.delete_many({"email": user_email})
        
    user_collection.delete_one({"_id": ObjectId(user_id)})
    return {"message": "User and all associated data permanently deleted"}

@app.get("/api/admin/trash")
def get_trash(current_user: dict = Depends(get_current_user)):
    if current_user["role"] != "admin":
        raise HTTPException(403, "Admins only")
        
    trashed_users = [user_out(u) for u in user_collection.find({"status": "trash"})]
    trashed_requests = [pickup_out(r) for r in pickup_collection.find({"status": "trash"})]
    trashed_contacts = [contact_out(c) for c in contact_collection.find({"status": "trash"})]
    
    return {
        "users": trashed_users,
        "requests": trashed_requests,
        "contacts": trashed_contacts
    }

@app.patch("/api/admin/trash/{item_type}/{item_id}/restore")
def restore_trash(item_type: str, item_id: str, current_user: dict = Depends(get_current_user)):
    if current_user["role"] != "admin":
        raise HTTPException(403, "Admins only")
        
    if item_type == "user":
        user_collection.update_one({"_id": ObjectId(item_id)}, {"$set": {"status": "active", "active": True}})
    elif item_type == "request":
        pickup_collection.update_one({"_id": ObjectId(item_id)}, {"$set": {"status": "Pending"}})
    elif item_type == "contact":
        contact_collection.update_one({"_id": ObjectId(item_id)}, {"$set": {"status": "Pending"}})
    else:
        raise HTTPException(400, "Invalid item type")
        
    return {"message": f"{item_type.capitalize()} restored successfully"}

@app.delete("/api/admin/trash/{item_type}/{item_id}")
def permanent_delete_trash(item_type: str, item_id: str, current_user: dict = Depends(get_current_user)):
    if current_user["role"] != "admin":
        raise HTTPException(403, "Admins only")
        
    if item_type == "user":
        # Fetch user first to get email for cascading deletes
        user_to_delete = user_collection.find_one({"_id": ObjectId(item_id)})
        if user_to_delete:
            user_email = user_to_delete.get("email")
            if user_email:
                # Completely scrub user from the database
                pickup_collection.delete_many({"email": user_email})
                contact_collection.delete_many({"email": user_email})
                report_collection.delete_many({"email": user_email})
            user_collection.delete_one({"_id": ObjectId(item_id)})
    elif item_type == "request":
        pickup_collection.delete_one({"_id": ObjectId(item_id)})
    elif item_type == "contact":
        contact_collection.delete_one({"_id": ObjectId(item_id)})
    else:
        raise HTTPException(400, "Invalid item type")
        
    return {"message": f"{item_type.capitalize()} permanently deleted"}

# 👥 GET ALL USERS (Exclude Trash)
@app.get("/api/admin/users", response_model=List[UserOut])
def get_users(current_user: dict = Depends(get_current_user)):
    if current_user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Admins only")

    # Filter based on admin locality
    admin_loc = current_user.get("locality")
    
    match_query = {"status": {"$ne": "trash"}}
    
    if admin_loc and admin_loc != "All":
        allowed_wards = [w["name"] for w in ward_collection.find({"locality": admin_loc})]
        match_query["$or"] = [
            {"ward": {"$in": allowed_wards}},
            {"locality": admin_loc}
        ]

    users = []
    # Only fetch users who are NOT in trash
    cursor = user_collection.find(match_query)
    
    for user in cursor:
        users.append(UserOut(
            id=str(user["_id"]),
            email=str(user["email"]),
            role=str(user["role"]),
            active=bool(user.get("active", True)),
            ward=str(user.get("ward")) if user.get("ward") else None,
            locality=str(user.get("locality")) if user.get("locality") else None,
            name=str(user.get("name")) if user.get("name") else None,
            phone=str(user.get("phone")) if user.get("phone") else None,
            address=str(user.get("address")) if user.get("address") else None
        ))
    return users

@app.patch("/api/admin/users/{user_id}/profile", response_model=UserOut)
def update_admin_profile(user_id: str, payload: AdminUserUpdate, current_user: dict = Depends(get_current_user)):
    if current_user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Admins only")
        
    user_collection.update_one({"_id": ObjectId(user_id)}, {"$set": {"locality": payload.locality}})
    return user_out(user_collection.find_one({"_id": ObjectId(user_id)}))

@app.get("/api/admin/drivers/pending", response_model=List[UserOut])
def get_pending_drivers(current_user: dict = Depends(get_current_user)):
    if current_user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Admins only")
    
    # Filter based on admin locality
    admin_loc = current_user.get("locality")
    match_query = {"role": "driver", "approval_status": "pending", "status": {"$ne": "trash"}}
    
    if admin_loc and admin_loc != "All":
        allowed_wards = [w["name"] for w in ward_collection.find({"locality": admin_loc})]
        match_query["$or"] = [
            {"ward": {"$in": allowed_wards}},
            {"locality": admin_loc}
        ]
        
    cursor = user_collection.find(match_query)
    return [user_out(u) for u in cursor]

@app.patch("/api/admin/drivers/{user_id}/approve")
def approve_driver(user_id: str, current_user: dict = Depends(get_current_user)):
    if current_user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Admins only")
        
    result = user_collection.update_one(
        {"_id": ObjectId(user_id)},
        {"$set": {"active": True, "approval_status": "approved"}}
    )
    if result.modified_count == 0:
        raise HTTPException(status_code=404, detail="Driver not found or already approved")
        
    driver = user_collection.find_one({"_id": ObjectId(user_id)})
    if driver and driver.get("email"):
        # Send background email
        send_driver_status_email(driver["email"], "approved")
        
    return {"message": "Driver approved"}

@app.patch("/api/admin/drivers/{user_id}/reject")
def reject_driver(user_id: str, current_user: dict = Depends(get_current_user)):
    if current_user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Admins only")
        
    result = user_collection.update_one(
        {"_id": ObjectId(user_id)},
        {"$set": {"status": "trash", "approval_status": "rejected", "active": False}}
    )
    if result.modified_count == 0:
        raise HTTPException(status_code=404, detail="Driver not found")
        
    driver = user_collection.find_one({"_id": ObjectId(user_id)})
    if driver and driver.get("email"):
        # Send background email
        send_driver_status_email(driver["email"], "rejected")
        
    return {"message": "Driver application rejected and moved to trash"}

@app.patch("/api/admin/users/{user_id}/active", response_model=UserOut)
def toggle_user(user_id: str, payload: UserActiveUpdate, current_user: dict = Depends(get_current_user)):
    if current_user["role"] != "admin":
        raise HTTPException(403, "Admins only")
    user_collection.update_one({"_id": oid(user_id)}, {"$set": {"active": payload.active}})
    return user_out(user_collection.find_one({"_id": oid(user_id)}))

@app.get("/api/admin/requests", response_model=List[PickupRequestOut])
def admin_requests(current_user: dict = Depends(get_current_user)):
    if current_user["role"] != "admin":
        raise HTTPException(403, "Admins only")
        
    admin_loc = current_user.get("locality")
    match_query = {"status": {"$ne": "trash"}}
    
    if admin_loc and admin_loc != "All":
        allowed_wards = [w["name"] for w in ward_collection.find({"locality": admin_loc})]
        match_query["ward"] = {"$in": allowed_wards}
        
    return [pickup_out(d) for d in pickup_collection.find(match_query)]

@app.delete("/api/admin/requests/{request_id}")
def delete_admin_request(request_id: str, current_user: dict = Depends(get_current_user)):
    if current_user["role"] != "admin":
        raise HTTPException(403, "Admins only")
    pickup_collection.update_one({"_id": ObjectId(request_id)}, {"$set": {"status": "trash"}})
    return {"message": "Request moved to trash"}

@app.patch("/api/admin/requests/{rid}/assign", response_model=PickupRequestOut)
def assign_driver(rid: str, payload: DriverAssign, current_user: dict = Depends(get_current_user)):
    if current_user["role"] != "admin":
        raise HTTPException(403, "Admins only")
    request = pickup_collection.find_one({"_id": oid(rid)})
    if not request:
        raise HTTPException(404, "Request not found")
    if request.get("payment_status") != "paid":
        raise HTTPException(400, "Cannot assign driver. User has not paid yet.")
    pickup_collection.update_one({"_id": oid(rid)}, {"$set": {"driver_email": payload.driver_email, "status": "Pending"}})
    return pickup_out(pickup_collection.find_one({"_id": oid(rid)}))

@app.get("/api/admin/contacts", response_model=List[ContactOut])
def admin_contacts(current_user: dict = Depends(get_current_user)):
    if current_user["role"] != "admin":
        raise HTTPException(403, "Admins only")
    # Fetch all contacts, sort by newest
    cursor = contact_collection.find({"status": {"$ne": "trash"}}).sort("created_at", -1)
    return [contact_out(c) for c in cursor]

@app.delete("/api/admin/contacts/{contact_id}")
def delete_admin_contact(contact_id: str, current_user: dict = Depends(get_current_user)):
    if current_user["role"] != "admin":
        raise HTTPException(403, "Admins only")
    contact_collection.update_one({"_id": ObjectId(contact_id)}, {"$set": {"status": "trash"}})
    return {"message": "Contact moved to trash"}

@app.post("/api/admin/contacts/{contact_id}/reply")
def reply_to_contact(contact_id: str, reply: ReplyCreate, current_user: dict = Depends(get_current_user)):
    if current_user["role"] != "admin":
        raise HTTPException(403, "Admins only")
        
    contact = contact_collection.find_one({"_id": ObjectId(contact_id)})
    if not contact:
        raise HTTPException(404, "Contact not found")
        
    smtp_server = os.getenv("SMTP_SERVER")
    smtp_port = os.getenv("SMTP_PORT", "587")
    smtp_user = os.getenv("SMTP_USER")
    smtp_password = os.getenv("SMTP_PASSWORD")

    if not smtp_server or "your_email" in smtp_user:
        print("[WARN] SMTP Not Configured. Simulated sending reply email.")
    else:
        try:
            msg_to_user = EmailMessage()
            msg_to_user["Subject"] = f"Re: {contact.get('subject') or 'Support Request'}"
            msg_to_user["From"] = smtp_user
            msg_to_user["To"] = contact["email"]
            
            contact_name = contact.get("name") or "User"
            
            # Professional Plain Text Fallback
            user_body_plain = (
                f"Dear {contact_name},\n\n"
                f"Thank you for contacting EcoHome Support. We have reviewed your inquiry and our team has provided a response below:\n\n"
                f"--------- Our Reply ---------\n"
                f"{reply.reply_message}\n\n"
                f"--------- Your Original Message ---------\n"
                f"\"{contact.get('message')}\"\n\n"
                f"If you have any further questions or need additional assistance, please do not hesitate to reach out to us again. "
                f"We are always here to help!\n\n"
                f"Best Regards,\n"
                f"The EcoHome Support Team"
            )
            msg_to_user.set_content(user_body_plain)
            
            # Professional HTML Template
            user_body_html = f"""\
            <html>
              <body style="font-family: 'Helvetica Neue', Helvetica, Arial, sans-serif; line-height: 1.6; color: #333333; max-width: 600px; margin: 0 auto; padding: 20px; background-color: #f4f7f6;">
                <div style="background-color: #ffffff; border-radius: 12px; overflow: hidden; box-shadow: 0 4px 15px rgba(0,0,0,0.05);">
                  
                  <!-- Header -->
                  <div style="background: linear-gradient(135deg, #198754 0%, #2e7d32 100%); padding: 30px 20px; text-align: center;">
                    <h2 style="color: #ffffff; margin: 0; font-size: 24px; font-weight: 600; letter-spacing: 0.5px;">EcoHome Support</h2>
                  </div>
                  
                  <!-- Body -->
                  <div style="padding: 40px 30px;">
                    <p style="font-size: 16px; margin-top: 0;">Dear <strong>{contact_name}</strong>,</p>
                    <p style="font-size: 16px; color: #555555;">Thank you for reaching out to us. We have reviewed your inquiry, and our support team has provided the following response:</p>
                    
                    <!-- Admin Reply Box -->
                    <div style="background-color: #f8faf9; padding: 20px; border-left: 5px solid #198754; margin: 30px 0; border-radius: 4px;">
                      <p style="margin: 0; white-space: pre-wrap; font-size: 16px; color: #2c3e50;">{reply.reply_message}</p>
                    </div>
                    
                    <!-- Original Message Box -->
                    <div style="margin-top: 40px; padding-top: 25px; border-top: 1px solid #eeeeee;">
                      <h4 style="margin: 0 0 10px 0; font-size: 14px; color: #888888; text-transform: uppercase; letter-spacing: 0.5px;">Your Original Message</h4>
                      <div style="background-color: #fdfdfd; padding: 15px; border-radius: 6px; border: 1px dashed #dddddd;">
                        <p style="font-size: 14px; color: #666666; font-style: italic; white-space: pre-wrap; margin: 0;">"{contact.get('message')}"</p>
                      </div>
                    </div>
                    
                    <!-- Footer Info -->
                    <p style="margin-top: 35px; font-size: 15px; color: #555555;">If you require any further assistance, simply reply directly to this email or visit our Help Center.</p>
                    <p style="margin-bottom: 0; font-size: 15px;">Best Regards,<br><strong style="color: #198754;">The EcoHome Support Team</strong></p>
                  </div>
                </div>
                
                <!-- Bottom Footer -->
                <div style="text-align: center; margin-top: 25px; font-size: 12px; color: #999999;">
                  <p style="margin: 0;">&copy; 2026 EcoHome Services. All rights reserved.</p>
                  <p style="margin: 5px 0 0 0;">This email was sent regarding your recent support request.</p>
                </div>
              </body>
            </html>
            """
            msg_to_user.add_alternative(user_body_html, subtype='html')
            
            with smtplib.SMTP(smtp_server, int(smtp_port)) as server:
                server.starttls()
                server.login(smtp_user, smtp_password)
                server.send_message(msg_to_user)
        except Exception as e:
            print(f"[ERROR] Support Reply Email Failed: {e}")
            raise HTTPException(500, "Failed to send reply email.")
            
    contact_collection.update_one({"_id": ObjectId(contact_id)}, {"$set": {"status": "Replied"}})
    return {"message": "Reply sent successfully"}

# --- Driver Routes ---
@app.get("/api/driver/requests", response_model=List[PickupRequestOut])
def driver_requests(email: Optional[str] = None, current_user: dict = Depends(get_current_user)):
    # If admin wants to see a driver's requests, they can pass email. 
    # If driver is logged in, they see their own.
    
    target_email = current_user["email"]
    if current_user["role"] == "admin" and email:
        target_email = email
    elif current_user["role"] == "driver":
        target_email = current_user["email"]
    
    requests = []
    for d in pickup_collection.find({"driver_email": target_email}):
        user = user_collection.find_one({"email": d.get("email")})
        if user:
            d["name"] = user.get("name")
            d["phone"] = user.get("phone")
        requests.append(pickup_out(d))
    return requests

def send_pickup_status_email(user_email: str, user_name: str, status: str):
    smtp_server = os.getenv("SMTP_SERVER")
    smtp_port = os.getenv("SMTP_PORT", "587")
    smtp_user = os.getenv("SMTP_USER")
    smtp_password = os.getenv("SMTP_PASSWORD")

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

@app.patch("/api/driver/requests/{rid}/status", response_model=PickupRequestOut)
def driver_update_status(rid: str, payload: PickupStatusUpdate, background_tasks: BackgroundTasks, current_user: dict = Depends(get_current_user)):
    if current_user["role"] != "driver" and current_user["role"] != "admin":
        raise HTTPException(403, "Authorized personnel only")
    
    update_data = {"status": payload.status}
    
    # 💰 COMMISSION LOGIC
    if payload.status == "Completed":
        # Get current rate
        conf = config_collection.find_one({"_id": "global_settings"})
        rate = conf.get("driver_commission", 15.0) if conf else 15.0
        update_data["commission_earned"] = rate
        
    pickup_collection.update_one({"_id": oid(rid)}, {"$set": update_data})
    
    updated_request = pickup_collection.find_one({"_id": oid(rid)})
    if updated_request:
        user_email = updated_request.get("email")
        if user_email and (payload.status == "In Progress" or payload.status == "Completed"):
            user = user_collection.find_one({"email": user_email})
            user_name = user.get("name") if user else "Citizen"
            background_tasks.add_task(send_pickup_status_email, user_email, user_name, payload.status)
            
    return pickup_out(updated_request)

# --- Payment Routes ---
app.include_router(payment.router, prefix="/api/payment", tags=["payment"])