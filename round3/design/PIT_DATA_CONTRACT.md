# PIT_DATA_CONTRACT

状态：详细设计草案，未冻结，未取消任何原始需求。

datasets提供只读snapshot(manifest_id,as_of,source_policy_version)。available_at为最早可用证据时点，UTC ISO8601规范化；无证据拒绝历史可见性承诺。对每个业务主键选择不晚于as_of的最新可用修订，冲突同时间版本需规则裁决。当前pit函数仅单业务键合成夹具且要求规范化同格式时间；不是生产查询。实验固化历史标的池/日历/因子与规则版本。
