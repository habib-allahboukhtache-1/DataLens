/** Types mirroring the backend Pydantic schemas (see backend/app/schemas). */

export interface Health {
  status: string;
  version: string;
  timestamp: string;
}

export interface ColumnInfo {
  name: string;
  dtype: string;
}

export interface DatasetListItem {
  id: string;
  original_filename: string;
  file_size_bytes: number;
  row_count: number;
  column_count: number;
  created_at: string | null;
}

export interface DatasetDetail extends DatasetListItem {
  columns: ColumnInfo[];
}

export interface DatasetPreview {
  dataset_id: string;
  columns: ColumnInfo[];
  rows: Record<string, unknown>[];
  total_rows: number;
  offset: number;
  limit: number;
}
