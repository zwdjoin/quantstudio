import { useEffect, useState } from 'react';
import styles from './gallery.module.css';
import {
  Badge, Button, Checkbox, Dialog, Drawer, IconButton, NumberInput, Popover,
  RadioGroup, SearchInput, Select, Switch, Tabs, TabPanel, Tag, TextInput, Tooltip,
} from './primitives';

export function DesignSystemGallery() {
  const [theme, setTheme] = useState<'dark' | 'light'>('dark');
  const [search, setSearch] = useState('600000');
  const [quantity, setQuantity] = useState('100');
  const [market, setMarket] = useState('CN');
  const [checked, setChecked] = useState(true);
  const [radio, setRadio] = useState('daily');
  const [enabled, setEnabled] = useState(true);
  const [tab, setTab] = useState('overview');
  const [count, setCount] = useState(0);
  const [tags, setTags] = useState(['沪深300', '中证500']);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);

  return <main className={styles.page} data-testid="design-system-gallery">
    <header className={styles.header}>
      <div>
        <p className={styles.eyebrow}>QUANTSTUDIO · DESIGN SYSTEM</p>
        <h1>基础组件库</h1>
        <p>DS-02 · Primitive Components / 组件交互与状态验证</p>
      </div>
      <div className={styles.headerActions}>
        <Badge tone="success" dot>组件预览环境</Badge>
        <Button data-testid="toggle-theme" variant="secondary" size="sm" onClick={() => setTheme(value => value === 'dark' ? 'light' : 'dark')}>{theme === 'dark' ? '切换浅色主题' : '切换深色主题'}</Button>
      </div>
    </header>

    <section className={styles.section} aria-labelledby="buttons-title">
      <div className={styles.sectionHeading}><div><h2 id="buttons-title">按钮 Button</h2><p>统一动作层级、尺寸、图标、禁用和加载状态。</p></div><Badge>4 variants</Badge></div>
      <div className={styles.row}>
        <Button data-testid="button-primary" variant="primary" onClick={() => setCount(value => value + 1)}>运行回测</Button>
        <Button variant="secondary">次要操作</Button>
        <Button variant="ghost">轻量操作</Button>
        <Button variant="danger">删除策略</Button>
        <IconButton label="更多操作" icon="⋯" />
        <Button loading data-testid="button-loading">提交中</Button>
        <Button disabled data-testid="button-disabled">不可用</Button>
      </div>
      <div className={styles.row}>
        <Button size="sm">紧凑</Button><Button size="md">标准</Button><Button size="lg">宽松</Button>
        <span className={styles.helper} data-testid="button-count">已触发 {count} 次</span>
      </div>
    </section>

    <section className={styles.section} aria-labelledby="inputs-title">
      <div className={styles.sectionHeading}><div><h2 id="inputs-title">表单控件 Input / Select</h2><p>标签、辅助说明、错误状态、数字输入和可清空搜索。</p></div><Badge>Native controls</Badge></div>
      <div className={styles.formGrid}>
        <TextInput label="证券代码" placeholder="输入代码或名称" hint="支持代码、简称和拼音首字母" />
        <TextInput label="错误示例" value="600000" error="证券代码校验失败" readOnly />
        <NumberInput label="委托数量" value={quantity} onChange={event => setQuantity(event.currentTarget.value)} min={0} step={100} hint="单位：股" />
        <SearchInput label="快速搜索" value={search} onValueChange={setSearch} placeholder="搜索证券或策略" />
        <Select label="交易市场" value={market} onChange={event => setMarket(event.currentTarget.value)} options={[{ value: 'CN', label: '中国 A 股' }, { value: 'US', label: '美国市场' }, { value: 'HK', label: '香港市场' }]} />
        <Select label="错误选择器" value="" placeholder="请选择数据源" error="必须选择一个数据源" options={[{ value: 'local', label: '本地 TDX' }, { value: 'api', label: 'API' }]} />
      </div>
      <p className={styles.helper} data-testid="form-values">搜索：{search || '空'} · 数量：{quantity} · 市场：{market}</p>
    </section>

    <section className={styles.section} aria-labelledby="choices-title">
      <div className={styles.sectionHeading}><div><h2 id="choices-title">选择控件 Checkbox / Radio / Switch</h2><p>原生表单语义、键盘操作与显式受控状态。</p></div></div>
      <div className={styles.choiceGrid}>
        <Checkbox checked={checked} onChange={event => setChecked(event.currentTarget.checked)} label="启用复权" description="按所选基准日计算研究价格" />
        <Checkbox disabled label="权限不足时不可选" />
        <RadioGroup label="回测周期" name="period" direction="horizontal" value={radio} onValueChange={setRadio} options={[{ value: 'daily', label: '日线' }, { value: 'minute', label: '分钟' }, { value: 'tick', label: '逐笔', disabled: true }]} />
        <Switch checked={enabled} onCheckedChange={setEnabled} label="自动刷新" description="每 5 秒刷新一次运行状态" />
      </div>
      <p className={styles.helper} data-testid="choice-values">复权：{checked ? '开启' : '关闭'} · 周期：{radio} · 自动刷新：{enabled ? '开启' : '关闭'}</p>
    </section>

    <section className={styles.section} aria-labelledby="labels-title">
      <div className={styles.sectionHeading}><div><h2 id="labels-title">状态标签 Badge / Tag</h2><p>系统状态与市场涨跌语义独立，标签支持按需移除。</p></div></div>
      <div className={styles.row}>
        <Badge tone="neutral">未配置</Badge><Badge tone="info" dot>运行中</Badge><Badge tone="success" dot>已完成</Badge><Badge tone="warning">数据过期</Badge><Badge tone="danger">运行失败</Badge>
      </div>
      <div className={styles.row}>
        {tags.map(tag => <Tag key={tag} onRemove={() => setTags(items => items.filter(item => item !== tag))} removeLabel={`移除${tag}`}>{tag}</Tag>)}
        <span className={styles.helper} data-testid="tag-count">{tags.length} 个标签</span>
      </div>
    </section>

    <section className={styles.section} aria-labelledby="tabs-title">
      <div className={styles.sectionHeading}><div><h2 id="tabs-title">标签页 Tabs</h2><p>单选激活态、方向键切换、Home / End 快捷导航。</p></div></div>
      <Tabs id="component-tabs" ariaLabel="组件示例标签" value={tab} onValueChange={setTab} items={[{ value: 'overview', label: '概览' }, { value: 'indicators', label: '技术指标' }, { value: 'trades', label: '成交记录' }, { value: 'disabled', label: '暂不可用', disabled: true }]} />
      <TabPanel id="component-tabs-panel-0" labelledBy="component-tabs-tab-0" active={tab === "overview"} data-testid="tab-content">当前标签：{tab}</TabPanel>
      <TabPanel id="component-tabs-panel-1" labelledBy="component-tabs-tab-1" active={tab === "indicators"}>技术指标配置</TabPanel>
      <TabPanel id="component-tabs-panel-2" labelledBy="component-tabs-tab-2" active={tab === "trades"}>成交记录明细</TabPanel>
    </section>

    <section className={styles.section} aria-labelledby="floating-title">
      <div className={styles.sectionHeading}><div><h2 id="floating-title">浮层 Tooltip / Popover</h2><p>悬停与键盘焦点提示、点击展开及 Escape / 外部点击关闭。</p></div></div>
      <div className={styles.row}>
        <Tooltip content="该数据为合成验证样本，不代表真实行情。"><Button data-testid="tooltip-trigger" aria-describedby="existing-tooltip-description" variant="secondary">悬停查看提示</Button></Tooltip>
        <span id="existing-tooltip-description" className={styles.helper}>按钮的原有说明</span>
        <Popover label="快速筛选" trigger="快速筛选">
          <strong>筛选条件</strong>
          <Checkbox label="仅显示有效证券" defaultChecked />
          <Checkbox label="包含停牌证券" />
          <Button size="sm" variant="primary" fullWidth>应用筛选</Button>
        </Popover>
      </div>
    </section>

    <section className={styles.section} aria-labelledby="overlays-title">
      <div className={styles.sectionHeading}><div><h2 id="overlays-title">弹窗 Dialog / Drawer</h2><p>原生 dialog 焦点管理、Escape 关闭、遮罩和抽屉布局。</p></div></div>
      <div className={styles.row}>
        <Button data-testid="open-dialog" variant="primary" onClick={() => setDialogOpen(true)}>打开确认弹窗</Button>
        <Button data-testid="open-drawer" variant="secondary" onClick={() => setDrawerOpen(true)}>打开右侧抽屉</Button>
      </div>
      <Dialog open={dialogOpen} onOpenChange={setDialogOpen} title="确认操作" description="请确认是否运行当前策略。" footer={<><Button variant="ghost" onClick={() => setDialogOpen(false)}>取消</Button><Button variant="primary" onClick={() => setDialogOpen(false)}>确认运行</Button></>}>
        <p>策略：双均线趋势策略</p><p>数据范围：2024-01-01 至 2025-12-31</p>
      </Dialog>
      <Drawer open={drawerOpen} onOpenChange={setDrawerOpen} title="运行参数" description="抽屉用于补充上下文和次级配置。" side="right" footer={<Button variant="primary" onClick={() => setDrawerOpen(false)}>保存设置</Button>}>
        <TextInput label="初始资金" defaultValue="1000000" />
        <NumberInput label="手续费率" defaultValue="0.0003" step="0.0001" />
      </Drawer>
    </section>

    <footer className={styles.footer}>QuantStudio Design System · DS-02 · 仅用于组件与交互验收</footer>
  </main>;
}
