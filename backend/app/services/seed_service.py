import logging
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import hash_password
from app.models.admin_user import AdminUser
from app.models.agent_config import AgentConfiguration, DEFAULT_SYSTEM_PROMPT

logger = logging.getLogger(__name__)


def ensure_default_admin_and_agent(db: Session) -> None:
    """
    Seed the initial administrator account and default bilingual AI agent configuration
    if none exist yet. Never seeds fake customers or fake call records.
    """
    admin_exists = db.query(AdminUser).first()
    if not admin_exists:
        admin = AdminUser(
            email=settings.DEFAULT_ADMIN_EMAIL.lower().strip(),
            full_name=settings.DEFAULT_ADMIN_NAME,
            hashed_password=hash_password(settings.DEFAULT_ADMIN_PASSWORD),
            is_active=True,
            is_superuser=True,
        )
        db.add(admin)
        logger.info("Seeded default admin account: %s", admin.email)
    elif admin_exists.email == "admin@voiceai.local" and settings.DEFAULT_ADMIN_EMAIL != "admin@voiceai.local":
        admin_exists.email = settings.DEFAULT_ADMIN_EMAIL.lower().strip()

    agent_exists = db.query(AgentConfiguration.id).filter(AgentConfiguration.is_active.is_(True)).first()
    if not agent_exists:
        agent = AgentConfiguration(
            name="Bilingual Telugu & English Voice Assistant",
            business_name="Your Business",
            call_purpose="Polite customer check-in and assistance in Telugu and English",
            system_prompt=DEFAULT_SYSTEM_PROMPT,
            default_language="te-IN / en-IN",
            lyzr_agent_id=settings.LYZR_AGENT_ID or None,
            is_active=True,
        )
        db.add(agent)
        logger.info("Seeded default active AI agent configuration.")

    db.commit()
