"""Runtime dependencies available to the document research agent."""

import uuid
from dataclasses import dataclass, field

from sqlalchemy.ext.asyncio import AsyncSession

from retrieval_engine.models import RetrievalPassage


@dataclass(slots=True)
class DocumentAgentDeps:
    """Request-scoped database access and evidence gathered by the agent."""

    session: AsyncSession
    retrieved_passages: dict[uuid.UUID, RetrievalPassage] = field(default_factory=dict)
