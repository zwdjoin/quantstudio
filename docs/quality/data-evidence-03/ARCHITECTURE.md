# Data Evidence & Standardization 0.3

## 范围

本轮提供本地只读证据与研究能力。Raw、ExperimentalStore 和既有 Center 保持原有所有权。没有新增 Standard 写入路径、严格 PIT 开关、正式复权发布或交易接口。现有数据使用范围仍为 LOCAL_REAL_NON_PIT。

## 证据与信任

`evidence_registry` 使用现有 TrustPolicy 和 Ed25519 验证独立审核者签名。策略由操作者通过独立渠道预置，不能从证据包或 HTTP 请求提供公钥。签名覆盖用途、范围、时间、证据文件摘要及审核结论。证据文件保留本地，读取时重新计算摘要。签名只证明受信审核者作出该声明，无法自动判断合同真实性或签署人的法律权限。审核者应核对权利人、许可文本和数据范围。未签名、超范围、未来、过期、文件变更或冲突均不能产生允许结果。

证据记录区分 observed_at、recorded_at、effective_at。历史首次可用时间必须来自独立证据，不能使用导入时间代替。修改证据包时保留旧包及其签名作为本地审计历史。撤销或冲突声明阻止同一主题继续被视作 VERIFIED，需经独立审核后提供新的完整证据包。信任策略和审核密钥的保管由本地操作者负责，本模块不提供操作系统级隔离或可信时钟。

SourceRegistry 将来源声明摘要绑定到 SOURCE 证据。License 判断绑定 provider、dataset、version、license_id、地区、用途和期限。用途缺省 UNKNOWN，明确禁止和到期返回 DENIED。授权报告的本地使用目标为 personal_local 和 persistence，其他用途独立判断。公开可访问性和文件所有权不能授予任何用途。

## 格式与字段

`tdx_spec` 按显式 format_id 和 version 选择布局，检查重叠、越界、截断、日期、顺序、重复、OHLC 和活动数值，保留原始值与末字段。候选格式仅复述现有候选布局，不能作为官方规格。字段字典保留未知单位、精度、调整状态及来源。解析结果为诊断数据，不修改现有 synthetic-m11 契约和 Raw 文件。

## 日历

复用 CalendarRegistry、TradingCalendarDay 和现有质量检查。支持市场独立状态、半日、临时休市、周末及 UNKNOWN。每个版本要求连续日历覆盖，缺失范围保持 UNKNOWN。历史版本比较保留状态及会话变化。研究目录中的日历需绑定 CALENDAR 签名和内容摘要。覆盖报告只报告市场开市候选缺失，不推断停牌或证券一定成交。没有经验证的上市日期时保持 UNKNOWN。SSE、SZSE、BSE、HKEX 可以分别登记，未提供证据的市场不会生成推算日历。

## 公司行为与复权研究

复用 CorporateAction 和其历史修订选择，扩展配股价格及组合条款。分别保留公告、登记、除权、支付和生效日期。事件与来源版本绑定签名证据。研究因子要求完整事件集合证明、前收盘价版本和历史可用时间证明。缺少证据、同日冲突、未知事件或非正因子时拒绝计算。计算方法为 theoretical-ex-price-v1，采用 Decimal，计算理论除权价与前收盘价的比值。组合事件按每旧股现金、送转比例和配股认购金额计算。基准日决定价格链归一化方向，RAW 返回单位因子。成交量调整保持未知，不能从价格因子推断股本变化。研究报告包含事件及价格版本，可单独保存为新的私有文件。跨源比较要求方法、模式及基准日一致。

## 独立准入

LEVEL 0 至 6 分别表示原始完整性、格式、语义、日历、公司行为、授权和 PIT。各维度独立核验，不能用总分覆盖 UNKNOWN。核验结论须绑定当前 manifest 摘要及对应检查项，授权单独依据许可用途判断。即使所有维度通过，0.3 的 Standard、Strict PIT 和正式复权发布仍为关闭状态。现有发布门禁未改变。

## 本地使用

现有实验服务可附加 `--evidence-bundle`、`--evidence-trust-policy`、`--evidence-root` 三个本地路径参数。前两者为当前用户所有且权限不宽于 0600 的 JSON 文件。证据根仅用于读取本地文档。没有配置时工作台显示 UNKNOWN。服务仍需原有实验数据根和会话认证。

策略 JSON 包含 registry_id、licensee 和 principals。每个 principal 包含 role、public_key（32 字节十六进制）和 scopes（provider、dataset 二元组列表）。证据包包含 envelopes、sources 和可选 research_records。每个 envelope 包含 statement 和 signature，签名消息由 evidence_message 生成。statement 的必需字段见 EvidenceRegistry._check。必须由独立审核者签名，不能由服务自动签发。

sources 中每项包含 scope 和 declaration。scope 为 provider、dataset、version。declaration 的字段见 SourceRegistry.REQUIRED，SOURCE 证据的 details.source_sha256 必须匹配声明摘要。LICENSE 证据以 license_id 为 subject，details 包含 holder、licensee、territories、allowed_uses、prohibited_uses、valid_from、valid_until。有效期使用带时区时间，结束时间为开区间。许可文件本身由签名记录的 evidence_reference 和 content_sha256 绑定。

research_records 每项包含 scope、kind、subject、payload。对应证据的 details.payload_sha256 绑定 payload。CALENDAR 使用现有日历配置结构。ACTION 使用 action、source_version、evidence_subject 和可选组合条款。事件证据还需绑定 Terms.fingerprint。PIT 类型可登记研究运行输入，字段为 factor_run，包含 run_id、instrument、term_hashes、previous_closes、basis_date、as_of、mode。研究运行不授予严格 PIT 权限。

离线报告命令使用独立的新文件，已有文件不会覆盖。

```sh
python scripts/evidence_standardization.py --store "$EXPERIMENTAL_ROOT" \
  --version "$VERSION" --bundle "$BUNDLE" --trust-policy "$POLICY" \
  --evidence-root "$EVIDENCE_ROOT" --output "$NEW_PRIVATE_REPORT"
```

输出必须位于仓库外的私有目录，权限为 0600。任何真实数据、合同、摘要清单及详细报告均不得提交或上传。

单文件候选一致性检查可在明确授权的本地样本上执行

```sh
python scripts/validate_tdx_spec.py --sample "$LOCAL_SAMPLE" --output "$NEW_PRIVATE_REPORT"
```

该检查不证明二进制规范或字段单位，输出沿用私有报告限制。已有真实文件和私有报告均不进入仓库。
