import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { Markdown } from "./markdown";

describe("Markdown", () => {
  it("renders headings, emphasis, inline code and lists", () => {
    const { container } = render(
      <Markdown text={"## Title\n\nSome **bold** and *italic* and `code`.\n\n- one\n- two"} />,
    );
    expect(container.querySelector("strong")).toHaveTextContent("bold");
    expect(container.querySelector("em")).toHaveTextContent("italic");
    expect(container.querySelector("code")).toHaveTextContent("code");
    expect(container.querySelectorAll("li")).toHaveLength(2);
    expect(container.textContent).toContain("Title");
  });

  it("renders GFM tables", () => {
    const table = "| Metric | Value |\n|---|---|\n| mean | 2.5 |\n| std | 0.5 |";
    const { container } = render(<Markdown text={table} />);
    expect(container.querySelectorAll("table thead th")).toHaveLength(2);
    expect(container.querySelectorAll("tbody tr")).toHaveLength(2);
    expect(container.textContent).toContain("2.5");
  });

  it("renders fenced code blocks verbatim", () => {
    const { container } = render(<Markdown text={"```python\nprint('<x>')\n```"} />);
    const code = container.querySelector("pre code");
    expect(code).toHaveTextContent("print('<x>')");
  });

  it("never interprets raw HTML from the model", () => {
    const { container } = render(
      <Markdown text={'<script>alert("x")</script><img src=x onerror="alert(1)">'} />,
    );
    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector("img")).toBeNull();
    expect(container.textContent).toContain("<script>");
  });

  it("renders unsafe links as plain text", () => {
    const { container } = render(<Markdown text={"[click](javascript:alert(1))"} />);
    expect(container.querySelector("a")).toBeNull();
    expect(container.textContent).toContain("click");
  });

  it("renders safe links, marking external ones", () => {
    const { container } = render(
      <Markdown text={"[docs](https://example.com) and [ml](/ml)"} />,
    );
    const anchors = [...container.querySelectorAll("a")];
    expect(anchors).toHaveLength(2);
    expect(anchors[0]).toHaveAttribute("href", "https://example.com");
    expect(anchors[0]).toHaveAttribute("rel", "noreferrer noopener");
    expect(anchors[1]).toHaveAttribute("href", "/ml");
    expect(anchors[1]).not.toHaveAttribute("target");
  });

  it("delegates cleaning_recommendation blocks to the custom renderer", () => {
    const renderer = vi.fn((payload: unknown, raw: string) => (payload && raw ? (
      <div data-testid="recommendation">card</div>
    ) : null));
    render(
      <Markdown
        text={'```cleaning_recommendation\n{"issue": "Missing values"}\n```'}
        renderRecommendation={renderer}
      />,
    );
    expect(renderer).toHaveBeenCalledTimes(1);
    expect(renderer.mock.calls[0][0]).toEqual({ issue: "Missing values" });
    expect(screen.getByTestId("recommendation")).toBeInTheDocument();
  });

  it("falls back to a code block when the recommendation JSON is invalid", () => {
    const renderer = vi.fn((payload: unknown, raw: string) => (payload && raw ? (
      <div data-testid="recommendation">card</div>
    ) : null));
    const { container } = render(
      <Markdown text={"```cleaning_recommendation\nnot json\n```"} renderRecommendation={renderer} />,
    );
    expect(renderer).not.toHaveBeenCalled();
    expect(container.querySelector("pre code")).toHaveTextContent("not json");
  });

  it("renders plain text without crashing on malformed markdown", () => {
    const { container } = render(<Markdown text={"**unclosed | pipe\n```unclosed fence"} />);
    expect(container.textContent).toContain("unclosed");
  });
});
