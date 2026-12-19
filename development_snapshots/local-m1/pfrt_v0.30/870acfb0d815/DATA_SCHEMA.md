# 正式输入与查询Schema
Center输入严格包含calendar/instruments/source/license/facts/actions/master/issuers/sessions/market_bar/factors，字段详见DATA_DICTIONARY及center_model.py白名单。真实来源未授权时拒绝；当前只接受明确synthetic-m11/project-test-only。未知字段或键/修订重复、不同来源和无效标的拒绝。
统一Python接口：Center.publish_request(payload, request_id)→不可变version；Center.master(version)→Master（历史代码解析/状态/日历）；Center.fetch(Query)→标准化行；Center.adjusted_bars(Query,anchor_date)→仅研究调整视图；Center.append(version,kind,new_revisions,request_id)→新版本；request_status/recover/reference/backup/restore_missing。
Query为正式Pydantic模型，version为32位内部版本ID，dataset为固定枚举，as_of为必填带时区时点，instrument过滤<=1000、limit<=1,000,000；start/end为当地日期/会计期标签且必须有序。多标的/日期过滤和limit在DuckDB绑定参数查询，超限显式拒绝。接口不开放外部网络，无未验证业务认证绕过；既有健康API不新增金融路由。
Schema-v1 Store仅为历史专项兼容格式，新增统一查询只接受schema 2；不原地改写v1或旧研究资产。schema 2内部请求元数据带request_id/input_hash/质量状态，读取只用SQLite已提交manifest，不扫描任意Parquet。
