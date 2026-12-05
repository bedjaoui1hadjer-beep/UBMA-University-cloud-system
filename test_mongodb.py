import os
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv()

uri = os.getenv("MONGODB_URI")
database_name = os.getenv("MONGODB_DATABASE")

if not uri or not database_name:
    raise ValueError("MongoDB configuration is missing from .env")

client = MongoClient(uri, serverSelectionTimeoutMS=5000)

try:
    client.admin.command("ping")
    print("SUCCESS: Connected to MongoDB Atlas!")

    db = client[database_name]
    print("Database:", db.name)
    print("Collections:", db.list_collection_names())

except Exception as error:
    print("CONNECTION FAILED:")
    print(error)

finally:
    client.close()