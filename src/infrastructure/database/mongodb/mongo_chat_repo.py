from datetime import datetime, timezone
from typing import List, Optional
from motor.motor_asyncio import AsyncIOMotorDatabase
from src.domain.entities.chat_session import ChatSession, Message
from src.domain.repositories.chat_repository import ChatRepository
MAX_STORED_MESSAGES=20
class MongoChatRepository(ChatRepository):
    def __init__(self,db:AsyncIOMotorDatabase,collection_name:str="chat_sessions"): self.collection=db[collection_name]
    async def ensure_indexes(self):
        await self.collection.create_index("session_id",unique=True,partialFilterExpression={"session_id":{"$type":"string"}})
        await self.collection.create_index([("owner_id",1),("updated_at",-1)])
    async def session_available_to(self,session_id:str,owner_id:str)->bool:
        doc=await self.collection.find_one({"session_id":session_id},{"owner_id":1})
        return doc is None or doc.get("owner_id")==owner_id
    async def get_session(self,session_id:str,owner_id:Optional[str]=None,limit:Optional[int]=None)->ChatSession:
        q={"session_id":session_id}
        if owner_id is not None:q["owner_id"]=owner_id
        doc=await self.collection.find_one(q)
        if not doc:return ChatSession(session_id=session_id,messages=[])
        raw=doc.get("messages",[]); raw=raw[-limit:] if limit is not None else raw
        return ChatSession(session_id=session_id,messages=[Message(role=m["role"],content=m["content"],timestamp=self._as_utc(m.get("timestamp"))) for m in raw])
    async def add_messages(self,session_id:str,messages:List[Message],owner_id:Optional[str]=None)->None:
        if not messages:return
        q={"session_id":session_id}
        update={"$push":{"messages":{"$each":[{"role":m.role,"content":m.content,"timestamp":m.timestamp} for m in messages],"$slice":-MAX_STORED_MESSAGES}},"$set":{"updated_at":datetime.now(timezone.utc)}}
        if owner_id is not None:
            # A igualdade no filtro também inicializa estes campos no upsert.
            q["owner_id"]=owner_id
        await self.collection.update_one(q,update,upsert=True)
    async def clear_history(self,session_id:str,owner_id:Optional[str]=None)->None:
        q={"session_id":session_id}
        if owner_id is not None:q["owner_id"]=owner_id
        await self.collection.delete_one(q)
    @staticmethod
    def _as_utc(value:Optional[datetime])->datetime:
        if value is None:return datetime.now(timezone.utc)
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
