# 自选模型
存放在独立preferences.sqlite的事务表preferences；不混入不可变金融快照或数据中心备份。id=1、revision整数、body JSON。groups是组名到有序instrument_id数组的映射；上限20组、每组1000项，组内禁止重复、未知标的拒绝；组名1–40字符。

支持新建/删除组（保留至少一组）、添加/移除标的、上下移动、按组展示。显式保存工作空间时一并提交；未保存修改只存在内存。保存采用BEGIN IMMEDIATE和expected_revision比较并交换；冲突409由用户处理，绝不静默覆盖。代码或名称改动不改变统一ID。当前单本机用户配置，不声称多用户权限隔离。
