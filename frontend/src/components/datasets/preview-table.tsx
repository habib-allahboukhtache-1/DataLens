import { Badge } from "@/components/ui/badge";
import type { ColumnInfo } from "@/lib/api/types";
import { cn, formatCellValue, isNumericValue } from "@/lib/utils";

interface PreviewTableProps {
  columns: ColumnInfo[];
  rows: Record<string, unknown>[];
}

/**
 * Presentational preview table. Data fetching/pagination live outside this
 * component; it only renders the page of rows it is given.
 */
export function PreviewTable({ columns, rows }: PreviewTableProps) {
  return (
    <div className="overflow-x-auto rounded-lg border border-border bg-surface shadow-card">
      <table className="w-full min-w-max border-collapse text-left text-sm">
        <thead>
          <tr className="border-b border-border bg-muted/70">
            <th
              scope="col"
              className="px-3 py-2.5 text-right font-mono text-[11px] font-medium uppercase tracking-wide text-muted-foreground"
            >
              #
            </th>
            {columns.map((column) => (
              <th key={column.name} scope="col" className="px-3 py-2.5">
                <span className="flex items-center gap-2">
                  <span className="font-medium text-foreground">{column.name}</span>
                  <Badge variant="secondary" className="font-mono font-normal">
                    {column.dtype}
                  </Badge>
                </span>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, rowIndex) => (
            <tr
              key={rowIndex}
              className="border-b border-border/70 last:border-0 hover:bg-muted/50"
            >
              <td className="px-3 py-2 text-right font-mono text-xs text-muted-foreground">
                {rowIndex + 1}
              </td>
              {columns.map((column) => {
                const value = row[column.name];
                return (
                  <td
                    key={column.name}
                    className={cn(
                      "max-w-[320px] truncate px-3 py-2",
                      isNumericValue(value) ? "text-right font-mono" : "text-foreground",
                      value === null || value === undefined ? "text-muted-foreground" : undefined,
                    )}
                    title={formatCellValue(value)}
                  >
                    {formatCellValue(value)}
                  </td>
                );
              })}
            </tr>
          ))}
          {rows.length === 0 ? (
            <tr>
              <td
                colSpan={columns.length + 1}
                className="px-3 py-10 text-center text-sm text-muted-foreground"
              >
                No rows on this page.
              </td>
            </tr>
          ) : null}
        </tbody>
      </table>
    </div>
  );
}
