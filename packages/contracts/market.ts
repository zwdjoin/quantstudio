// Generated from formal Pydantic models. Backend enforces numeric/string bounds.
export interface Bars {
  instrument_id: string;
  start: string;
  end: string;
  as_of: string;
  price_view?: string;
  anchor?: string;
  version?: string;
}
export interface BarsResponse {
  version: string;
  source: string;
  quality: string;
  synthetic: true;
  as_of: string;
  price_view: "raw" | "adjusted";
  rows: (Record<string, unknown>)[];
  returned_count: number;
  completeness: "COMPLETE";
}
export interface BootstrapResponse {
  version: string;
  source: string;
  quality: string;
  synthetic: true;
  calendar: (string)[];
  instruments: (DirectoryItem)[];
  preferences: PreferenceResponse;
  history_rows: number;
  completeness: "COMPLETE";
}
export interface CalendarResponse {
  version: string;
  sessions: Record<string, ((string)[])[]>;
  previous: string | null;
  next: string | null;
}
export interface DirectoryItem {
  instrument_id: string;
  issuer_id: string;
  code: string;
  name: string;
  exchange: string;
  history_available: boolean;
  history_count: number;
  close: string | null;
  volume: string | null;
  turnover: string | null;
  trade_date: string | null;
  status: string;
}
export interface Login {
  enrollment_code: string;
}
export interface MarketQuery {
  version: string;
  dataset: "facts" | "actions" | "market_bar" | "factors";
  as_of: string;
  instruments?: (string)[];
  start?: string | null;
  end?: string | null;
  limit?: number;
}
export interface BacktestDefinition {
  version: string;
  instrument_id: string;
  start: string;
  end: string;
  as_of: string;
  formula: string;
  initial_cash: string;
  quantity: number;
  commission_per_fill: string;
}
export interface BacktestFill {
  side: "BUY" | "SELL";
  signal_date: string;
  signal_available_at: string;
  fill_date: string;
  bar_available_at: string;
  price: string;
  quantity: number;
  commission: string;
  cash_after: string;
  position_after: number;
}
export interface BacktestResult {
  version: string;
  as_of: string;
  instrument_id: string;
  formula: string;
  formula_engine: string;
  price_view: "raw";
  initial_cash: string;
  quantity: number;
  commission_per_fill: string;
  cash: string;
  position: number;
  equity: string | null;
  fills: BacktestFill[];
  orders: (BacktestFill | Record<string, unknown>)[];
  equity_curve: Record<string, unknown>[];
  status: "COMPLETED" | "COMPLETED_WITH_UNKNOWN_MARKS";
  model: string;
  limitations: string[];
  source: string;
  license: string;
  quality_status: string;
  synthetic: true;
  coverage: "VERSIONED_SYNTHETIC_DATASET_ONLY";
}
export interface BacktestRun {
  id: string;
  name: string;
  definition: BacktestDefinition;
  result: BacktestResult;
  status: string;
  started_at: string;
  completed_at: string;
  replay_of: string | null;
}
export interface MasterResponse {
  version: string;
  rows: (Record<string, unknown>)[];
  offset: number;
  limit: number;
  total_count: number;
  returned_count: number;
  has_more: boolean;
  completeness: "COMPLETE" | "PARTIAL";
}
export interface PreferenceResponse {
  revision: number;
  workspace: Workspace | null;
}
export interface QueryResponse {
  version: string;
  rows: (Record<string, unknown>)[];
  returned_count: number;
  completeness: "COMPLETE";
}
export interface Save {
  expected_revision: number;
  workspace: Workspace;
}
export interface Workspace {
  instrument_id: string;
  start: string;
  end: string;
  as_of: string;
  price_view?: string;
  anchor?: string;
  theme?: string;
  fields?: (string)[];
  groups?: Record<string, (string)[]>;
}
