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
