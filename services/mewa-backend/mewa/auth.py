"""Opcjonalne konto i weryfikacja statusu studenta.

Bez konta widać wszystkie wydarzenia publiczne. Konto (token) jest potrzebne tylko do wydarzeń
z ograniczoną widocznością:
- status zadeklarowany (student, bez weryfikacji)  -> widzi `students`
- status zweryfikowany mailem w domenie uczelni      -> widzi `students` i `students_verified`

Weryfikacja: kod na mail uczelniany. Na hackathonie nie wysyłamy maili, więc w trybie demo
(`AUTH_DEMO_CODES=true`, domyślnie) kod wraca w odpowiedzi i interfejs pokazuje go jako
„tryb demo”. W produkcji kod szedłby mailem.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from typing import Annotated, Literal

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

router = APIRouter(prefix="/auth", tags=["konto"])

SECRET = (os.getenv("AUTH_SECRET") or "mewa-dev-secret-zmien-w-produkcji").encode()
DEMO_CODES = (os.getenv("AUTH_DEMO_CODES") or "true").lower() in {"1", "true", "yes"}
TOKEN_TTL_S = 7 * 24 * 3600
CODE_TTL_S = 15 * 60

# Domeny uczelni w Gdańsku (studenckie i pracownicze)
STUDENT_DOMAINS = {
    "student.pg.edu.pl", "pg.edu.pl",
    "studms.ug.edu.pl", "ug.edu.pl",
    "student.gumed.edu.pl", "gumed.edu.pl",
    "student.umg.edu.pl", "umg.edu.pl",
    "student.awfis.gda.pl", "awfis.gda.pl",
    "asp.gda.pl", "amuz.gda.pl",
}

_pending: dict[str, tuple[str, float]] = {}  # email -> (kod, ważny do)


class Viewer(BaseModel):
    student: bool = False
    student_verified: bool = False
    email_domain: str | None = None

    def can_see(self, visibility: str) -> bool:
        if visibility == "public":
            return True
        if visibility == "students":
            return self.student or self.student_verified
        if visibility == "students_verified":
            return self.student_verified
        return False

    def allowed(self) -> list[str]:
        """Poziomy widoczności, o które pytamy serwis danych."""
        return [v for v in ("public", "students", "students_verified") if self.can_see(v)]


ANONYMOUS = Viewer()


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def issue_token(viewer: Viewer) -> str:
    body = _b64(json.dumps({**viewer.model_dump(), "exp": int(time.time()) + TOKEN_TTL_S}).encode())
    sig = _b64(hmac.new(SECRET, body.encode(), hashlib.sha256).digest())
    return f"{body}.{sig}"


def read_token(token: str) -> Viewer | None:
    try:
        body, sig = token.split(".", 1)
        good = _b64(hmac.new(SECRET, body.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, good):
            return None
        data = json.loads(_unb64(body))
        if data.pop("exp", 0) < time.time():
            return None
        return Viewer(**data)
    except Exception:  # noqa: BLE001
        return None


def get_viewer(authorization: Annotated[str | None, Header()] = None) -> Viewer:
    """Zależność FastAPI: widz z nagłówka `Authorization: Bearer <token>` albo anonim."""
    if authorization and authorization.lower().startswith("bearer "):
        v = read_token(authorization[7:].strip())
        if v:
            return v
    return ANONYMOUS


class DeclareIn(BaseModel):
    student: bool = True


class StartIn(BaseModel):
    email: str = Field(examples=["s123456@student.pg.edu.pl"])


class StartOut(BaseModel):
    sent: bool
    domain: str
    demo_code: str | None = Field(None, description="Tylko w trybie demo: kod, który normalnie przyszedłby mailem")


class VerifyIn(BaseModel):
    email: str
    code: str


class TokenOut(BaseModel):
    token: str
    viewer: Viewer
    mode: Literal["declared", "verified"]


def _domain(email: str) -> str:
    email = email.strip().lower()
    if "@" not in email or email.count("@") != 1:
        raise HTTPException(400, "Niepoprawny adres e-mail")
    return email.split("@", 1)[1]


@router.post("/declare", response_model=TokenOut)
def declare(body: DeclareIn) -> TokenOut:
    """Status zadeklarowany (bez weryfikacji): widzi wydarzenia „dla studentów”."""
    v = Viewer(student=body.student)
    return TokenOut(token=issue_token(v), viewer=v, mode="declared")


@router.post("/student/start", response_model=StartOut)
def student_start(body: StartIn) -> StartOut:
    domain = _domain(body.email)
    if domain not in STUDENT_DOMAINS:
        raise HTTPException(400, f"Domena {domain} nie jest domeną uczelni z Gdańska")
    code = f"{secrets.randbelow(10**6):06d}"
    _pending[body.email.strip().lower()] = (code, time.time() + CODE_TTL_S)
    return StartOut(sent=not DEMO_CODES, domain=domain, demo_code=code if DEMO_CODES else None)


@router.post("/student/verify", response_model=TokenOut)
def student_verify(body: VerifyIn) -> TokenOut:
    email = body.email.strip().lower()
    code, until = _pending.get(email, (None, 0))
    if not code or until < time.time() or not hmac.compare_digest(code, body.code.strip()):
        raise HTTPException(400, "Zły albo nieważny kod")
    _pending.pop(email, None)
    v = Viewer(student=True, student_verified=True, email_domain=_domain(email))
    return TokenOut(token=issue_token(v), viewer=v, mode="verified")


@router.get("/me", response_model=Viewer)
def me(authorization: Annotated[str | None, Header()] = None) -> Viewer:
    return get_viewer(authorization)
