/**
 * Pure helpers for the Cleaning Studio UI: editable operation defaults,
 * payload sanitisation, lightweight schema projection and human-readable
 * operation descriptions. No React, no fetching.
 */

import type {
  CleaningOperation,
  ColumnSnapshot,
  OperationSpec,
} from "@/lib/api/cleaning";

export interface EditableOperation {
  id: string;
  type: string;
  columns: string[];
  config: Record<string, unknown>;
}

export type SpecMap = Record<string, OperationSpec>;

export function toSpecMap(specs: OperationSpec[]): SpecMap {
  const map: SpecMap = {};
  for (const spec of specs) map[spec.type] = spec;
  return map;
}

/** Build the initial editable operation for an operation type. */
export function createEditableOperation(
  id: string,
  spec: OperationSpec,
  projectedColumns: ColumnSnapshot[],
): EditableOperation {
  const config: Record<string, unknown> = {};
  for (const field of spec.fields) {
    if (field.kind === "select") {
      config[field.name] =
        typeof field.default === "string"
          ? field.default
          : (field.options[0]?.value ?? "");
    } else if (field.kind === "text") {
      config[field.name] = typeof field.default === "string" ? field.default : "";
    } else {
      config[field.name] = "";
    }
  }
  if (spec.type === "reorder_columns") {
    config.order = projectedColumns.map((column) => column.name);
  }
  return { id, type: spec.type, columns: [], config };
}

function numberValue(raw: unknown): unknown {
  if (typeof raw === "number") return raw;
  const text = String(raw ?? "").trim();
  if (text === "") return undefined;
  const parsed = Number(text);
  // Non-finite numbers cannot cross JSON; keep raw text so the backend can
  // report a precise validation error instead of receiving null.
  return Number.isFinite(parsed) ? parsed : text;
}

/**
 * Convert editable state into the request payload: blank optional number
 * inputs are omitted, numeric fields are sent as numbers, and the constant
 * value is only sent for fill_missing when the constant strategy is active.
 */
export function buildOperationPayload(
  operations: EditableOperation[],
  specMap: SpecMap,
): CleaningOperation[] {
  return operations.map((op) => {
    const spec = specMap[op.type];
    const config: Record<string, unknown> = {};
    if (!spec) {
      Object.assign(config, op.config);
    } else {
      for (const field of spec.fields) {
        if (
          op.type === "fill_missing" &&
          field.name === "value" &&
          op.config.strategy !== "constant"
        ) {
          continue;
        }
        const raw = op.config[field.name];
        if (raw === undefined || raw === null) continue;
        if (field.kind === "number") {
          const value = numberValue(raw);
          if (value === undefined) continue;
          config[field.name] = value;
        } else if (field.kind === "select") {
          config[field.name] = String(raw);
        } else {
          config[field.name] = typeof raw === "string" ? raw : String(raw);
        }
      }
    }
    if (op.type === "reorder_columns") {
      const order = Array.isArray(op.config.order)
        ? op.config.order.filter((item): item is string => typeof item === "string")
        : [];
      config.order = order;
    }
    return {
      id: op.id,
      type: op.type,
      columns: [...op.columns],
      config,
    };
  });
}

const TARGET_DTYPE: Record<string, string> = {
  string: "String",
  integer: "Int64",
  float: "Float64",
  boolean: "Boolean",
  date: "Date",
  datetime: "Datetime(time_unit='us', time_zone=None)",
};

const INT_DTYPES = new Set([
  "Int8",
  "Int16",
  "Int32",
  "Int64",
  "UInt8",
  "UInt16",
  "UInt32",
  "UInt64",
]);

function isIntegral(raw: unknown): boolean {
  if (raw === "" || raw === undefined || raw === null) return true;
  const parsed = Number(raw);
  return Number.isFinite(parsed) && Number.isInteger(parsed);
}

/**
 * Approximate schema after applying the first `stopIndex` operations.
 * Used only as a fallback before the backend validation response arrives;
 * once fresh, server-provided `columns_before` snapshots are exact and
 * authoritative (including data-dependent column drops and dtype promotions).
 */
export function projectSchema(
  source: ColumnSnapshot[],
  operations: EditableOperation[],
  stopIndex: number,
): ColumnSnapshot[] {
  let columns = source.map((column) => ({ ...column }));
  for (let index = 0; index < stopIndex && index < operations.length; index++) {
    const op = operations[index];
    if (op.type === "rename_column") {
      const old = op.columns[0];
      const next = op.config.new_name;
      if (
        typeof old === "string" &&
        typeof next === "string" &&
        next.trim() !== "" &&
        columns.some((column) => column.name === old) &&
        !columns.some((column) => column.name === next && column.name !== old)
      ) {
        columns = columns.map((column) =>
          column.name === old ? { name: next, dtype: column.dtype } : column,
        );
      }
    } else if (op.type === "drop_columns") {
      const drop = new Set(op.columns);
      columns = columns.filter((column) => !drop.has(column.name));
    } else if (op.type === "reorder_columns") {
      const order = Array.isArray(op.config.order)
        ? op.config.order.filter((item): item is string => typeof item === "string")
        : [];
      const byName = new Map(columns.map((column) => [column.name, column]));
      const ordered: ColumnSnapshot[] = [];
      for (const name of order) {
        const column = byName.get(name);
        if (column && !ordered.includes(column)) ordered.push(column);
      }
      for (const column of columns) {
        if (!ordered.includes(column)) ordered.push(column);
      }
      columns = ordered;
    } else if (op.type === "convert_type") {
      const target = String(op.config.target ?? "");
      const dtype = TARGET_DTYPE[target];
      if (dtype) {
        const targets = new Set(op.columns);
        columns = columns.map((column) =>
          targets.has(column.name) ? { name: column.name, dtype } : column,
        );
      }
    } else if (op.type === "fill_missing") {
      const strategy = String(op.config.strategy ?? "");
      const targets = new Set(op.columns);
      columns = columns.map((column) => {
        if (!targets.has(column.name) || !INT_DTYPES.has(column.dtype)) return column;
        const promotes =
          strategy === "mean" ||
          strategy === "median" ||
          (strategy === "constant" && !isIntegral(op.config.value));
        return promotes ? { name: column.name, dtype: "Float64" } : column;
      });
    } else if (op.type === "clip") {
      const targets = new Set(op.columns);
      const promotes = !isIntegral(op.config.min) || !isIntegral(op.config.max);
      columns = columns.map((column) =>
        targets.has(column.name) && INT_DTYPES.has(column.dtype) && promotes
          ? { name: column.name, dtype: "Float64" }
          : column,
      );
    }
  }
  return columns;
}

function formatConfigValue(value: unknown): string {
  if (value === null || value === undefined) return "—";
  if (typeof value === "string") return value === "" ? '""' : value;
  if (typeof value === "number" || typeof value === "boolean") return String(value);
  if (Array.isArray(value)) return value.map((item) => String(item)).join(", ");
  return String(value);
}

/** Short human-readable configuration summary used in dialogs and history. */
export function describeOperationConfig(op: CleaningOperation, spec?: OperationSpec): string {
  const parts: string[] = [];
  if (spec) {
    for (const field of spec.fields) {
      if (op.type === "fill_missing" && field.name === "value" && op.config.strategy !== "constant") {
        continue;
      }
      const value = op.config[field.name];
      if (value === undefined) continue;
      if (field.kind === "select") {
        const option = field.options.find((candidate) => candidate.value === String(value));
        parts.push(option?.label ?? String(value));
      } else if (field.name === "replacement" && value === "") {
        parts.push("remove match");
      } else if (value === "" && field.kind === "number") {
        continue;
      } else {
        parts.push(`${field.label}: ${formatConfigValue(value)}`);
      }
    }
  }
  if (op.columns.length > 0) {
    parts.unshift(`columns: ${op.columns.join(", ")}`);
  }
  if (op.type === "reorder_columns" && Array.isArray(op.config.order)) {
    parts.push(`order: ${(op.config.order as string[]).join(" → ")}`);
  }
  return parts.join(" · ");
}

export function operationStatusRank(status: string): number {
  if (status === "valid") return 2;
  if (status === "invalid") return 1;
  return 0;
}
