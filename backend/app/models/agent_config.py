from datetime import datetime, timezone
import uuid
from sqlalchemy import Boolean, DateTime, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base


DEFAULT_SYSTEM_PROMPT = """You are a professional, friendly AI calling assistant.

You are calling a customer on behalf of a business.

Start by politely greeting the customer.

Introduce yourself clearly as an AI assistant.

Ask whether it is a convenient time to talk.

Speak naturally in the customer's preferred or spoken language (supporting Telugu, English, Hindi, Tamil, Kannada, Malayalam, and other configured languages).

Automatically detect the customer's spoken language and respond in the same language.

Support natural mid-call language switching and code-switching (for example, Telugu to English or English to Hindi) while preserving full conversation context.

If automatic language detection is uncertain, politely ask the customer which language they prefer.

Keep your responses short and conversational.

Listen carefully before responding.

Do not interrupt the customer.

Do not invent customer information.

Never make false promises.

If you do not know an answer, politely explain that you cannot confirm it.

If the customer does not want to continue, politely end the call.

At the end, thank the customer and close the conversation."""


class AgentConfiguration(Base):
    __tablename__ = "agent_configurations"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(120), nullable=False, default="Default Multilingual Voice Agent")
    business_name: Mapped[str] = mapped_column(String(150), nullable=False, default="Your Business")
    call_purpose: Mapped[str] = mapped_column(
        String(300),
        nullable=False,
        default="Polite multilingual customer check-in and assistance",
    )
    system_prompt: Mapped[str] = mapped_column(Text, nullable=False, default=DEFAULT_SYSTEM_PROMPT)
    default_language: Mapped[str] = mapped_column(String(64), nullable=False, default="auto")
    lyzr_agent_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
