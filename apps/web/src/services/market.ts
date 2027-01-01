import type { Bars } from '../../../../packages/contracts/market';
import { mockPrototypeAdapter, type DemoCandle } from './prototype';

export type MarketPeriod = '1d' | '1w' | '1M' | 'intraday';
export type MarketPriceView = 'raw' | 'adjusted';
export type MarketBar = {
  instrumentId: string; time: string; period: string;
  open: number | null; high: number | null; low: number | null; close: number | null;
  volume: number; turnover: number; status: 'TRADING' | 'SUSPENDED'; source: string; currency: string;
  quality: string; eventTime: string; availableAt: string; revision: number;
};
export type MarketQuery = {
  instrumentId: string; start: string; end: string; asOf: string; version: string;
  priceView: MarketPriceView; anchor: string; period: MarketPeriod;
};
export type MarketDataResult = {
  bars: MarketBar[]; version: string; source: string; quality: string; synthetic: boolean;
  asOf: string; priceView: MarketPriceView; receivedAt: string; completeness: 'COMPLETE';
  missingTradingDates: string[] | null; zeroVolumeCount: number; warnings: string[];
};
export interface MarketService { getBars(query: MarketQuery, signal?: AbortSignal): Promise<MarketDataResult> }

export class MarketDataError extends Error {
  constructor(message: string, readonly status?: number, readonly code?: string) { super(message); this.name = 'MarketDataError'; }
}
type FetchLike = (input: RequestInfo | URL, init?: RequestInit) => Promise<Response>;
type ApiBar = { instrument_id: string; period: string; trade_date: string; open: string | number | null; high: string | number | null; low: string | number | null; close: string | number | null; volume: string | number; turnover: string | number; status: string; source: string; currency: string; quality: string; event_time: string; available_at: string; revision: number; price_view?: string };
type BarsEnvelope = { version: string; source: string; quality: string; synthetic: true; as_of: string; price_view: MarketPriceView; rows: ApiBar[]; returned_count: number; completeness: 'COMPLETE' };
type CalendarEnvelope = { version: string; sessions: Record<string, string[][]> };

function decimal(value: string | number | null, field: string): number | null {
  if (value === null) return null;
  if (typeof value !== 'string' && typeof value !== 'number') throw new MarketDataError(`行情字段 ${field} 类型不正确`);
  if (typeof value === 'string' && !/^-?\d+(?:\.\d+)?$/.test(value)) throw new MarketDataError(`行情字段 ${field} 不是规范十进制数`);
  const number = Number(value);
  if (!Number.isFinite(number)) throw new MarketDataError(`行情字段 ${field} 不是有限数值`);
  return number;
}

function mapAndValidate(rows: ApiBar[], query: MarketQuery): { bars: MarketBar[]; zeroVolumeCount: number } {
  let previousDate = ''; let zeroVolumeCount = 0;
  const dates = new Set<string>();
  const bars = rows.map((row, index) => {
    if (row.instrument_id !== query.instrumentId) throw new MarketDataError(`返回证券标识不匹配：第 ${index + 1} 行`);
    if (row.period !== '1d') throw new MarketDataError(`当前 API 仅声明 1d 日线，收到 ${row.period}`);
    if (!/^\d{4}-\d{2}-\d{2}$/.test(row.trade_date) || row.trade_date < query.start || row.trade_date > query.end) throw new MarketDataError(`交易日越界或格式错误：${row.trade_date}`);
    if (dates.has(row.trade_date)) throw new MarketDataError(`重复交易日记录：${row.trade_date}`);
    if (previousDate && row.trade_date < previousDate) throw new MarketDataError(`行情时间排序错误：${previousDate} 之后收到 ${row.trade_date}`);
    dates.add(row.trade_date); previousDate = row.trade_date;
    if (row.status !== 'TRADING' && row.status !== 'SUSPENDED') throw new MarketDataError(`未知交易状态：${row.status}`);
    if (row.quality !== 'VALID') throw new MarketDataError(`行情行质量未通过：${row.trade_date} · ${row.quality}`);
    if (row.currency !== 'CNY') throw new MarketDataError(`行情币种不符合当前 API 契约：${row.currency}`);
    const open = decimal(row.open, 'open'), high = decimal(row.high, 'high'), low = decimal(row.low, 'low'), close = decimal(row.close, 'close');
    const volume = decimal(row.volume, 'volume'), turnover = decimal(row.turnover, 'turnover');
    if (volume === null || !Number.isSafeInteger(volume) || volume < 0) throw new MarketDataError(`成交量不是非负整数：${row.trade_date}`);
    if (turnover === null || turnover < 0) throw new MarketDataError(`成交额不是非负数：${row.trade_date}`);
    if (volume === 0) zeroVolumeCount++;
    if (row.status === 'SUSPENDED') {
      if (open !== null || high !== null || low !== null || close !== null || volume !== 0 || turnover !== 0) throw new MarketDataError(`暂停交易行包含价格或成交：${row.trade_date}`);
    } else if (open === null || high === null || low === null || close === null || low <= 0 || open <= 0 || high <= 0 || close <= 0 || !(low <= Math.min(open, close) && Math.max(open, close) <= high)) {
      throw new MarketDataError(`OHLC 关系无效：${row.trade_date}`);
    }
    if (!Number.isInteger(row.revision) || row.revision < 1 || !row.source || !row.event_time || !row.available_at) throw new MarketDataError(`行情来源/时间/修订字段不完整：${row.trade_date}`);
    return { instrumentId: row.instrument_id, time: row.trade_date, period: row.period, open, high, low, close, volume, turnover, status: row.status as MarketBar['status'], source: row.source, currency: row.currency, quality: row.quality, eventTime: row.event_time, availableAt: row.available_at, revision: row.revision };
  });
  return { bars, zeroVolumeCount };
}

function aggregateDailyBars(bars:MarketBar[],period:'1w'|'1M'):MarketBar[] {
  const groups=new Map<string,MarketBar[]>();
  for(const bar of bars){
    let key:string;
    if(period==='1M')key=bar.time.slice(0,7);
    else {const date=new Date(`${bar.time}T00:00:00Z`),offset=(date.getUTCDay()+6)%7;date.setUTCDate(date.getUTCDate()-offset);key=date.toISOString().slice(0,10)}
    const group=groups.get(key)||[];group.push(bar);groups.set(key,group);
  }
  return [...groups.values()].map(group=>{
    const trading=group.filter(bar=>bar.status==='TRADING'),first=trading[0],last=trading.at(-1);
    const high=trading.flatMap(bar=>bar.high===null?[]:[bar.high]),low=trading.flatMap(bar=>bar.low===null?[]:[bar.low]);
    const volume=group.reduce((sum,bar)=>sum+bar.volume,0),turnover=group.reduce((sum,bar)=>sum+bar.turnover,0);
    if(!Number.isSafeInteger(volume)||!Number.isFinite(turnover))throw new MarketDataError('聚合成交量或成交额超出安全数值范围');
    return {instrumentId:group[0].instrumentId,time:group[0].time,period,open:first?.open??null,
      high:high.length?Math.max(...high):null,low:low.length?Math.min(...low):null,close:last?.close??null,
      volume,turnover,status:trading.length?'TRADING':'SUSPENDED',source:group[0].source,
      currency:group[0].currency,quality:'VALID',eventTime:group.at(-1)!.eventTime,
      availableAt:group.at(-1)!.availableAt,revision:Math.max(...group.map(bar=>bar.revision))};
  });
}

export function createApiMarketService(options: { baseUrl?: string; fetchImpl?: FetchLike; getAuthorization?: () => string | undefined; timeoutMs?: number } = {}): MarketService {
  const baseUrl = (options.baseUrl || 'http://127.0.0.1:8785').replace(/\/$/, ''); const fetchImpl = options.fetchImpl || fetch;
  async function request(path: string, init: RequestInit, signal?: AbortSignal): Promise<Response> {
    if (signal?.aborted) throw new MarketDataError('行情请求已取消');
    const controller = new AbortController(); const timer = setTimeout(() => controller.abort(), options.timeoutMs ?? 15000);
    const cancel = () => controller.abort(signal?.reason); signal?.addEventListener('abort', cancel, { once: true });
    try {
      const authorization = options.getAuthorization?.();
      return await fetchImpl(baseUrl + path, { ...init, credentials: 'include', signal: controller.signal, headers: { ...(init.headers || {}), ...(authorization ? { Authorization: authorization } : {}) } });
    } catch (error) {
      if (signal?.aborted) throw new MarketDataError('行情请求已取消');
      if (controller.signal.aborted) throw new MarketDataError('行情 API 请求超时');
      throw new MarketDataError(error instanceof Error ? error.message : '行情 API 请求失败');
    } finally { clearTimeout(timer); signal?.removeEventListener('abort', cancel); }
  }
  async function responseBody<T>(response: Response): Promise<T> {
    if (!response.ok) { const body = await response.json().catch(() => ({})) as { code?: string; detail?: string }; throw new MarketDataError(body.code || body.detail || `HTTP ${response.status}`, response.status, body.code); }
    return await response.json() as T;
  }
  return {
    async getBars(query, signal) {
      if (query.period === 'intraday') throw new MarketDataError('后端当前没有分钟线 API；未切换到其他数据源', 501, 'PERIOD_UNSUPPORTED');
      if (!/^[a-f0-9]{32}$/.test(query.version)) throw new MarketDataError('行情查询缺少有效数据版本', 422, 'VERSION_ID');
      const body: Bars = { instrument_id: query.instrumentId, start: query.start, end: query.end, as_of: query.asOf, price_view: query.priceView, anchor: query.anchor, version: query.version };
      const barsResponse = await responseBody<BarsEnvelope>(await request('/api/v1/bars', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }, signal));
      if (barsResponse.version !== query.version || barsResponse.as_of !== query.asOf || barsResponse.price_view !== query.priceView || barsResponse.synthetic !== true || barsResponse.completeness !== 'COMPLETE' || barsResponse.returned_count !== barsResponse.rows.length) throw new MarketDataError('行情响应版本、时点、口径或完整性与请求不一致');
      const checked = mapAndValidate(barsResponse.rows, {...query,period:'1d'});
      const outputBars=query.period==='1d'?checked.bars:aggregateDailyBars(checked.bars,query.period);
      let missingTradingDates: string[] | null = null; const warnings: string[] = [];
      if(query.period!=='1d')warnings.push(`${query.period==='1w'?'周K':'月K'}由所选版本的 1d API 日线聚合；不代表独立周期源`);
      try {
        const calendar = await responseBody<CalendarEnvelope>(await request(`/api/v1/calendar?on=${encodeURIComponent(query.end)}`, { method: 'GET' }, signal));
        if (calendar.version !== query.version) warnings.push(`交易日历版本 ${calendar.version} 与行情版本 ${query.version} 不同，缺日校验为未知`);
        else { const sessions = Object.keys(calendar.sessions).filter(date => date >= query.start && date <= query.end).sort(); const found = new Set(checked.bars.map(bar => bar.time)); missingTradingDates = sessions.filter(date => !found.has(date)); if (missingTradingDates.length) warnings.push(`缺少 ${missingTradingDates.length} 个交易日行情记录`); }
      } catch (error) { warnings.push(`交易日历未能核对：${error instanceof Error ? error.message : '未知错误'}`); }
      return { bars: outputBars, version: barsResponse.version, source: barsResponse.source, quality: barsResponse.quality, synthetic: true, asOf: barsResponse.as_of, priceView: barsResponse.price_view, receivedAt: new Date().toISOString(), completeness: barsResponse.completeness, missingTradingDates, zeroVolumeCount: checked.zeroVolumeCount, warnings };
    },
  };
}

export function createDemoMarketService(adapter = mockPrototypeAdapter): MarketService {
  return {
    async getBars(query, signal) {
      if (signal?.aborted) throw new MarketDataError('行情请求已取消');
      const period = query.period === '1w' ? '周K' : query.period === '1M' ? '月K' : '日K';
      const rows: DemoCandle[] = await adapter.getCandles(query.instrumentId, period);
      const bars: MarketBar[] = rows.map(row => ({ instrumentId: query.instrumentId, time: row.time, period: query.period, open: row.open, high: row.high, low: row.low, close: row.close, volume: row.volume, turnover: 0, status: 'TRADING', source: 'SYNTHETIC / DEMO', currency: 'CNY', quality: 'DEMO', eventTime: `${row.time}T00:00:00Z`, availableAt: 'DEMO', revision: 1 }));
      return { bars, version: 'DEMO-2026.12', source: 'SYNTHETIC / DEMO', quality: '演示数据', synthetic: true, asOf: query.asOf, priceView: query.priceView, receivedAt: new Date().toISOString(), completeness: 'COMPLETE', missingTradingDates: null, zeroVolumeCount: bars.filter(row => row.volume === 0).length, warnings: [] };
    },
  };
}
