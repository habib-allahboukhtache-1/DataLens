"use client";

import { CheckCircle2, Loader2, Upload } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import * as React from "react";

import { UploadDropzone } from "@/components/datasets/upload-dropzone";
import { PageHeader } from "@/components/layout/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ApiError } from "@/lib/api/client";
import { useUploadDataset } from "@/lib/hooks/use-datasets";

const MAX_BYTES = 50 * 1024 * 1024;

export default function UploadDatasetPage() {
  const router = useRouter();
  const [file, setFile] = React.useState<File | null>(null);
  const [progress, setProgress] = React.useState<number | null>(null);
  const upload = useUploadDataset();

  const uploading = upload.isPending;
  const oversized = file !== null && file.size > MAX_BYTES;
  const canSubmit = file !== null && !oversized && !uploading;

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!canSubmit || !file) return;
    setProgress(0);
    try {
      const dataset = await upload.mutateAsync({
        file,
        onProgress: setProgress,
      });
      router.push(`/datasets/${dataset.id}`);
    } catch {
      // Error is rendered below from upload.error.
    } finally {
      setProgress(null);
    }
  };

  const errorMessage =
    upload.error instanceof ApiError
      ? upload.error.message
      : upload.error instanceof Error
        ? upload.error.message
        : null;

  const succeeded = upload.isSuccess;

  return (
    <>
      <PageHeader
        title="Upload dataset"
        description="Add a CSV file to the workspace. It is validated, stored unchanged under a generated identifier, and registered with its schema and row count."
      />

      <Card className="max-w-2xl">
        <CardHeader>
          <CardTitle>CSV file</CardTitle>
          <CardDescription>
            Only <span className="font-mono text-xs">.csv</span> files are supported in this
            milestone (maximum 50 MiB). Other formats will be rejected by the server.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSubmit} noValidate>
            <UploadDropzone file={file} onFileSelected={setFile} disabled={uploading} />

            {oversized ? (
              <p role="alert" className="mt-3 text-sm text-error">
                This file is larger than the 50 MiB limit and cannot be uploaded.
              </p>
            ) : null}

            {uploading && progress !== null ? (
              <div className="mt-4">
                <div
                  className="h-1.5 w-full overflow-hidden rounded-full bg-muted"
                  role="progressbar"
                  aria-valuenow={progress}
                  aria-valuemin={0}
                  aria-valuemax={100}
                  aria-label="Upload progress"
                >
                  <div
                    className="h-full bg-primary transition-[width] duration-150"
                    style={{ width: `${progress}%` }}
                  />
                </div>
                <p className="mt-1.5 font-mono text-xs text-muted-foreground">
                  Uploading… {progress}%
                </p>
              </div>
            ) : null}

            {errorMessage ? (
              <p
                role="alert"
                className="mt-4 rounded-md border border-error/30 bg-error/5 px-3 py-2.5 text-sm text-error"
              >
                {errorMessage}
              </p>
            ) : null}

            {succeeded ? (
              <p role="status" className="mt-4 flex items-center gap-2 text-sm text-success">
                <CheckCircle2 className="size-4" aria-hidden />
                Upload complete — opening the dataset…
              </p>
            ) : null}

            <div className="mt-6 flex flex-wrap items-center gap-3">
              <Button type="submit" disabled={!canSubmit}>
                {uploading ? (
                  <Loader2 className="animate-spin" aria-hidden />
                ) : (
                  <Upload aria-hidden />
                )}
                {uploading ? "Uploading…" : "Upload dataset"}
              </Button>
              <Button asChild type="button" variant="outline">
                <Link href="/datasets">Cancel</Link>
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>
    </>
  );
}
