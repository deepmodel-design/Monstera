"""Swappable read-only raw data interface. No account/session management or order API.
Real HTTP is not wired into dashboard/runner/CLI and must not be enabled without
independent rights verification and owner consent. No credentials stored.
"""
from dataclasses import dataclass
from datetime import datetime,timezone
from typing import Protocol
from urllib.parse import urlencode,urlsplit
from urllib.request import Request,build_opener,HTTPRedirectHandler,ProxyHandler
from urllib.error import HTTPError,URLError
from threading import Lock
import json,re,time,hashlib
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

class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):raise PermissionError("redirect forbidden")

class KiteRawHTTP:
    """Opt-in raw reads only via exact allowlisted routes. Not instantiated by app.
    Credentials injected from an external authorized session, not generated here.
    Raw response lives in memory; caller may not persist or display it unless
    independently authorized. This channel is not integrated with strategy inputs.
    """
    def __init__(self,grant,api_key,access_token,*,explicit_enable=False,clock=None):
        if explicit_enable is not True:raise PermissionError("real raw adapter disabled")
        self._clock=clock or (lambda:datetime.now(timezone.utc))
        grant.authorize(self._clock())
        if not isinstance(api_key,str) or not isinstance(access_token,str) or not all(re.fullmatch(r"[A-Za-z0-9_\-.]{8,256}",x) for x in (api_key,access_token)):raise ValueError("invalid injected credential format")
        self._grant=grant;self._auth="token "+api_key+":"+access_token
        self._opener=build_opener(_NoRedirect(),ProxyHandler({}));self._lock=Lock();self._last=0.0;self._invalidated=False
    def read(self,url):
        with self._lock:
            self._grant.authorize(self._clock())
            if self._invalidated:raise PermissionError("expired session; external manual authorization required")
            ReadOnlyPolicy.authorize("GET",url,self._grant.rights,Use.RESEARCH)
            path=urlsplit(url).path
            # Global conservative 1 request/second even for history; no tight retry.
            wait=1-(time.monotonic()-self._last)
            if wait>0:time.sleep(wait)
            self._grant.authorize(self._clock())
            req=Request(url,method="GET",headers={"Authorization":self._auth,"X-Kite-Version":"3","Accept":"application/json,text/csv","Accept-Encoding":"identity"})
            self._last=time.monotonic()
            try:
                with self._opener.open(req,timeout=15) as r:
                    if r.geturl()!=url:raise PermissionError("redirect forbidden")
                    body=r.read(32*1024*1024+1)
                    if len(body)>32*1024*1024:raise ValueError("response size limit")
                    return r.headers.get_content_type(),body
            except HTTPError as e:
                if e.code in (401,403):self._invalidated=True
                raise RuntimeError("Kite read failed HTTP "+str(e.code)+"; no automatic retry") from None
            except URLError:raise RuntimeError("Kite read unavailable; do not use stale data") from None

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
        if type(token)!=int or token<=0 or interval not in ("5minute","day"):raise ValueError("positive verified cash token and interval required")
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
        "blockers":["written permission for automated decision support, storage and derived private display/alerts",
            "authorized exchange/vendor data feed, complete point-in-time security master/surveillance, historical data and corporate actions",
            "real historical costs, taxes, inflation, benchmark NAV and validated chronological holdout",
            "owner-approved risk, capital and timeframe restrictions; employer preclearance",
            "calibration and benchmark criteria, ≥3 months prospective real-market paper evidence",
            "authenticated private deployment, approved Telegram recipient and explicit final activation"],
        "sources":["https://kite.trade/docs/connect/v3/market-quotes/","https://kite.trade/docs/connect/v3/exceptions/",
            "https://kite.trade/docs/connect/v3/websocket/","https://support.zerodha.com/category/trading-and-markets/general-kite/kite-api/articles/can-i-use-historical-and-live-data-taken-from-kite-connect-api-on-other-platforms",
            "https://nsearchives.nseindia.com/web/sites/default/files/inline-files/Non_Display_Policy.pdf"]}
