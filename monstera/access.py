"""Policy only. No network transport, credentials, API session or order capability."""
from urllib.parse import urlsplit, parse_qsl
import re
from enum import StrEnum
from dataclasses import dataclass

class Use(StrEnum):
    RESEARCH = "research"
    STORAGE = "storage"
    PAPER = "paper"
    DISPLAY = "private_display"
    TELEGRAM = "telegram"
    FORECAST = "forecast"
    OUTCOME = "forecast_outcome"
    EXTERNAL_AI = "external_ai"

@dataclass(frozen=True,slots=True)
class Rights:
    id: str
    provider: str
    permitted: frozenset[Use]
    verified: bool = False
    def allows(self,use: Use) -> bool:
        # These are software-enforced v1 restrictions, not a license grant.
        # A permissive configuration cannot override prohibited uses of real data.
        if self.provider != "synthetic" and use in (
            Use.PAPER, Use.STORAGE, Use.DISPLAY, Use.TELEGRAM,
            Use.FORECAST, Use.OUTCOME, Use.EXTERNAL_AI
        ):
            return False
        return self.verified is True and isinstance(use,Use) and use in self.permitted

class ReadOnlyPolicy:
    # Documentation-based path whitelist; no HTTP implementation in module 1.
    # Account reads absent until specific approval. No /session/token, no /orders.
    routes = {
        "/instruments": frozenset(),
        "/instruments/NSE": frozenset(),
        "/instruments/BSE": frozenset(),
        "/quote": frozenset({"i"}),
        "/quote/ohlc": frozenset({"i"}),
        "/quote/ltp": frozenset({"i"}),
    }
    @classmethod
    def authorize(cls, method:str, url:str, rights: Rights, use: Use=Use.RESEARCH) -> None:
        if not rights.allows(use): raise PermissionError("data usage not verified")
        if method != "GET": raise PermissionError("GET only")
        try:
            if any(ord(c)<33 or ord(c)==127 for c in url): raise ValueError()
            p=urlsplit(url)
            if p.scheme!="https" or p.netloc!="api.kite.trade" or p.fragment or "%" in p.path or "\\" in p.path:
                raise ValueError()
            allowed=cls.routes.get(p.path)
            if allowed is None and re.fullmatch(r"/instruments/historical/[1-9][0-9]*/(minute|day|3minute|5minute|10minute|15minute|30minute|60minute)",p.path):
                allowed=frozenset({"from","to","continuous","oi"})
            if allowed is None: raise ValueError()
            if not {k for k,v in parse_qsl(p.query,keep_blank_values=True,strict_parsing=True)}<=allowed: raise ValueError()
        except (ValueError,TypeError):
            raise PermissionError("URL outside read-only allowlist") from None
