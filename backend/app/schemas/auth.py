"""HTTP schemas for owner authentication (never includes secrets)."""

from pydantic import BaseModel, ConfigDict, Field


class AuthStatusOut(BaseModel):
    auth_required: bool
    owner_exists: bool
    authenticated: bool
    username: str | None = None
    role: str | None = None
    registration_allowed: bool = False


class CredentialsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=200)


class SetupIn(CredentialsIn):
    password: str = Field(min_length=10, max_length=200)


class PasswordChangeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=10, max_length=200)


class AuthSessionOut(AuthStatusOut):
    expires_in_seconds: int
