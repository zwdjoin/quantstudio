import React from 'react';
import type { SecurityMasterRecord } from '../services/securityMaster';
import { DataStatus } from './DataStatus';

export function ApiSecurityDetailView({ security, version, asOf, receivedAt }: { security: SecurityMasterRecord; version: string; asOf: string; receivedAt: string }) {
  return <section className="api-security-detail" aria-label="API 证券主数据详情">
    <header><div><h2>{security.code}　{security.name}</h2><small>证券主数据 · API · 数据集为合成验证样本</small></div><strong>{security.status}</strong></header>
    <dl><dt>证券标识</dt><dd>{security.instrumentId}</dd><dt>发行人标识</dt><dd>{security.issuerId}</dd><dt>交易所</dt><dd>{security.exchange}</dd><dt>市场 / 资产类型</dt><dd>{security.market} / {security.assetType}</dd><dt>主数据时点</dt><dd>{asOf}</dd><dt>数据版本</dt><dd>{version}</dd><dt>上市日期</dt><dd>{security.listedOn}</dd><dt>退市日期</dt><dd>{security.delistedOn || '未记录'}</dd><dt>时区</dt><dd>{security.timezone}</dd></dl>
    <section className="api-aliases"><h3>代码与名称历史</h3><div className="api-alias-head"><span>代码</span><span>名称</span><span>有效起始</span><span>有效截止</span></div>{security.aliases.map((alias, index) => <div className="api-alias-row" key={`${alias.code}-${alias.valid_from}-${index}`}><span>{alias.code}</span><span>{alias.name}</span><span>{alias.valid_from}</span><span>{alias.valid_to || '至今'}</span></div>)}</section>
    <DataStatus state="available" title="API 主数据已返回" description={`本次响应接收时间：${receivedAt}。后端当前仅允许合成验证数据集；这不是生产证券主数据。数据集更新时间未由 /master 提供。`} source="PFRT /api/v1/master · synthetic-m11" version={version} quality="VALIDATED_SYNTHETIC · project-test-only" />
    <DataStatus state="unavailable" title="行情与图表尚未接入 API" description="为避免将 DEMO 行情混入 API 证券上下文，此页只显示后端返回的主数据。" source="PFRT /api/v1/master" version={version} quality="API 版本元数据待接入" />
  </section>;
}
