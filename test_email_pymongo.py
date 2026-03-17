import urllib.request
import urllib.parse
import json
from pymongo import MongoClient

BASE_URL = "http://127.0.0.1:8000"

def make_req(url, data=None, headers=None, method=None):
    if data:
        data = json.dumps(data).encode('utf-8')
    req = urllib.request.Request(url, data=data, method=method)
    if headers:
        for k, v in headers.items():
            req.add_header(k, v)
    if data:
        req.add_header('Content-Type', 'application/json')
    try:
        with urllib.request.urlopen(req) as response:
            return response.status, json.loads(response.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()

def run_test():
    client = MongoClient("mongodb://127.0.0.1:27017")
    db = client["municipal_waste_db"]
    pickup_col = db["pickups"] if "pickups" in db.list_collection_names() else db["pickup"]

    # Insert a fake paid request assigned to driver
    dummy = {
        "email": "admin@city.com",
        "address": "123 Admin St",
        "waste_type": "Recyclable",
        "status": "In Progress", # Let's test Completed
        "payment_status": "paid",
        "driver_email": "driver@city.com",
        "ward": "Test Ward"
    }
    res_inst = pickup_col.insert_one(dummy)
    req_id = str(res_inst.inserted_id)
    print("Created dummy request directly in DB:", req_id)

    print("Logging in as driver...")
    status, res = make_req(f"{BASE_URL}/api/auth/login", {"email": "driver@city.com", "password": "password"})
    if status != 200:
        print("Driver login failed:", res)
        return
    driver_token = res["token"]

    print("Updating to Completed (Confirm Pickup)...")
    status, patch_res = make_req(f"{BASE_URL}/api/driver/requests/{req_id}/status", {"status": "Completed"}, {"Authorization": f"Bearer {driver_token}"}, method="PATCH")
    print(status, patch_res)
    
if __name__ == "__main__":
    run_test()
