import type { ColumnDef } from '@tanstack/react-table';
import { DataTable, FinancialValue } from '../data-display';

export interface FactorRow {
  id: string;
  factor: string;
  value: number | null;
  unit?: string;
  valueDecimals?: number;
  weight?: number | null;
  weightDecimals?: number;
  weightUnit?: string;
  description?: string;
}

const columns: ColumnDef<FactorRow, unknown>[] = [
  { accessorKey: 'factor', header: '因子' },
  {
    accessorKey: 'value',
    header: '因子值',
    cell: info => {
      const row = info.row.original;
      return <FinancialValue value={row.value} unit={row.unit} decimals={row.valueDecimals} />;
    },
  },
  {
    accessorKey: 'weight',
    header: '权重',
    cell: info => {
      const row = info.row.original;
      return <FinancialValue value={row.weight} unit={row.weightUnit} decimals={row.weightDecimals} />;
    },
  },
  { accessorKey: 'description', header: '说明', enableSorting: false },
];

export interface FactorTableProps {
  rows: FactorRow[];
  caption?: string;
  emptyTitle?: string;
  emptyDescription?: string;
  className?: string;
}

export function FactorTable({
  rows,
  caption = '因子研究结果',
  emptyTitle = '暂无因子结果',
  emptyDescription = '运行因子计算后，结果将显示在这里。',
  className,
}: FactorTableProps) {
  return (
    <DataTable
      data={rows}
      columns={columns}
      ariaLabel={caption}
      caption={caption}
      getRowId={row => row.id}
      emptyTitle={emptyTitle}
      emptyDescription={emptyDescription}
      className={className}
    />
  );
}
