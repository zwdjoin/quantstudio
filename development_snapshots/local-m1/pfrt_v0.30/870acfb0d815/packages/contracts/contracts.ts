// Generated from Pydantic schema; numeric/string constraints enforced at backend.
export interface Health {
  schema_version?: 1;
  status?: "foundation_only";
  trading_enabled?: false;
  scripts_enabled?: false;
}
export interface JobRequest {
  kind: "indicator_snapshot";
  snapshot_id: string;
  rows: number;
}
export interface Error {
  code: "NOT_ENABLED" | "REQUEST_TOO_LARGE" | "ORIGIN_DENIED";
  schema_version?: 1;
}
export interface Query {
  version: string;
  dataset: "facts" | "actions" | "market_bar" | "factors";
  as_of: string;
  instruments?: (string)[];
  start?: string | null;
  end?: string | null;
  limit?: number;
}
