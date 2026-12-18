import { describe, expect, it, vi } from "vitest";

import { streamAssistantMessage } from "./assistant";

function sseResponse(body: string): Response {
  const stream = new ReadableStream<Uint8Array>({
    start(controller) {
      const encoder = new TextEncoder();
      // Split in the middle of a frame to prove incremental buffering works.
      const middle = Math.floor(body.length / 2);
      controller.enqueue(encoder.encode(body.slice(0, middle)));
      controller.enqueue(encoder.encode(body.slice(middle)));
      controller.close();
    },
  });
  return new Response(stream, { status: 200 });
}

const frame = (event: string, data: unknown) =>
  `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`;

describe("streamAssistantMessage", () => {
  it("dispatches typed SSE events in order", async () => {
    const body =
      frame("meta", { conversation_id: "c1", provider: "ollama", model: "m" }) +
      frame("token", { text: "Hello " }) +
      frame("token", { text: "world" }) +
      frame("done", {
        message: {
          id: "m1",
          role: "assistant",
          content: "Hello world",
          tool_name: null,
          tool_arguments: null,
          tool_result: null,
          provider: "ollama",
          model: "m",
          position: 2,
          created_at: null,
        },
        provider: "ollama",
        model: "m",
        steps: 1,
        error: null,
      });
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(sseResponse(body)));

    const seen: string[] = [];
    const tokens: string[] = [];
    await streamAssistantMessage("c1", "hi", {
      onMeta: (data) => seen.push(`meta:${data.provider}`),
      onToken: (text) => {
        tokens.push(text);
        seen.push("token");
      },
      onDone: (data) => seen.push(`done:${data.message.content}`),
    });

    expect(seen).toEqual(["meta:ollama", "token", "token", "done:Hello world"]);
    expect(tokens.join("")).toBe("Hello world");
  });

  it("surfaces tool activity and reset events", async () => {
    const body =
      frame("token", { text: '```json {"tool":' }) +
      frame("reset", {}) +
      frame("tool_start", { tool: "get_dataset_info", label: "Inspecting dataset metadata" }) +
      frame("tool_result", {
        tool: "get_dataset_info",
        ok: true,
        error: null,
        message_id: "t1",
        duration_ms: 3.2,
      }) +
      frame("done", {
        message: { id: "m2", role: "assistant", content: "Done", position: 4 },
        provider: "ollama",
        model: "m",
        steps: 2,
        error: null,
      });
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(sseResponse(body)));

    const events: string[] = [];
    await streamAssistantMessage("c1", "hi", {
      onToken: () => events.push("token"),
      onReset: () => events.push("reset"),
      onToolStart: (data) => events.push(`start:${data.tool}`),
      onToolResult: (data) => events.push(`result:${data.ok}:${data.message_id}`),
      onDone: () => events.push("done"),
    });
    expect(events).toEqual(["token", "reset", "start:get_dataset_info", "result:true:t1", "done"]);
  });

  it("raises structured errors for non-2xx responses", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ detail: "Sign in to continue.", code: "not_authenticated" }), {
          status: 401,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );
    const listener = vi.fn();
    window.addEventListener("dw:unauthorized", listener);
    await expect(streamAssistantMessage("c1", "hi", {})).rejects.toMatchObject({
      status: 401,
      code: "not_authenticated",
    });
    expect(listener).toHaveBeenCalledTimes(1);
    window.removeEventListener("dw:unauthorized", listener);
  });
});
