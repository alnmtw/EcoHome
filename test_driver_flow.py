import requests
import json
import os

BASE_URL = "http://localhost:8000"

def test_flow():
    print("1. Sending OTP to dummy driver...")
    driver_email = "testdriver995@example.com"
    res = requests.post(f"{BASE_URL}/api/auth/send-otp", json={"email": driver_email, "type": "register"})
    assert res.status_code == 200, f"Failed to send OTP: {res.text}"
    
    # We need to get the OTP from DB since we are testing
    from pymongo import MongoClient
    client = MongoClient("mongodb://127.0.0.1:27017")
    db = client["municipal_waste_db"]
    record = db["verification_codes"].find_one({"email": driver_email, "type": "register"})
    assert record is not None, "OTP not found in DB"
    otp = record["code"]
    print(f"OTP retrieved from DB: {otp}")

    print("\n2. Registering driver with files...")
    # Create dummy files
    with open("dummy_license.pdf", "w") as f:
        f.write("License content")
    with open("dummy_resume.pdf", "w") as f:
        f.write("Resume content")

    files = [
        ('license', ('dummy_license.pdf', open('dummy_license.pdf', 'rb'), 'application/pdf')),
        ('resume', ('dummy_resume.pdf', open('dummy_resume.pdf', 'rb'), 'application/pdf'))
    ]
    data = {
        'email': driver_email,
        'password': 'Password123!',
        'ward': 'Downtown',
        'otp': otp
    }
    
    res = requests.post(f"{BASE_URL}/api/auth/register-driver", data=data, files=files)
    assert res.status_code == 200, f"Failed to register driver: {res.text}"
    print("Driver registered successfully. Response:", res.json())

    print("\n3. Admin Logging In...")
    res = requests.post(f"{BASE_URL}/api/auth/login", json={"email": "admin@city.com", "password": "admin"})
    assert res.status_code == 200, "Admin login failed"
    admin_token = res.json()["token"]
    headers = {"Authorization": f"Bearer {admin_token}"}

    print("\n4. Admin fetching pending drivers...")
    res = requests.get(f"{BASE_URL}/api/admin/drivers/pending", headers=headers)
    assert res.status_code == 200, f"Failed to fetch pending drivers: {res.text}"
    pending_drivers = res.json()
    print("Pending drivers:", pending_drivers)
    
    driver_to_approve = next((d for d in pending_drivers if d["email"] == driver_email), None)
    assert driver_to_approve is not None, "Test driver not in pending list"
    driver_id = driver_to_approve["id"]

    print(f"\n5. Admin approving driver {driver_id}...")
    res = requests.patch(f"{BASE_URL}/api/admin/drivers/{driver_id}/approve", headers=headers)
    assert res.status_code == 200, f"Failed to approve driver: {res.text}"
    print("Driver approved successfully.")

    print("\n6. Driver Logging In...")
    res = requests.post(f"{BASE_URL}/api/auth/login", json={"email": driver_email, "password": "Password123!"})
    assert res.status_code == 200, f"Driver login failed after approval: {res.text}"
    print("Driver logged in successfully! Test passed.")

    # Cleanup Files
    os.remove("dummy_license.pdf")
    os.remove("dummy_resume.pdf")
    
    # Cleanup DB
    db["users"].delete_one({"email": driver_email})

if __name__ == "__main__":
    test_flow()
