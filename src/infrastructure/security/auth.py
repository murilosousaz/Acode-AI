"""Password hashing and compact HS256 JWT helpers using the Python standard library."""
import base64, hashlib, hmac, json, secrets, time
from uuid import uuid4

class InvalidTokenError(ValueError): pass

def _enc(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")
def _dec(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))

def hash_password(password: str) -> str:
    salt=secrets.token_bytes(16); rounds=600_000
    digest=hashlib.pbkdf2_hmac("sha256", password.encode(), salt, rounds)
    return f"pbkdf2_sha256${rounds}${_enc(salt)}${_enc(digest)}"
def verify_password(password: str, encoded: str) -> bool:
    try:
        alg, rounds, salt, expected=encoded.split("$",3)
        if alg != "pbkdf2_sha256": return False
        actual=hashlib.pbkdf2_hmac("sha256",password.encode(),_dec(salt),int(rounds))
        return hmac.compare_digest(_enc(actual),expected)
    except (ValueError,TypeError): return False

def create_access_token(user_id: str, secret: str, expires_minutes: int) -> str:
    now=int(time.time())
    head=_enc(json.dumps({"alg":"HS256","typ":"JWT"},separators=(",",":")).encode())
    body=_enc(json.dumps({"sub":user_id,"iat":now,"exp":now+expires_minutes*60,"jti":str(uuid4()),"type":"access"},separators=(",",":")).encode())
    data=f"{head}.{body}".encode("ascii")
    sig=_enc(hmac.new(secret.encode(),data,hashlib.sha256).digest())
    return f"{head}.{body}.{sig}"
def decode_access_token(token: str, secret: str) -> str:
    try:
        head,body,sig=token.split("."); data=f"{head}.{body}".encode("ascii")
        expected=hmac.new(secret.encode(),data,hashlib.sha256).digest()
        if not hmac.compare_digest(expected,_dec(sig)): raise InvalidTokenError("bad signature")
        if json.loads(_dec(head)).get("alg") != "HS256": raise InvalidTokenError("bad algorithm")
        claims=json.loads(_dec(body)); now=int(time.time())
        if claims.get("type")!="access" or not claims.get("sub") or int(claims["exp"])<=now or int(claims.get("iat",0))>now+30:
            raise InvalidTokenError("expired or invalid")
        return str(claims["sub"])
    except InvalidTokenError: raise
    except Exception as exc: raise InvalidTokenError("malformed token") from exc
