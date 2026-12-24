"""Swappable read-only raw data interface. No account/session management or order API.
Real HTTP is intentionally disabled in this offline build even if a claimed
grant is provided. No credentials stored.
"""
from dataclasses import dataclass
from datetime import datetime,timezone
from typing import Protocol
from urllib.parse import urlencode
import json,re,hashlib
from .contracts import aware,digest
from .access import ReadOnlyPolicy,Rights,Use
from .universe import IST,EligibleRow

BASE="https://api.kite.trade"
class RawTransport(Protocol):
    def read(self,url:str)->tuple[str,bytes]:...

@dataclass(frozen=True,slots=True)
class ProviderGrant:
    rights:Rights
    approved_by_owner:bool
    automated_use_verified:bool
    permission_reference:str
    valid_from:datetime
    valid_until:datetime
    def __post_init__(self):
        aware(self.valid_from);aware(self.valid_until)
        if self.valid_until<=self.valid_from:raise ValueError("invalid grant dates")
    def authorize(self,at):
        aware(at)
        if (self.rights.provider!="kite" or not self.rights.allows(Use.RESEARCH) or self.approved_by_owner is not True or self.automated_use_verified is not True or
            not self.permission_reference.strip() or not self.valid_from<=at<self.valid_until):
            raise PermissionError("independent provider rights and explicit owner consent required")
        # Raw-only authorization cannot imply storage, display, redistribution or messaging.

class KiteRawHTTP:
    """Deliberately non-operational in this build; even a claimed grant cannot enable it.
    A future independently reviewed implementation must verify actual rights,
    authorized runtime, candle completeness and end-to-end research latency.
    """
    def __init__(self,grant,api_key,access_token,*,explicit_enable=False,clock=None):
        raise PermissionError("Kite live transport disabled: source rights, data integrity and operational validation pending")

    def read(self,url):
        raise PermissionError("real data unavailable in offline build")

@dataclass(frozen=True,slots=True)
class RawResponse:
    source:str
    requested_at:datetime
    received_at:datetime
    mime_type:str
    sha256:str
    body:bytes

class KiteReadAdapter:
    """Construct typed cash-equity raw requests; injected transport for testing.
    Exact same route allowlist applied independently before the transport call.
    A RawResponse is not a verified tradable universe or a live signal.
    """
    def __init__(self,transport:RawTransport,rights:Rights,clock=None):
        self._transport=transport;self._rights=rights;self._clock=clock or (lambda:datetime.now(timezone.utc))
    def _request(self,path,params=()):
        if self._rights.provider != "synthetic":raise PermissionError("offline fixture adapter only")
        url=BASE+path+("?"+urlencode(params) if params else "")
        ReadOnlyPolicy.authorize("GET",url,self._rights,Use.RESEARCH)
        at=self._clock();ctype,body=self._transport.read(url);end=self._clock()
        if end<at or not isinstance(body,bytes) or not body:raise ValueError("invalid provider envelope")
        return RawResponse(url,at,end,ctype,hashlib.sha256(body).hexdigest(),body)
    def instruments(self,exchange):
        if exchange not in ("NSE","BSE"):raise ValueError("cash exchange only")
        r=self._request("/instruments/"+exchange)
        if r.mime_type not in ("text/csv","application/octet-stream","text/plain"):raise ValueError("instrument CSV missing")
        return r
    def quotes(self,keys):
        keys=tuple(keys)
        if not 1<=len(keys)<=500 or len(set(keys))!=len(keys) or any(not re.fullmatch(r"(NSE|BSE):[A-Z0-9&_.-]{1,30}",k) for k in keys):raise ValueError("invalid cash-equity quote keys")
        r=self._request("/quote",tuple(("i",k) for k in keys))
        data=self._json(r)
        if set(data)!=set(keys):raise ValueError("quote coverage incomplete or unexpected key")
        return r
    def history(self,eligible,interval,start,end):
        if not isinstance(eligible,EligibleRow) or eligible.issues or not eligible.instrument.eligibility_verified or not eligible.instrument.listed or eligible.instrument.restrictions or eligible.instrument.exchange not in ("NSE","BSE"):raise ValueError("verified eligible cash identity required")
        token=eligible.token
        if type(token)!=int or token<=0 or interval not in ("minute","5minute","15minute","60minute","day"):raise ValueError("positive verified cash token and interval required")
        aware(start);aware(end)
        if start>=end:raise ValueError("invalid historical period")
        r=self._request("/instruments/historical/"+str(token)+"/"+interval,
            (("from",start.astimezone(IST).strftime("%Y-%m-%d %H:%M:%S")),("to",end.astimezone(IST).strftime("%Y-%m-%d %H:%M:%S")),("continuous","0"),("oi","0")))
        data=self._json(r)
        if not isinstance(data.get("candles"),list):raise ValueError("missing candles")
        return r
    @staticmethod
    def _json(r):
        if r.mime_type!="application/json":raise ValueError("JSON content type required")
        data=json.loads(r.body)
        if data.get("status")!="success" or not isinstance(data.get("data"),dict):raise ValueError("provider data unavailable")
        return data["data"]

def integration_readiness():
    return {"build":"OFFLINE_FIXTURE","live_alerts":False,"real_data":False,"provider":"unselected",
        "blockers":["verified personal research and derived forecast retention/scoring rights; no raw retention or redistribution",
            "Kite-only verified personal research rights and complete point-in-time identity, history and corporate actions",
            "real historical costs, taxes, inflation, benchmark NAV and validated chronological holdout",
            "owner-approved risk, capital and timeframe restrictions; employer preclearance",
            "calibration and benchmark criteria, ≥3 months prospective permitted frozen forecast evidence; no paper execution validation",
            "authenticated private personal deployment, measured data-quality and latency gates, explicit final activation"],
        "sources":["https://kite.trade/docs/connect/v3/market-quotes/","https://kite.trade/docs/connect/v3/exceptions/",
            "https://kite.trade/docs/connect/v3/websocket/","https://support.zerodha.com/category/trading-and-markets/general-kite/kite-api/articles/can-i-use-historical-and-live-data-taken-from-kite-connect-api-on-other-platforms",
            "https://nsearchives.nseindia.com/web/sites/default/files/inline-files/Non_Display_Policy.pdf"]}
