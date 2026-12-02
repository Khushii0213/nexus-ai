from typing import Literal
from pydantic import BaseModel, Field, ConfigDict, SecretStr


class Schema(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Login(Schema):
    name: str = Field(pattern=r"^[a-zA-Z0-9_.-]{3,48}$")
    password: str = Field(min_length=10, max_length=128)


class Title(Schema):
    title: str = Field(min_length=1, max_length=100)


class Conversation(Schema):
    project: str | None = None


class Ask(Schema):
    conversation: str
    prompt: str = Field(min_length=1, max_length=8000, pattern=r"\S")
    model: str = "auto"
    mode: Literal["auto", "documents", "code", "research", "data", "vision", "ocr"] = (
        "auto"
    )
    docs: list[str] = Field(default_factory=list, max_length=8)
    images: list[str] = Field(default_factory=list, max_length=3)
    rag: bool = False
    web: bool = False
    remote_consent: bool = False


class Search(Schema):
    query: str = Field(min_length=1, max_length=3000)
    project: str | None = None


class Note(Schema):
    text: str = Field(min_length=1, max_length=1500)
    days: int = Field(default=90, ge=1, le=365)


class Preferences(Schema):
    memory: bool = False
    appearance: Literal["dark", "light"] = "dark"
    voice: str = Field(default="", max_length=250)
    language: str = Field(default="English", max_length=60)
    style: Literal["Concise", "Detailed", "Balanced"] = "Balanced"
    model: str = Field(default="auto", max_length=80)
    allow_speech_service: bool = False


class Secret(Schema):
    key: str = Field(max_length=512)


class Vote(Schema):
    vote: Literal[-1, 1]


class Training(Schema):
    name: str = Field(default="My experiment", min_length=1, max_length=80)
    corpus: str | None = Field(default=None, max_length=300000)
    steps: int = Field(default=100, ge=1, le=1500)
    context: int = Field(default=48, ge=8, le=128)
    width: Literal[16, 32, 48, 64, 96] = 48
    batch: int = Field(default=16, ge=1, le=32)
    device: Literal["cpu", "cuda", "mps"] = "cpu"
    patience: int = Field(default=0, ge=0, le=40)
    seed: int = Field(default=42, ge=0, le=2**31 - 1)


class Generate(Schema):
    model: str = "starter"
    prompt: str = Field(default="The robot ", max_length=2000)
    temperature: float = Field(default=0.75, ge=0.05, le=2)
    top_k: int = Field(default=12, ge=1, le=100)
    top_p: float = Field(default=0.94, gt=0, le=1)
    limit: int = Field(default=48, ge=1, le=160)
    repetition: float = Field(default=1.05, ge=1, le=2)


class HostedConnection(Schema):
    key: SecretStr
    model: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,119}$")
