"use client";

import { FileSpreadsheet, UploadCloud, X } from "lucide-react";
import * as React from "react";

import { Button } from "@/components/ui/button";
import { cn, formatBytes } from "@/lib/utils";

interface UploadDropzoneProps {
  file: File | null;
  onFileSelected: (file: File | null) => void;
  disabled?: boolean;
}

function isCsvFile(file: File): boolean {
  return (
    file.name.toLowerCase().endsWith(".csv") ||
    file.type === "text/csv" ||
    file.type === "text/plain"
  );
}

/** Drag-and-drop / browse picker for a single CSV file. Honest about format support. */
export function UploadDropzone({ file, onFileSelected, disabled }: UploadDropzoneProps) {
  const inputRef = React.useRef<HTMLInputElement>(null);
  const [dragActive, setDragActive] = React.useState(false);
  const [typeError, setTypeError] = React.useState<string | null>(null);

  const acceptFile = React.useCallback(
    (candidate: File | null) => {
      setTypeError(null);
      if (!candidate) {
        onFileSelected(null);
        return;
      }
      if (!isCsvFile(candidate)) {
        setTypeError(
          `"${candidate.name}" is not a CSV file. DataWorkbench currently supports CSV uploads only.`,
        );
        onFileSelected(null);
        return;
      }
      onFileSelected(candidate);
    },
    [onFileSelected],
  );

  return (
    <div>
      <div
        role="button"
        tabIndex={disabled ? -1 : 0}
        aria-label="Drag & drop your CSV here, or browse files"
        aria-disabled={disabled || undefined}
        onClick={() => !disabled && inputRef.current?.click()}
        onKeyDown={(event) => {
          if (!disabled && (event.key === "Enter" || event.key === " ")) {
            event.preventDefault();
            inputRef.current?.click();
          }
        }}
        onDragOver={(event) => {
          event.preventDefault();
          if (!disabled) setDragActive(true);
        }}
        onDragLeave={() => setDragActive(false)}
        onDrop={(event) => {
          event.preventDefault();
          setDragActive(false);
          if (disabled) return;
          acceptFile(event.dataTransfer.files?.[0] ?? null);
        }}
        className={cn(
          "flex flex-col items-center justify-center rounded-lg border border-dashed px-6 py-12 text-center transition-colors",
          dragActive
            ? "border-primary bg-accent-soft"
            : "border-border bg-surface hover:border-primary/60 hover:bg-muted/40",
          disabled ? "cursor-not-allowed opacity-60" : "cursor-pointer",
        )}
      >
        <span className="flex size-11 items-center justify-center rounded-md bg-accent-soft">
          <UploadCloud className="size-5 text-primary" aria-hidden />
        </span>
        <p className="mt-4 text-sm font-medium text-foreground">
          Drag &amp; drop your CSV here, or{" "}
          <span className="text-primary underline underline-offset-2">browse files</span>
        </p>
        <p className="mt-1 text-xs text-muted-foreground">
          CSV files only · maximum 50 MiB · your original file is stored unchanged
        </p>
        <input
          ref={inputRef}
          type="file"
          accept=".csv,text/csv"
          className="sr-only"
          disabled={disabled}
          onChange={(event) => {
            acceptFile(event.target.files?.[0] ?? null);
            event.target.value = "";
          }}
        />
      </div>

      {typeError ? (
        <p role="alert" className="mt-3 text-sm text-error">
          {typeError}
        </p>
      ) : null}

      {file ? (
        <div className="mt-3 flex items-center gap-3 rounded-md border border-border bg-surface px-3.5 py-2.5">
          <FileSpreadsheet className="size-4 shrink-0 text-primary" aria-hidden />
          <span className="min-w-0 flex-1">
            <span className="block truncate text-sm font-medium text-foreground">{file.name}</span>
            <span className="block font-mono text-xs text-muted-foreground">
              {formatBytes(file.size)}
            </span>
          </span>
          <Button
            type="button"
            variant="ghost"
            size="icon"
            disabled={disabled}
            onClick={(event) => {
              event.stopPropagation();
              acceptFile(null);
            }}
            aria-label={`Remove ${file.name}`}
          >
            <X />
          </Button>
        </div>
      ) : null}
    </div>
  );
}
