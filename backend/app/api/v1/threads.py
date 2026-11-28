"""Conversation thread endpoints."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import CurrentUser
from app.chat.schemas import MessageResponse, ThreadCreateRequest, ThreadResponse
from app.chat.service import (
    create_thread,
    find_owned_thread,
    list_threads,
    thread_messages,
)
from app.chat.service import remove_thread as delete_owned_thread
from app.database.session import get_db

router = APIRouter(prefix="/threads", tags=["threads"])
DatabaseSession = Annotated[AsyncSession, Depends(get_db)]


@router.get("", response_model=list[ThreadResponse])
async def get_threads(
    current_user: CurrentUser,
    session: DatabaseSession,
) -> list[ThreadResponse]:
    """List the authenticated user's conversation threads."""
    return await list_threads(session, uuid.UUID(str(current_user.id)))


@router.post("", response_model=ThreadResponse, status_code=status.HTTP_201_CREATED)
async def post_thread(
    request: ThreadCreateRequest,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> ThreadResponse:
    """Create a conversation thread for the authenticated user."""
    return await create_thread(
        session,
        uuid.UUID(str(current_user.id)),
        current_user.email,
        request,
    )


@router.get("/{thread_id}/messages", response_model=list[MessageResponse])
async def get_thread_messages(
    thread_id: uuid.UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> list[MessageResponse]:
    """Load messages for an owned conversation thread."""
    thread = await find_owned_thread(
        session,
        uuid.UUID(str(current_user.id)),
        thread_id,
    )
    if thread is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Thread not found.")
    return await thread_messages(session, thread)


@router.delete("/{thread_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_thread(
    thread_id: uuid.UUID,
    current_user: CurrentUser,
    session: DatabaseSession,
) -> Response:
    """Delete an owned conversation thread."""
    thread = await find_owned_thread(
        session,
        uuid.UUID(str(current_user.id)),
        thread_id,
    )
    if thread is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Thread not found.")
    await delete_owned_thread(session, thread)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
