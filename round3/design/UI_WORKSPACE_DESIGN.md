# UI_WORKSPACE_DESIGN

状态：详细设计草案，未冻结，未取消任何原始需求。

React/TS共享UI，Lightweight Charts 5候选蜡烛/十字光标/缩放及MA20叠加；TanStack Table 8排序筛选，Virtual 3行虚拟化，横向滚动31字段。workspace v0草案tab/split存localStorage，无敏感数据；后续version/schema校验和损坏恢复。每秒更新1000/10000行，合成字段明确标签。后台采集独立于UI；隐藏可降绘制不降采集，本批UI没有后台采集实现。原生WebView、键盘、跨窗口、内存/CPU、P95完整交互仍需实测。
