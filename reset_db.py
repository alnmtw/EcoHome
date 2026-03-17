
from pymongo import MongoClient
import os
from dotenv import load_dotenv

load_dotenv()

def reset_database():
    # 1. Connect (Use Env Vars for safety)
    uri = os.getenv("MONGO_URI", "mongodb://localhost:27017")
    db_name = os.getenv("MONGO_DB_NAME", "municipal_waste_db")
    
    client = MongoClient(uri)
    db = client[db_name]

    # 2. Complete list of collections to wipe
    collections = [
        "users", 
        "pickup_requests", 
        "wards", 
        "localities", 
        "reports", 
        "contacts", 
        "verifications", 
        "config"
    ]

    print(f"⚠️  WARNING: This will delete ALL data in database '{db_name}'.")
    print(f"   Target Collections: {', '.join(collections)}")
    confirm = input("Are you sure? Type 'yes' to confirm: ")

    if confirm.lower() == "yes":
        print("\n🗑️  Cleaning Database...")
        
        for col_name in collections:
            db[col_name].drop()
            print(f"   - Dropped collection: {col_name}")

        print("\n✅ Database is now EMPTY.")
    else:
        print("\n❌ Cancelled. No changes made.")

if __name__ == "__main__":
    reset_database()