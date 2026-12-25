/** Centralized, explicitly synthetic prototype adapter. Never represents live market data. */
export type DemoSecurity = { id: string; code: string; name: string; market: string; price: string; change: string; percent: string; sector: string };
export type DemoCandle = { time: string; open: number; high: number; low: number; close: number; volume: number };
export type DemoFundamentals = { marketCap: string; pe: string; pb: string; revenue: string; grossMargin: string; netProfit: string; cashFlow: string; source: 'SYNTHETIC / DEMO'; version: string };
export type DemoResearchDefinition = { name: string; keyword: string; sector: string; direction: 'any' | 'up' | 'down'; minPrice: string };
export type DemoStrategy = { id: string; name: string; version: string; description: string; code: string; params: Record<string, number> };
export type DemoBacktest = { id: string; strategyId: string; status: 'completed'; source: 'SYNTHETIC / DEMO'; totalReturn: number; maxDrawdown: number; equity: number[]; drawdown: number[]; trades: Array<{ date: string; side: string; price: string; quantity: number }> };
export type DemoDataset = { id: string; name: string; version: string; rows: number; quality: string; source: string; updatedAt: string };
export type DemoValidation = { id: string; scope: string; status: 'completed'; passed: number; failed: number; checks: Array<{ name: string; result: '通过' | '失败'; detail: string }>; source: string };
export type DemoIndex = { name: string; code: string; value: string; change: string; percent: string; direction: 'up' | 'down'; sparkline: number[] };
export type DemoDistributionBucket = { label: string; count: number; tone: 'up' | 'down' | 'flat' };
export type DemoMarketScope = '全部' | '沪市' | '深市' | '创业板' | '科创板';
export type PrototypeAdapter = {
  searchSecurities(query: string): Promise<DemoSecurity[]>;
  getSecurities(): Promise<DemoSecurity[]>;
  getWatchlist(): Promise<string[]>;
  setWatchlist(ids: string[]): Promise<string[]>;
  getMarketOverview(): Promise<{ indexes: DemoIndex[]; breadth: { up: number; down: number; flat: number }; distribution: DemoDistributionBucket[]; distributionSampleCount: number; series: number[]; sectors: Array<{ name: string; percent: string; direction: 'up' | 'down' }> }>;
  getMarketDistribution(scope: DemoMarketScope): Promise<{ buckets: DemoDistributionBucket[]; sampleCount: number }>;
  getCandles(securityId: string, period: string): Promise<DemoCandle[]>;
  getFundamentals(securityId: string): Promise<DemoFundamentals>;
  getDashboardActivity(): Promise<{ tasks: Array<{ id: string; title: string; detail: string; status: string }>; news: Array<{ time: string; title: string }>; briefs: string[]; alerts: Array<{ title: string; detail: string; status: string }> }>;
  runResearch(definition: DemoResearchDefinition): Promise<DemoSecurity[]>;
  listResearchConfigs(): Promise<Array<{ id: string; definition: DemoResearchDefinition }>>;
  saveResearchConfig(definition: DemoResearchDefinition): Promise<string>;
  getResearchPool(): Promise<string[]>;
  addToResearchPool(ids: string[]): Promise<string[]>;
  getStrategies(): Promise<DemoStrategy[]>;
  runBacktest(strategy: DemoStrategy, params: Record<string, number>, progress?: (value: number) => void): Promise<DemoBacktest>;
  getDatasets(): Promise<DemoDataset[]>;
  simulateImport(fileName: string, progress?: (value: number) => void): Promise<DemoDataset>;
  runValidation(scope: string, progress?: (value: number) => void): Promise<DemoValidation>;
};

/** Notify the workspace shell about an explicitly synthetic user action. */
export function emitPrototypeActivity(kind: 'task' | 'log' | 'result' | 'message', text: string) {
  if (typeof window !== 'undefined') window.dispatchEvent(new CustomEvent('qs-prototype-activity', { detail: { kind, text } }));
}

const securities: DemoSecurity[] = [
  { id: 'DEMO-600519', code: '600519', name: '贵州茅台', market: '沪市', price: '1,713.00', change: '+7.00', percent: '+0.41%', sector: '食品饮料' },
  { id: 'DEMO-000001', code: '000001', name: '平安银行', market: '深市', price: '11.28', change: '-0.06', percent: '-0.53%', sector: '银行' },
  { id: 'DEMO-300750', code: '300750', name: '宁德时代', market: '深市', price: '207.20', change: '-1.82', percent: '-0.87%', sector: '电池' },
  { id: 'DEMO-002594', code: '002594', name: '比亚迪', market: '深市', price: '274.30', change: '+3.45', percent: '+1.28%', sector: '汽车整车' },
  { id: 'DEMO-9866', code: '09866.HK', name: '蔚来-SW', market: '港股', price: '53.85', change: '+2.20', percent: '+4.26%', sector: '汽车整车' },
  { id: 'DEMO-601318', code: '601318', name: '中国平安', market: '沪市', price: '45.82', change: '-0.22', percent: '-0.48%', sector: '保险' },
  { id: 'DEMO-600036', code: '600036', name: '招商银行', market: '沪市', price: '33.16', change: '-0.48', percent: '-1.43%', sector: '银行' },
  { id: 'DEMO-000858', code: '000858', name: '五粮液', market: '深市', price: '142.56', change: '+0.75', percent: '+0.53%', sector: '食品饮料' },
  { id: 'DEMO-300760', code: '300760', name: '迈瑞医疗', market: '深市', price: '301.20', change: '+2.20', percent: '+0.73%', sector: '医药生物' },
  { id: 'DEMO-000333', code: '000333', name: '美的集团', market: '深市', price: '72.38', change: '+0.81', percent: '+1.12%', sector: '家用电器' },
  { id: 'DEMO-00700', code: '00700.HK', name: '腾讯控股', market: '港股', price: '411.20', change: '+3.80', percent: '+0.93%', sector: '互联网' },
  { id: 'DEMO-AAPL', code: 'AAPL.US', name: '苹果', market: '美股', price: '232.10', change: '-0.62', percent: '-0.27%', sector: '科技硬件' },
];
const indexes: DemoIndex[] = [
  { name: '上证指数', code: '000001', value: '3,412.63', change: '+12.47', percent: '+0.37%', direction: 'up', sparkline: [28, 38, 33, 47, 40, 54, 48, 62, 55, 69, 60, 75] },
  { name: '深证成指', code: '399001', value: '10,942.17', change: '-18.73', percent: '-0.17%', direction: 'down', sparkline: [74, 68, 72, 58, 64, 51, 57, 43, 49, 37, 42, 30] },
  { name: '创业板指', code: '399006', value: '2,387.91', change: '-14.62', percent: '-0.61%', direction: 'down', sparkline: [78, 69, 73, 63, 66, 54, 58, 47, 50, 39, 44, 31] },
  { name: '沪深300', code: '000300', value: '4,027.36', change: '+6.28', percent: '+0.16%', direction: 'up', sparkline: [33, 42, 38, 49, 44, 55, 51, 62, 57, 68, 64, 76] },
  { name: '科创50', code: '000688', value: '1,028.74', change: '-5.93', percent: '-0.57%', direction: 'down', sparkline: [72, 63, 70, 57, 62, 50, 58, 46, 52, 40, 47, 34] },
];
const distributionRanges = [
  { label: '≤-7%', min: -Infinity, max: -7, tone: 'down' as const }, { label: '-7~-5%', min: -7, max: -5, tone: 'down' as const },
  { label: '-5~-3%', min: -5, max: -3, tone: 'down' as const }, { label: '-3~0%', min: -3, max: 0, tone: 'down' as const },
  { label: '0~3%', min: 0, max: 3, tone: 'up' as const }, { label: '3~5%', min: 3, max: 5, tone: 'up' as const },
  { label: '5~7%', min: 5, max: 7, tone: 'up' as const }, { label: '≥7%', min: 7, max: Infinity, tone: 'up' as const },
];
const overview = {
  indexes,
  breadth: { up: 2761, down: 2681, flat: 318 },
  distribution: distributionRanges.map(range => ({ label: range.label, tone: range.tone, count: securities.filter(item => { const value = Number(item.percent.replace('%', '')); return value >= range.min && value < range.max; }).length })),
  distributionSampleCount: securities.length,
  series: [34, 48, 42, 55, 49, 63, 57, 71, 64, 79, 73, 84, 76, 88, 81, 93],
  sectors: [
    { name: '汽车整车', percent: '+2.16%', direction: 'up' as const }, { name: '半导体', percent: '+1.37%', direction: 'up' as const },
    { name: '通信设备', percent: '+1.12%', direction: 'up' as const }, { name: '电池', percent: '+0.98%', direction: 'up' as const },
    { name: '新能源', percent: '+0.86%', direction: 'up' as const }, { name: '机械设备', percent: '+0.49%', direction: 'up' as const },
    { name: '医药生物', percent: '-0.32%', direction: 'down' as const }, { name: '银行', percent: '-0.41%', direction: 'down' as const },
    { name: '房地产', percent: '-0.73%', direction: 'down' as const },
  ],
};

const wait = () => new Promise<void>(resolve => setTimeout(resolve, 35));
export const mockPrototypeAdapter: PrototypeAdapter = {
  async searchSecurities(query) { await wait(); const q = query.trim().toLowerCase(); return q ? securities.filter(item => `${item.code} ${item.name} ${item.market}`.toLowerCase().includes(q)) : securities; },
  async getSecurities() { await wait(); return securities; },
  async getWatchlist() { await wait(); try { return JSON.parse(localStorage.getItem('qs.demo.watchlist') || '["DEMO-9866","DEMO-002594","DEMO-600519","DEMO-300750","DEMO-000858","DEMO-601318","DEMO-600036","DEMO-300760"]') as string[]; } catch { return ['DEMO-600519']; } },
  async setWatchlist(ids) { await wait(); const unique = [...new Set(ids)].filter(id => securities.some(item => item.id === id)); localStorage.setItem('qs.demo.watchlist', JSON.stringify(unique)); return unique; },
  async getMarketOverview() { await wait(); return overview; },
  async getMarketDistribution(scope) { await wait(); const sample = securities.filter(item => scope === '全部' || (scope === '创业板' ? item.code.startsWith('300') : scope === '科创板' ? item.code.startsWith('688') : item.market === scope)); return { sampleCount: sample.length, buckets: distributionRanges.map(range => ({ label: range.label, tone: range.tone, count: sample.filter(item => { const value = Number(item.percent.replace('%', '')); return value >= range.min && value < range.max; }).length })) }; },
  async getDashboardActivity() { await wait(); return {
    tasks: [
      { id: 'task-1', title: '新能源汽车行业季度跟踪', detail: '更新财务数据、行业景气度', status: '进行中' },
      { id: 'task-2', title: '蔚来（09866.HK）深度研究更新', detail: '补充 Q3 交付与销量数据', status: '进行中' },
      { id: 'task-3', title: '低空经济主题选股', detail: '更新筛选条件与因子', status: '待执行' },
      { id: 'task-4', title: '策略 v0.4 参数优化实验', detail: '优化窗口：MA/RSI 组合', status: '待执行' },
      { id: 'task-5', title: '行业因子有效性验证', detail: '更新至 2026-12-18', status: '待分析' },
    ],
    news: [
      { time: '14:20', title: '工信部：加快新能源汽车核心技术攻关，支持智能网联汽车发展' },
      { time: '13:45', title: '蔚来发布 Q3 财报：营收同比增长 19.4%，毛利率环比提升' },
      { time: '11:30', title: '央行：保持流动性合理充裕，支持实体经济稳增长' },
      { time: '10:05', title: '海外市场：美股三大指数收涨，纳指上涨 0.68%' },
    ],
    briefs: ['【行业】新能源汽车：需求韧性呈现，2027 年渗透率有望达 55%', '【公司】蔚来（09866.HK）：Q3 经营改善，产品周期进入加速期', '【策略】动量+价值组合：近 3 年年化收益 14.7%，最大回撤 6.8%', '【宏观】美联储维持利率不变，关注后续通胀与就业数据'],
    alerts: [
      { title: '动量轮动 v0.4', detail: '模拟运行 · DEMO', status: '+0.72%' },
      { title: '多因子增强 v0.3', detail: '模拟运行 · DEMO', status: '+0.41%' },
      { title: '行业相对强弱 v0.2', detail: '演示提醒 · DEMO', status: '关注' },
      { title: '均值回归 v0.5', detail: '演示状态 · DEMO', status: '异常示例' },
    ],
  }; },
  async getCandles(securityId, period) {
    await wait(); const seed = Math.max(1, securities.findIndex(item => item.id === securityId) + 1); const count = period === '周K' ? 36 : period === '月K' ? 24 : 90; let close = 42 + seed * 9;
    return Array.from({ length: count }, (_, index) => { const drift = Math.sin(index * .37 + seed) * 1.7 + Math.cos(index * .12 + seed) * .8 + .2; const open = close; close = Math.max(8, close + drift); const date = new Date(Date.UTC(2025, 0, 2 + index * (period === '日K' ? 1 : period === '周K' ? 7 : 30))).toISOString().slice(0, 10); return { time: date, open, close, high: Math.max(open, close) + .9, low: Math.min(open, close) - .9, volume: 700000 + Math.round((Math.sin(index) + 1.4) * 280000) }; });
  },
  async getFundamentals(securityId) { await wait(); const seed = Math.max(1, securities.findIndex(item => item.id === securityId) + 1); return { marketCap: `${(seed * 183 + 620).toLocaleString('zh-CN')} 亿元`, pe: `${(12 + seed * 1.7).toFixed(2)}`, pb: `${(1.2 + seed * .31).toFixed(2)}`, revenue: `${(seed * 24.8 + 93).toFixed(1)} 亿元`, grossMargin: `${(18 + seed * 2.6).toFixed(1)}%`, netProfit: `${(seed * 3.4 + 12).toFixed(1)} 亿元`, cashFlow: `${(seed * .7 - 5.2).toFixed(1)} 亿元`, source: 'SYNTHETIC / DEMO', version: 'DEMO-2026.12' }; },
  async runResearch(definition) { await wait(); const query = definition.keyword.trim().toLowerCase(); const min = Number(definition.minPrice) || 0; return securities.filter(item => (!query || `${item.code} ${item.name}`.toLowerCase().includes(query)) && (!definition.sector || item.sector === definition.sector) && (definition.direction === 'any' || (definition.direction === 'up') === !item.percent.startsWith('-')) && Number(item.price.replaceAll(',', '')) >= min); },
  async listResearchConfigs() { await wait(); try { return JSON.parse(localStorage.getItem('qs.demo.research.configs') || '[]') as Array<{ id: string; definition: DemoResearchDefinition }>; } catch { return []; } },
  async saveResearchConfig(definition) { await wait(); const current = await this.listResearchConfigs(); const id = `DEMO-RESEARCH-${Date.now()}`; localStorage.setItem('qs.demo.research.configs', JSON.stringify([...current, { id, definition }])); return id; },
  async getResearchPool() { await wait(); try { return JSON.parse(localStorage.getItem('qs.demo.research.pool') || '[]') as string[]; } catch { return []; } },
  async addToResearchPool(ids) { await wait(); const existing = await this.getResearchPool(); const next = [...new Set([...existing, ...ids])]; localStorage.setItem('qs.demo.research.pool', JSON.stringify(next)); return next; },
  async getStrategies() { await wait(); return [
    { id: 'S-001', name: '双均线趋势策略', version: 'v1.3.0', description: '短期均线上穿长期均线买入，下穿卖出。演示策略，不用于真实交易。', code: `class DualMA(Strategy):\n    def initialize(self):\n        self.short = param("short", 5)\n        self.long = param("long", 20)\n\n    def on_bar(self, ctx):\n        fast = MA(ctx.close, self.short)\n        slow = MA(ctx.close, self.long)\n        if crossover(fast, slow):\n            ctx.order_target_percent(1.0)\n        elif crossunder(fast, slow):\n            ctx.order_target_percent(0.0)`, params: { short: 5, long: 20 } },
    { id: 'S-002', name: 'RSI 反转策略', version: 'v0.9.2', description: '超卖区间反转演示。', code: `class RSIMeanReversion(Strategy):\n    def on_bar(self, ctx):\n        rsi = RSI(ctx.close, 14)\n        if rsi < 30: ctx.buy()\n        if rsi > 65: ctx.sell()`, params: { period: 14, oversold: 30, exit: 65 } },
    { id: 'S-003', name: '低波动择时策略', version: 'v0.5.1', description: '波动率过滤演示。', code: `class LowVolatility(Strategy):\n    def on_bar(self, ctx):\n        vol = STD(ctx.returns, 20)\n        if vol < param("threshold", 0.02):\n            ctx.target_weight(0.6)`, params: { window: 20, threshold: 0.02 } },
  ] as DemoStrategy[]; },
  async runBacktest(strategy, params, progress) { for (const value of [12, 29, 53, 78, 100]) { await new Promise(resolve => setTimeout(resolve, 110)); progress?.(value); } const scale = Math.max(.75, Math.min(1.3, (Number(params.short) || 5) / 5)); return { id: `DEMO-RUN-${Date.now()}`, strategyId: strategy.id, status: 'completed', source: 'SYNTHETIC / DEMO', totalReturn: 276.43 * scale, maxDrawdown: -24.36, equity: [100, 112, 109, 127, 143, 151, 148, 181, 193, 221, 237, 276].map(value => value * scale), drawdown: [0, -1, -5, -2, -4, -9, -13, -6, -18, -10, -24.36, -8], trades: [{ date: '2025-02-14', side: '买入', price: '42.18', quantity: 100 }, { date: '2025-05-09', side: '卖出', price: '47.63', quantity: 100 }, { date: '2025-09-18', side: '买入', price: '51.20', quantity: 100 }] }; },
  async getDatasets() { await wait(); try { return JSON.parse(localStorage.getItem('qs.demo.datasets') || '[{"id":"DEMO-DS-01","name":"A股日线样例","version":"DEMO-2026.12.01","rows":12840,"quality":"演示通过","source":"SYNTHETIC / DEMO","updatedAt":"2026-12-21"},{"id":"DEMO-DS-02","name":"证券主数据样例","version":"DEMO-2026.12.02","rows":12,"quality":"演示通过","source":"SYNTHETIC / DEMO","updatedAt":"2026-12-21"}]') as DemoDataset[]; } catch { return []; } },
  async simulateImport(fileName, progress) { for (const value of [15, 36, 64, 88, 100]) { await new Promise(resolve => setTimeout(resolve, 100)); progress?.(value); } const current = await this.getDatasets(); const dataset = { id: `DEMO-IMPORT-${Date.now()}`, name: fileName || '演示导入数据.csv', version: `DEMO-${new Date().toISOString().slice(0, 10).replaceAll('-', '')}`, rows: 24, quality: '模拟检查通过', source: 'SYNTHETIC / DEMO', updatedAt: new Date().toISOString().slice(0, 10) }; localStorage.setItem('qs.demo.datasets', JSON.stringify([dataset, ...current])); return dataset; },
  async runValidation(scope, progress) { for (const value of [20, 45, 70, 100]) { await new Promise(resolve => setTimeout(resolve, 90)); progress?.(value); } return { id: `DEMO-QC-${Date.now()}`, scope, status: 'completed', passed: 3, failed: 1, source: 'SYNTHETIC / DEMO', checks: [{ name: '请求基本结构', result: '通过', detail: '演示契约样例满足字段定义' }, { name: '状态边界', result: '通过', detail: '演示状态枚举可解析' }, { name: '数据版本标识', result: '通过', detail: 'DEMO 版本引用已展示' }, { name: '真实 API 执行', result: '失败', detail: '未执行真实服务；该失败只用于演示失败详情' }] }; },
};

// Future API adapter seam: consumers depend on PrototypeAdapter, not fixtures.
export function createApiAdapter(_baseUrl: string): PrototypeAdapter {
  throw new Error('API adapter 尚未实现；原型默认使用明确标记的 DEMO Adapter。');
}
