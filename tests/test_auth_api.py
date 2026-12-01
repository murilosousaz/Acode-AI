from fastapi.testclient import TestClient
from src.presentation.api.main import create_app
from tests.conftest import make_container

class FakeUsers:
    def __init__(self): self.users = {}; self.by_id = {}
    async def create(self, email, password_hash):
        from uuid import uuid4
        if email in self.users:
            from pymongo.errors import DuplicateKeyError
            raise DuplicateKeyError("duplicate")
        user = {"id": str(uuid4()), "email": email, "password_hash": password_hash}
        self.users[email] = user; self.by_id[user["id"]] = user
        return {"id": user["id"], "email": email}
    async def get_by_email(self, email): return self.users.get(email)
    async def get_by_id(self, uid):
        user = self.by_id.get(uid)
        return {"id": user["id"], "email": user["email"]} if user else None

def make_auth_client():
    container = make_container()
    container.settings.AUTH_REQUIRED = True
    container.settings.JWT_SECRET_KEY = "test-secret-that-is-long-enough-for-hs256"
    container.user_repo = FakeUsers()
    return TestClient(create_app(container), raise_server_exceptions=False)

def test_auth_register_login_and_protected_chat_ownership():
    with make_auth_client() as client:
        assert client.post("/api/v1/chat/messages", json={"question":"oi"}).status_code == 401
        a = client.post("/api/v1/auth/register", json={"email":"alice@example.com","password":"senha-segura-com-12"})
        assert a.status_code == 201, a.text
        token_a = a.json()["access_token"]
        assert client.get("/api/v1/auth/me", headers={"Authorization":f"Bearer {token_a}"}).status_code == 200
        b = client.post("/api/v1/auth/register", json={"email":"bob@example.com","password":"senha-segura-com-12"})
        assert b.status_code == 201
        token_b = b.json()["access_token"]
        chat = client.post("/api/v1/chat/messages", json={"question":"O que é velocidade média?"}, headers={"Authorization":f"Bearer {token_a}"})
        assert chat.status_code == 200, chat.text
        sid = chat.json()["session_id"]
        assert client.get(f"/api/v1/chat/sessions/{sid}", headers={"Authorization":f"Bearer {token_b}"}).status_code == 404
        assert client.post("/api/v1/chat/messages", json={"question":"continuar","session_id":sid}, headers={"Authorization":f"Bearer {token_b}"}).status_code == 404
        login = client.post("/api/v1/auth/login", json={"email":"ALICE@example.com","password":"senha-segura-com-12"})
        assert login.status_code == 200
        assert client.get(f"/api/v1/chat/sessions/{sid}", headers={"Authorization":f"Bearer {login.json()['access_token']}"}).status_code == 200
