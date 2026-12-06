from abc import ABC, abstractmethod
from typing import Optional

from app.integrations.telephony.schemas import (
    CancelCallResult,
    OutboundCallRequest,
    OutboundCallResult,
)


class TelephonyProvider(ABC):
    """Abstract base class for provider-independent outbound telephony."""

    provider_name: str = "base"
    is_mock: bool = False
    supports_cancel: bool = False

    @abstractmethod
    async def initiate_outbound_call(self, request: OutboundCallRequest) -> OutboundCallResult:
        """Initiate an outbound call to the customer's verified mobile number."""
        raise NotImplementedError

    @abstractmethod
    async def cancel_call(self, provider_call_id: str) -> CancelCallResult:
        """Cancel or hang up an active call if supported by the provider."""
        raise NotImplementedError

    async def get_call_details(self, provider_call_id: str) -> Optional[dict]:
        """Optional fallback to poll call status/recording details from provider."""
        return None
