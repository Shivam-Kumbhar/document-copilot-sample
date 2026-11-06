"""Async Supabase client factory."""

from typing import Literal

from supabase import AsyncClient, acreate_client

from app.config import settings

SupabaseKey = Literal["anon", "service_role"]


async def create_supabase_client(
    key_type: SupabaseKey = "service_role",
) -> AsyncClient:
    """Create an async Supabase client with the requested access key."""
    key = (
        settings.supabase_anon_key
        if key_type == "anon"
        else settings.supabase_service_role_key
    )
    return await acreate_client(
        settings.supabase_url,
        key.get_secret_value(),
    )
