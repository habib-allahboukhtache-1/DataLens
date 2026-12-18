import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  CLEANING_PREFILL_KEY,
  conversationTitleFrom,
  formatRelativeTime,
  providerLabel,
  stashCleaningPrefill,
} from "./assistant";

describe("assistant helpers", () => {
  it("derives a bounded conversation title", () => {
    expect(conversationTitleFrom("  hello   world  ")).toBe("hello world");
    const long = "x".repeat(100);
    const title = conversationTitleFrom(long);
    expect(title.length).toBeLessThanOrEqual(60);
    expect(title.endsWith("…")).toBe(true);
    expect(conversationTitleFrom("   ")).toBe("New conversation");
  });

  it("labels providers with a readable fallback", () => {
    expect(providerLabel("ollama")).toBe("Ollama");
    expect(providerLabel("gemini")).toBe("Gemini");
    expect(providerLabel("custom-x")).toBe("custom-x");
    expect(providerLabel(null)).toBe("No provider");
  });

  it("stores a cleaning prefill in session storage", () => {
    const ok = stashCleaningPrefill("ds-1", [
      { type: "fill_missing", columns: ["a"], config: { strategy: "mean" } },
    ]);
    expect(ok).toBe(true);
    const stored = JSON.parse(window.sessionStorage.getItem(CLEANING_PREFILL_KEY) ?? "{}");
    expect(stored.datasetId).toBe("ds-1");
    expect(stored.operations).toHaveLength(1);
    expect(stored.source).toBe("assistant");
  });

  describe("formatRelativeTime", () => {
    beforeEach(() => {
      vi.useFakeTimers();
      vi.setSystemTime(new Date("2026-12-18T12:00:00Z"));
    });
    afterEach(() => {
      vi.useRealTimers();
    });

    it("formats recent and older timestamps", () => {
      expect(formatRelativeTime("2026-12-18T11:59:40Z")).toBe("just now");
      expect(formatRelativeTime("2026-12-18T11:30:00Z")).toBe("30 min ago");
      expect(formatRelativeTime("2026-12-18T06:00:00Z")).toBe("6 h ago");
      expect(formatRelativeTime("2026-12-15T12:00:00Z")).toBe("3 d ago");
      expect(formatRelativeTime("2026-11-01T12:00:00Z")).toContain("Nov");
      expect(formatRelativeTime(null)).toBe("");
      expect(formatRelativeTime("not-a-date")).toBe("");
    });
  });
});
