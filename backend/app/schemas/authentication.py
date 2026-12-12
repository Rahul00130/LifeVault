import re
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator

Password = Annotated[str, Field(min_length=1, max_length=128)]
Token = Annotated[str, Field(min_length=30, max_length=2048)]
Code = Annotated[str, Field(min_length=6, max_length=64)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class EmailInput(Input):
    email: Annotated[str, Field(min_length=3, max_length=320)]

    @field_validator("email")
    @classmethod
    def normalize(cls, value: str) -> str:
        local, at, domain = value.strip().lower().rpartition("@")
        if not at or not re.fullmatch(r"[a-z0-9!#$%&'*+/=?^_`{|}~.-]{1,64}", local) or local.startswith(".") or local.endswith(".") or ".." in local:
            raise ValueError("Invalid email address")
        try:
            domain = domain.encode("idna").decode("ascii")
        except UnicodeError:
            raise ValueError("Invalid email address") from None
        if len(domain) > 253 or "." not in domain or not all(
            re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label) for label in domain.split(".")
        ):
            raise ValueError("Invalid email address")
        return f"{local}@{domain}"


class NewPassword(Input):
    password: Password
    confirm_password: Password


class Login(EmailInput):
    password: Password


class Register(NewPassword, EmailInput):
    display_name: Annotated[str, Field(min_length=1, max_length=80)]
    accept_terms: Literal[True]

    @field_validator("display_name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        value = value.strip()
        if not value or not value.isprintable():
            raise ValueError("Invalid display name")
        return value


class LinkToken(Input):
    token: Token


class ResetPassword(NewPassword, LinkToken):
    pass


class Reauthenticate(Input):
    current_password: Password
    code: Code | None = None


class ChangePassword(Reauthenticate, NewPassword):
    pass


class VerifyCode(Input):
    code: Code


class Challenge(VerifyCode):
    challenge: Token


class ProfileInput(Input):
    display_name: Annotated[str, Field(min_length=1, max_length=80)]
    language: Literal["en", "hi"]
    timezone: Annotated[str, Field(min_length=1, max_length=64)]
    theme: Literal["system", "light", "dark"]
    preferred_currency: Literal["USD", "INR", "EUR", "GBP", "CAD", "AUD", "JPY"]
    notification_enabled: bool

    @field_validator("display_name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        return Register.clean_name(value)

    @field_validator("timezone")
    @classmethod
    def known_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("Invalid timezone") from None
        return value
