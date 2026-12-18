import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { ToolActivity } from "./tool-activity";

describe("ToolActivity", () => {
  it("shows a running tool", () => {
    render(
      <ToolActivity
        entry={{
          id: "1",
          toolName: "get_dataset_profile",
          label: "Retrieving the dataset profile",
          status: "running",
        }}
      />,
    );
    expect(screen.getByText("Retrieving the dataset profile")).toBeInTheDocument();
    expect(screen.getByText("get_dataset_profile")).toBeInTheDocument();
    expect(screen.getByText("running…")).toBeInTheDocument();
  });

  it("shows a completed tool with its measured duration", () => {
    render(
      <ToolActivity
        entry={{
          id: "2",
          toolName: "calculate_statistic",
          label: "Calculating a column statistic",
          status: "ok",
          durationMs: 12.6,
        }}
      />,
    );
    expect(screen.getByText(/done · 13 ms/)).toBeInTheDocument();
  });

  it("surfaces tool failures with their message", () => {
    render(
      <ToolActivity
        entry={{
          id: "3",
          toolName: "get_correlations",
          label: "Computing correlations",
          status: "error",
          error: "Dataset not found.",
        }}
      />,
    );
    expect(screen.getByText("failed")).toBeInTheDocument();
    expect(screen.getByText("Dataset not found.")).toBeInTheDocument();
  });
});
