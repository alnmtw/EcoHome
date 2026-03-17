import requests
from pymongo import MongoClient

BASE_URL = "http://127.0.0.1:8000"

client = MongoClient("mongodb://127.0.0.1:27017")
db = client["municipal_waste_db"]

print("Logging in as driver...")
res = requests.post(f"{BASE_URL}/api/auth/login", json={"email": "driver@city.com", "password": "password"})
if res.status_code != 200:
    print("Driver login failed:", res.text)
    exit(1)

driver_token = res.json()["token"]
driver_headers = {"Authorization": f"Bearer {driver_token}"}

reqs = list(db.pickup.find({"driver_email": "driver@city.com", "status": "Pending"}))
if not reqs:
    reqs = list(db.pickups.find({"driver_email": "driver@city.com", "status": "Pending"}))

if not reqs:
    print("No pending requests found. Creating a dummy request...")
    dummy = {
        "email": "citizen@city.com",
        "address": "123 Test St",
        "waste_type": "Recyclable",
        "status": "Pending",
        "payment_status": "paid",
        "driver_email": "driver@city.com",
        "ward": "Test Ward"
    }
    # Using the correct collection name from the DB
    pickup_col = db["pickups"] if "pickups" in db.list_collection_names() else db["pickup"]
    res_inst = pickup_col.insert_one(dummy)
    req_id = str(res_inst.inserted_id)
else:
    req_id = str(reqs[0]["_id"])

print(f"Testing with Request ID: {req_id}")

print("Updating to In Progress (Out for Pickup)...")
res = requests.patch(f"{BASE_URL}/api/driver/requests/{req_id}/status", json={"status": "In Progress"}, headers=driver_headers)
print("Status:", res.status_code)
print("Response:", res.text)

print("Updating to Completed (Confirm Pickup)...")
res = requests.patch(f"{BASE_URL}/api/driver/requests/{req_id}/status", json={"status": "Completed"}, headers=driver_headers)
print("Status:", res.status_code)
print("Response:", res.text)
