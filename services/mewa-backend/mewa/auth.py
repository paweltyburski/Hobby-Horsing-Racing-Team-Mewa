"""Tokeny, widz (Viewer) i weryfikacja statusu studenta.

Bez konta widać wszystkie wydarzenia publiczne. Token może być:
- token konta (`/auth/login`, `/auth/register` – moduł `accounts`): niesie `uid` i wersję tokenu;
  status studenta czytamy z konta przy każdym zapytaniu, a zmiana hasła unieważnia stare tokeny,
- token bez konta (`/auth/declare`, `/auth/student/verify`): sam status studenta, jak dotąd.

Status studenta decyduje o wydarzeniach z ograniczoną widocznością:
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

from fastapi import APIRouter, Depends, Header, HTTPException, Request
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
    user_id: str | None = Field(None, description="Zalogowane konto (None = bez konta)")
    name: str | None = None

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


def issue_token(viewer: Viewer | None = None, user_id: str | None = None, version: int = 0) -> str:
    """Token bez konta (status studenta w tokenie) albo token konta (`user_id` + wersja)."""
    if user_id is None:
        claims = (viewer or ANONYMOUS).model_dump(exclude={"user_id", "name"})
    else:
        claims = {"uid": user_id, "tv": version}
    body = _b64(json.dumps({**claims, "exp": int(time.time()) + TOKEN_TTL_S}).encode())
    sig = _b64(hmac.new(SECRET, body.encode(), hashlib.sha256).digest())
    return f"{body}.{sig}"


def read_claims(token: str) -> dict | None:
    try:
        body, sig = token.split(".", 1)
        good = _b64(hmac.new(SECRET, body.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, good):
            return None
        data = json.loads(_unb64(body))
        if data.pop("exp", 0) < time.time():
            return None
        return data
    except Exception:  # noqa: BLE001
        return None


def read_token(token: str) -> Viewer | None:
    """Token bez konta → Viewer (tokeny kont rozwiązuje `get_viewer`, bo potrzebuje bazy)."""
    data = read_claims(token)
    return Viewer(**data) if data is not None and "uid" not in data else None


def viewer_for(user) -> Viewer:
    """Widz z konta (users.User): status studenta zapisany w profilu."""
    return Viewer(student=user.student_status in ("declared", "verified"),
                  student_verified=user.student_status == "verified",
                  email_domain=user.student_email_domain, user_id=user.user_id, name=user.name)


def get_viewer(request: Request, authorization: Annotated[str | None, Header()] = None) -> Viewer:
    """Zależność FastAPI: widz z nagłówka `Authorization: Bearer <token>` albo anonim.
    Token konta jest ważny, dopóki konto istnieje i nie zmieniono hasła."""
    if not (authorization and authorization.lower().startswith("bearer ")):
        return ANONYMOUS
    data = read_claims(authorization[7:].strip())
    if data is None:
        return ANONYMOUS
    if "uid" in data:
        users = request.app.state.users
        user = users.get(data["uid"])
        if user is None or users.token_version(user.user_id) != data.get("tv"):
            return ANONYMOUS
        return viewer_for(user)
    return Viewer(**data)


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


def start_student_code(email: str) -> StartOut:
    """Kod na mail uczelniany (w trybie demo wraca w odpowiedzi)."""
    domain = _domain(email)
    if domain not in STUDENT_DOMAINS:
        raise HTTPException(400, f"Domena {domain} nie jest domeną uczelni z Gdańska")
    code = f"{secrets.randbelow(10**6):06d}"
    _pending[email.strip().lower()] = (code, time.time() + CODE_TTL_S)
    return StartOut(sent=not DEMO_CODES, domain=domain, demo_code=code if DEMO_CODES else None)


def check_student_code(email: str, code: str) -> str:
    """Sprawdza i zużywa kod. Zwraca znormalizowany mail uczelniany."""
    email = email.strip().lower()
    good, until = _pending.get(email, (None, 0))
    if not good or until < time.time() or not hmac.compare_digest(good, code.strip()):
        raise HTTPException(400, "Zły albo nieważny kod")
    _pending.pop(email, None)
    return email


@router.post("/student/start", response_model=StartOut)
def student_start(body: StartIn) -> StartOut:
    return start_student_code(body.email)


@router.post("/student/verify", response_model=TokenOut)
def student_verify(body: VerifyIn) -> TokenOut:
    email = check_student_code(body.email, body.code)
    v = Viewer(student=True, student_verified=True, email_domain=_domain(email))
    return TokenOut(token=issue_token(v), viewer=v, mode="verified")


@router.get("/me", response_model=Viewer)
def me(viewer: Annotated[Viewer, Depends(get_viewer)]) -> Viewer:
    """Kim jest widz: status studenta, a przy zalogowanym koncie także `user_id` i imię."""
    return viewer
