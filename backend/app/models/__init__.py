"""ORM models exported for Alembic metadata discovery."""

from app.models.investigation import Investigation
from app.models.knowledge_base import KnowledgeBaseArticle
from app.models.log import Log
from app.models.ticket import Ticket

__all__ = ["Ticket", "Log", "KnowledgeBaseArticle", "Investigation"]
