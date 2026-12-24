"""Private delivery boundary for a future authorized adapter.
Current release never exposes or invokes external Telegram transport.
"""
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from .contracts import Stage,aware
from .access import Rights,Use

class PrivateDelivery(Protocol):
    def send_text(self,recipient:str,text:str)->str:...

@dataclass(frozen=True,slots=True)
class DeliveryGrant:
    recipient:str
    owner_approved:bool
    private_recipient_verified:bool
    rights:tuple[Rights,...]
    expires_at:datetime
    def __post_init__(self):
        aware(self.expires_at)
        if not self.recipient.strip() or not isinstance(self.rights,tuple):raise ValueError("explicit recipient and immutable rights required")

def authorize_private_delivery(grant,stage,asof,*,kill_switch=True,real_market_calibrated=False,owner_activation=False):
    aware(asof)
    if (kill_switch is not False or owner_activation is not True or real_market_calibrated is not True or stage!=Stage.VALIDATED
        or grant.owner_approved is not True or grant.private_recipient_verified is not True or asof>=grant.expires_at
        or not grant.rights or any(not r.allows(Use.TELEGRAM) or not r.allows(Use.DISPLAY) or r.provider=="synthetic" for r in grant.rights)):
        raise PermissionError("private external delivery gate failed")
    # Final integration disabled deliberately: cannot bypass by setting input flags.
    raise PermissionError("live Telegram transport not activated in offline release")

def deliver_research_preview(*args,**kwargs):
    raise PermissionError("Research-only alerts are local and cannot be sent externally")
