# 正式工程结构
apps/web：React/TS共享UI入口与锁文件；apps/desktop：Tauri2空壳/独立target（构建时设置.m1/target）；backend/src/pfrt：正式基础服务、schema与平台边界；backend/tests：正式单元及ASGI集成；packages/contracts：由Schema生成的跨端契约；research_sdk：只读边界预留；fixtures：合成数据政策；docs/{requirements,architecture,quality,management}：治理入口；scripts：统一检查、依赖锁与评审包工具。
根目录保留交付文档入口，避免移动历史库；docs相应目录索引指向根文档并记录原因。历史PoC目录和既有需求原地只读保留。研发环境/target在.m1忽略目录，证据在docs/quality/m10-runs唯一run_id目录；前端node_modules仅本地复用，不入Git。Tauri图标和依赖锁是沿用技术资产，未迁入任何历史业务源码。
