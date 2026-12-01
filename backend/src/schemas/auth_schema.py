from pydantic import BaseModel, EmailStr, Field, field_validator

from src.dtos.inversor_dto import InversorResponseDTO
from src.dtos.user_dto import UserResponseDTO


class LoginSchema(BaseModel):
    email: EmailStr
    password: str


class PasswordResetRequestSchema(BaseModel):
    email: EmailStr


class PasswordResetCodeSchema(BaseModel):
    email: EmailStr
    code: str = Field(pattern=r"^[0-9]{6}$")


class PasswordResetTokenSchema(BaseModel):
    reset_token: str


class PasswordResetCompleteSchema(BaseModel):
    reset_token: str = Field(min_length=32, max_length=128)
    new_password: str = Field(min_length=8, max_length=72)

    @field_validator("new_password")
    @classmethod
    def validate_password_byte_length(cls, password: str) -> str:
        if len(password.encode("utf-8")) > 72:
            raise ValueError("La contraseña no puede superar los 72 bytes")
        return password


class TokenSchema(BaseModel):
    token: str
    inversor: InversorResponseDTO
    token_type: str = "bearer"


class AdminTokenSchema(BaseModel):
    token: str
    user: UserResponseDTO
    token_type: str = "bearer"
