# 基础工作空间模型
Workspace Schema记录instrument_id、start/end、显式带时区as_of、raw/adjusted、anchor、theme、fields及groups。由正式Pydantic验证，查询日期范围须有效；原始数据版本在服务启动时锁定并显示，不因恢复工作空间自动切换版本。字段在8个可展示字段白名单中选择，至少1个，不允许重复；主题dark/light。

工作空间和自选共享事务提交及revision；每次连接读取当前配置，首次连接才恢复，断线重连不覆盖尚未保存的界面修改。无财务行情复制进个人配置。后台连接与数据查询错误分开处理，选择切换有取消与generation保护。此轮为单窗口基础布局，不含多标签/分屏布局编辑器。
