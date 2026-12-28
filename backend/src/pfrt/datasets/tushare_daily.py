"""Opt-in Tushare A-share daily adapter. Remote responses are mutable."""
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
import hashlib
import json
import re
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener, HTTPRedirectHandler

from .provider_management import CredentialReferences
from .registry import ProviderAccessDenied, ProviderRateLimited, ProviderTransportError

ENDPOINT = 'https://api.tushare.pro'
FIELDS = ('ts_code', 'trade_date', 'open', 'high', 'low', 'close', 'vol', 'amount')
CODE = re.compile(r'[0-9]{6}\.(SH|SZ|BJ)\Z')
MAX_RESPONSE = 4 * 1024 * 1024


class RemoteUnavailable(ProviderTransportError):
    pass


class RemoteRateLimited(ProviderRateLimited):
    def __init__(self, message, retry_seconds=60):
        super().__init__(message)
        self.retry_seconds=retry_seconds


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise PermissionError('REMOTE_REDIRECT_DENIED')


class TushareDailyProvider:
    """One mapped stock per request window. No remote snapshot guarantee."""
    stable_cursor = False

    def __init__(self, authorization, credential_ref, instruments, *, credentials=None,
                 requests_per_minute=30, transport=None):
        if type(requests_per_minute) is not int or not 1 <= requests_per_minute <= 50:
            raise ValueError('REMOTE_RATE_LIMIT')
        if not isinstance(instruments, dict) or not instruments or len(instruments) > 10000:
            raise ValueError('REMOTE_IDENTITY_MAP')
        if any(not isinstance(k,str) or not k or len(k)>80 or not isinstance(v,str)
               or not CODE.fullmatch(v) for k,v in instruments.items()):
            raise ValueError('REMOTE_IDENTITY_MAP')
        if len(set(instruments.values())) != len(instruments):
            raise ValueError('REMOTE_IDENTITY_MAP')
        self.authorization = authorization
        self.credential_ref = credential_ref
        self.credentials = credentials or CredentialReferences()
        self.instruments = dict(instruments)
        self.interval = 60 / requests_per_minute
        self._lock = threading.Lock()
        self._next = 0.0
        self._transport = transport or self._http

    @staticmethod
    def _http(body):
        req = Request(ENDPOINT, data=body, headers={'Content-Type':'application/json'}, method='POST')
        try:
            with build_opener(_NoRedirect).open(req, timeout=20) as response:
                data = response.read(MAX_RESPONSE + 1)
        except HTTPError as exc:
            if exc.code == 429:
                delay=60
                value=exc.headers.get('Retry-After','') if exc.headers else ''
                try:
                    if value.isdigit():delay=max(60,int(value))
                    elif value:
                        from email.utils import parsedate_to_datetime
                        from datetime import datetime, timezone
                        delay=max(60,(parsedate_to_datetime(value)-datetime.now(timezone.utc)).total_seconds())
                except (ValueError,TypeError,OverflowError):pass
                raise RemoteRateLimited('REMOTE_RATE_LIMITED',delay) from None
            if exc.code in (401,403):
                raise ProviderAccessDenied('REMOTE_AUTHORIZATION') from None
            raise RemoteUnavailable('REMOTE_HTTP_ERROR') from None
        except (URLError, TimeoutError, OSError):
            raise RemoteUnavailable('REMOTE_UNAVAILABLE') from None
        if len(data)>MAX_RESPONSE:
            raise ValueError('REMOTE_RESPONSE_LIMIT')
        return data

    def check(self):
        # Configuration and credential availability only. No network call.
        self.authorization.require('daily')
        self.credentials.resolve(self.credential_ref)

    def _wait(self, cancelled):
        with self._lock:
            while time.monotonic() < self._next:
                if cancelled():
                    raise RuntimeError('PROVIDER_CANCELLED')
                time.sleep(min(.05, max(0, self._next-time.monotonic())))
            self._next = time.monotonic() + self.interval

    def fetch_page_cancelled(self, request, cancelled):
        self.authorization.require('daily')
        if request.dataset!='daily' or request.frequency!='1d' or len(request.instruments)!=1:
            raise ValueError('REMOTE_SCOPE')
        instrument=request.instruments[0]
        if instrument not in self.instruments:
            raise ValueError('REMOTE_IDENTITY_UNKNOWN')
        start, end = date.fromisoformat(request.start), date.fromisoformat(request.end)
        binding=hashlib.sha256(json.dumps([instrument,request.start,request.end,request.batch_size]).encode()).hexdigest()
        if request.cursor:
            parts=request.cursor.split(':')
            if len(parts)!=2 or parts[0]!=binding or not parts[1].isdigit():
                raise ValueError('REMOTE_CURSOR')
            cursor=date.fromordinal(int(parts[1]))
            if not start<=cursor<=end:
                raise ValueError('REMOTE_CURSOR')
        else:
            cursor=start
        # Empty windows are skipped without claiming that a security was suspended.
        while cursor<=end:
            stop=min(end,cursor+timedelta(days=min(request.batch_size,300)-1))
            self._wait(cancelled)
            if cancelled():raise RuntimeError('PROVIDER_CANCELLED')
            self.authorization.require('daily')
            token=self.credentials.resolve(self.credential_ref)
            body=json.dumps(dict(api_name='daily',token=token,fields=','.join(FIELDS),
                params=dict(ts_code=self.instruments[instrument],start_date=cursor.strftime('%Y%m%d'),
                            end_date=stop.strftime('%Y%m%d')))).encode()
            try:
                raw=self._transport(body)
            except RemoteRateLimited as exc:
                with self._lock:self._next=max(self._next,time.monotonic()+exc.retry_seconds)
                raise
            response_hash=hashlib.sha256(raw).hexdigest()
            try:
                result=json.loads(raw,parse_float=Decimal)
                code=result['code']
                if code in (40101,40204):raise PermissionError('REMOTE_AUTHORIZATION')
                if code==40203:
                    with self._lock:self._next=max(self._next,time.monotonic()+60)
                    raise RemoteRateLimited('REMOTE_PERMISSION_OR_RATE_LIMIT')
                if code!=0:raise RemoteUnavailable('REMOTE_QUERY_FAILED')
                data=result['data']
                if result.get('has_more') or data.get('has_more'):
                    raise ValueError('REMOTE_TRUNCATED')
                fields, items=data['fields'],data['items']
                if not isinstance(fields,list) or len(fields)!=len(set(fields)) or set(fields)!=set(FIELDS):
                    raise ValueError('REMOTE_FIELDS')
                if not isinstance(items,list) or len(items)>request.batch_size:
                    raise ValueError('REMOTE_PAGE_SIZE')
                rows=[]; seen=set()
                for item in items:
                    if not isinstance(item,list) or len(item)!=len(fields):raise ValueError('REMOTE_ROW')
                    row=dict(zip(fields,item))
                    if row['ts_code']!=self.instruments[instrument]:raise ValueError('REMOTE_IDENTITY')
                    d=date.fromisoformat(str(row['trade_date'])[:4]+'-'+str(row['trade_date'])[4:6]+'-'+str(row['trade_date'])[6:])
                    if not cursor<=d<=stop or d in seen:raise ValueError('REMOTE_DATE')
                    seen.add(d)
                    values={}
                    for name in FIELDS[2:]:
                        value=Decimal(str(row[name]))
                        if not value.is_finite() or value<0 or len(str(value))>64:
                            raise ValueError('REMOTE_NUMBER')
                        values[name]=str(value)
                    rows.append(dict(instrument_id=instrument,trade_date=d.isoformat(),
                        open=values['open'],high=values['high'],low=values['low'],close=values['close'],
                        volume=values['vol'],turnover=values['amount'],response_sha256=response_hash,\n                        response_hash_kind='RAW_HTTP_RESPONSE',
                        source_volume_unit='hands',source_turnover_unit='thousand_yuan',
                        source_price_unit='CNY',price_basis='UNADJUSTED',
                        upstream_source='tushare_pro',source_independence='NOT_VERIFIED'))
                rows.sort(key=lambda r:r['trade_date'])
            except (KeyError, TypeError, InvalidOperation, OverflowError, ValueError):
                raise ValueError('REMOTE_RESPONSE_INVALID') from None
            next_date=stop+timedelta(days=1)
            next_cursor=f'{binding}:{next_date.toordinal()}' if next_date<=end else None
            if rows or next_cursor is None:
                return rows,next_cursor
            cursor=next_date
        return [],None

    def fetch_page(self, request):
        return self.fetch_page_cancelled(request, lambda:False)
