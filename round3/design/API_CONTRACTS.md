# API_CONTRACTS

状态：详细设计草案，未冻结，未取消任何原始需求。

草案/api/v1/instruments?as_of&cursor&limit；/bars?manifest&instrument_id&start&end；/fundamentals?as_of&manifest；POST /indicator-runs含formula_version和snapshot；GET /jobs/{id}；POST /jobs/{id}/cancel。返回schema_version/request_id，错误AUTH_REQUIRED/LICENSE_BLOCKED/INVALID_FORMULA/DATA_UNAVAILABLE。limit上限1000候选待压测。WS带epoch,sequence,event_time,snapshot_id；缺口重拉快照；显示批量合并不影响采集。Web与native认证分开评审，不能将现有native get_session复制到普通Web。
