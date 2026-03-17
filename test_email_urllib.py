import urllib.request
import urllib.parse
import json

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
    print("Logging in as admin...")
    status, res = make_req(f"{BASE_URL}/api/auth/login", {"email": "admin@city.com", "password": "admin"})
    if status != 200:
        print("Admin login failed:", res)
        return
    admin_token = res["token"]

    print("Creating request as admin...")
    req_data = {
        "address": "123 Admin St",
        "waste_type": "Recyclable",
        "preferred_date": "2026-03-01",
        "user_type": "admin",
        "notes": "Admin test pickup",
        "is_recurring": False
    }
    status, res = make_req(f"{BASE_URL}/api/citizen/requests", req_data, {"Authorization": f"Bearer {admin_token}"})
    if status != 200:
       print("Failed to create request:", res)
       return
    req_id = res["id"]
    print("Created request:", req_id)

    print("Assigning driver...")
    status, res = make_req(f"{BASE_URL}/api/admin/requests/{req_id}/assign", {"driver_email": "driver@city.com"}, {"Authorization": f"Bearer {admin_token}"}, method="PATCH")
    if status != 200:
        print("Driver assign failed:", res)
        # Maybe not paid? The script might fail here if payment is strictly enforced. Let's see.
    if status != 200:
       print("Failed to create request:", res)
       return
    req_id = res["id"]
    print("Created request:", req_id)

    # Note: Cannot assign driver unless payment_status is 'paid'
    # So we might bypass this by just logging in as driver and trying to update the first pending request.
    print("Testing driver endpoint directly...")
    status, res = make_req(f"{BASE_URL}/api/auth/login", {"email": "driver@city.com", "password": "password"})
    if status != 200:
        print("Driver login failed:", res)
        return
    driver_token = res["token"]

    status, res = make_req(f"{BASE_URL}/api/driver/requests", None, {"Authorization": f"Bearer {driver_token}"})
    if status != 200 or not res:
        print("No driver requests found to test or failed:", res)
        return
    driver_req = res[0]["id"]
    print("Taking one of the driver requests:", driver_req)

    print("Updating to In Progress (Out for Pickup)...")
    status, patch_res = make_req(f"{BASE_URL}/api/driver/requests/{driver_req}/status", {"status": "In Progress"}, {"Authorization": f"Bearer {driver_token}"}, method="PATCH")
    print(status, patch_res)

    print("Updating to Completed (Confirm Pickup)...")
    status, patch_res = make_req(f"{BASE_URL}/api/driver/requests/{driver_req}/status", {"status": "Completed"}, {"Authorization": f"Bearer {driver_token}"}, method="PATCH")
    print(status, patch_res)

if __name__ == "__main__":
    run_test()
