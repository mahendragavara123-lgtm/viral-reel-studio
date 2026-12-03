from typing import Literal

from pydantic import BaseModel, EmailStr, Field

from .plan import BrandStyleConfig, OutputPreset


class SignupIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    name: str = Field("", max_length=120)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class ProfileIn(BaseModel):
    name: str | None = Field(None, max_length=120)
    default_preset: OutputPreset | None = None
    auto_render: bool | None = None


class PasswordIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)


class ProjectCreate(BaseModel):
    name: str = Field("", max_length=200)
    source_asset_id: str
    instruction: str = Field("", max_length=4000)
    output_preset: OutputPreset = "instagram_reel"
    brand_style_id: str | None = None
    template_id: str | None = None


class ProjectUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=200)
    brand_style_id: str | None = None


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    render: bool = True


class RenderIn(BaseModel):
    note: str = Field("", max_length=200)


class BrandIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    is_default: bool = False
    config: BrandStyleConfig = Field(default_factory=BrandStyleConfig)


class ApplyTemplateIn(BaseModel):
    template_id: str


class ApplyBrandIn(BaseModel):
    brand_style_id: str


class RevertIn(BaseModel):
    version: int


MediaKind = Literal["video", "logo", "music", "style_ref", "image"]
