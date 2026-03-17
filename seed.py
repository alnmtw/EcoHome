from datetime import datetime, timedelta
from app.database.connection import user_collection, pickup_collection, ward_collection, locality_collection, report_collection
from app.auth import get_password_hash

def seed_data():
    print("🌱 Seeding Database (Synchronous)...")
    
    # 1. Clear Collections
    user_collection.delete_many({})
    pickup_collection.delete_many({})
    ward_collection.delete_many({})
    locality_collection.delete_many({})
    report_collection.delete_many({})

    # 2. Localities
    locs = [
        {"name": "Downtown", "pincode": "100001"},
        {"name": "West End", "pincode": "100002"},
        {"name": "North Hills", "pincode": "100003"},
    ]
    loc_docs = []
    for l in locs:
        res = locality_collection.insert_one(l)
        loc_docs.append({**l, "_id": res.inserted_id})
    print(f"✅ Created {len(locs)} Localities")

    # 3. Wards
    wards = [
        {"name": "Ward A", "area_code": "W-001", "locality": "Downtown"},
        {"name": "Ward B", "area_code": "W-002", "locality": "Downtown"},
        {"name": "Ward C", "area_code": "W-003", "locality": "West End"},
    ]
    for w in wards:
        ward_collection.insert_one(w)
    print(f"✅ Created {len(wards)} Wards")

    # 4. Users
    pwd_1234 = get_password_hash("1234")
    pwd_admin = get_password_hash("admin")
    pwd_citizen = get_password_hash("citizen")
    pwd_driver = get_password_hash("driver")

    users = [
        {"email": "admin@city.com", "password": pwd_admin, "role": "admin", "active": True, "name": "City Admin"},
        {"email": "citizen@city.com", "password": pwd_citizen, "role": "citizen", "active": True, "name": "John Doe", "address": "789 City Rd", "ward": "Ward A"},
        {"email": "driver@city.com", "password": pwd_driver, "role": "driver", "active": True, "name": "City Driver", "phone": "555-9999"},
    ]
    for u in users:
        user_collection.insert_one(u)
    print(f"✅ Created {len(users)} Users")

    # 5. Requests
    reqs = [
        {
            "email": "citizen@city.com", "waste_type": "Organic", "preferred_date": datetime.utcnow().isoformat(),
            "status": "Pending", "payment_status": "paid", "amount": 50, "driver_email": None, "ward": "Ward A", "address": "789 City Rd"
        },
        {
            "email": "citizen@city.com", "waste_type": "Recyclable", "preferred_date": (datetime.utcnow() + timedelta(days=1)).isoformat(),
            "status": "In Progress", "payment_status": "paid", "amount": 50, "driver_email": "driver@city.com", "ward": "Ward A", "address": "789 City Rd"
        }
    ]
    for r in reqs:
        pickup_collection.insert_one(r)
    print(f"✅ Created {len(reqs)} Requests")

    print("\n🎉 Database Seeded Successfully!")

if __name__ == "__main__":
    seed_data()
