# 实际环境报告

{
  "platform": "macOS-26.6.2-arm64-arm-64bit",
  "machine": "arm64",
  "python": "3.9.6 (default, May 22 2026, 11:13:45) \n[Clang 21.0.0 (clang-2100.1.1.101)]",
  "sqlite": "3.51.0",
  "packages": {
    "duckdb": "1.4.2",
    "numpy": "2.0.2",
    "psutil": "7.1.3"
  },
  "memory_method": "5ms sampling of runner + child RSS; may miss short peaks; includes retained memory; not per-test allocation",
  "hardware": "Apple M5,10 cores,16 GB,Mac17,3; system_profiler observation; identifiers omitted"
}

Node v26.4.0；npm 11.17.0；Vite 7.3.8；React 19.2.0；TypeScript 5.9.3；Playwright-core 1.56.1。macOS 26.6.2 build25G83，MacBook Air M5，10核（4性能/6能效），16GB统一内存。Chrome版本见FRONTEND_RESULTS用户代理。已安装CommandLineTools，Rust/Cargo不在PATH；PyArrow未安装。本次Parquet完全通过DuckDB执行。系统硬件标识不入报告。

网络依赖通过获准访问下载到poc隔离目录；未全局安装或修改系统服务。普通受限执行无法绑定loopback/枚举进程/应用嵌套sandbox，真实测试获准限制外运行。依赖固定见requirements和package-lock。
