from datetime import datetime, timezone
from typing import Optional
from uuid import uuid4
from motor.motor_asyncio import AsyncIOMotorDatabase

class MongoUserRepository:
    def __init__(self, db: AsyncIOMotorDatabase, collection_name: str="users"):
        self.collection=db[collection_name]
    async def ensure_indexes(self):
        await self.collection.create_index("email_normalized",unique=True)
    async def create(self,email:str,password_hash:str)->dict:
        uid=str(uuid4())
        await self.collection.insert_one({"_id":uid,"email":email,"email_normalized":email.lower(),"password_hash":password_hash,"created_at":datetime.now(timezone.utc)})
        return {"id":uid,"email":email}
    async def get_by_email(self,email:str)->Optional[dict]:
        doc=await self.collection.find_one({"email_normalized":email.lower()})
        return {"id":str(doc["_id"]),"email":doc["email"],"password_hash":doc["password_hash"]} if doc else None
    async def get_by_id(self,uid:str)->Optional[dict]:
        doc=await self.collection.find_one({"_id":uid})
        return {"id":str(doc["_id"]),"email":doc["email"]} if doc else None
