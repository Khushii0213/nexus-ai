// @vitest-environment jsdom
import React, { act } from "react";
import { createRoot } from "react-dom/client";
import { spawn } from "node:child_process";
import { createInterface } from "node:readline";
import { it, vi, expect } from "vitest";
import App from "../src/App";

it.runIf(!!process.env.NEXUS_TEST_PYTHON)(
  "sends a prompt from React through the offline question-answering path and reloads its persisted response",
  async () => {
    const proc = spawn(
      process.env.NEXUS_TEST_PYTHON!,
      ["-m", "backend.tests.ui_bridge"],
      { cwd: "..", stdio: ["pipe", "pipe", "ignore"] },
    );
    let seq = 0;
    const pending = new Map<number, (response: Response) => void>();
    const rl = createInterface({ input: proc.stdout });
    rl.on("line", (line) => {
      const r = JSON.parse(line);
      pending.get(r.id)?.(
        new Response(r.body, {
          status: r.status,
          headers: { "Content-Type": r.type || "application/json" },
        }),
      );
      pending.delete(r.id);
    });
    const calls: string[] = [];
    vi.stubGlobal(
      "fetch",
      (url: string, opts: RequestInit = {}) =>
        new Promise<Response>((resolve) => {
          const id = ++seq;
          pending.set(id, resolve);
          calls.push(url);
          proc.stdin.write(
            JSON.stringify({
              id,
              url,
              method: opts.method || "GET",
              body: opts.body,
              headers: opts.headers || {},
            }) + "\n",
          );
        }),
    );
    vi.stubGlobal(
      "ResizeObserver",
      class {
        observe() {}
        disconnect() {}
        unobserve() {}
      },
    );
    Object.defineProperty(HTMLCanvasElement.prototype, "getContext", {
      configurable: true,
      value: () => null,
    });
    HTMLElement.prototype.scrollIntoView = vi.fn();
    (globalThis as any).IS_REACT_ACT_ENVIRONMENT = true;
    const host = document.createElement("div");
    document.body.append(host);
    const root = createRoot(host);
    async function until(check: () => boolean) {
      for (let i = 0; i < 200; i++) {
        if (check()) return;
        await act(async () => {
          await new Promise((r) => setTimeout(r, 30));
        });
      }
      throw Error("UI condition timed out");
    }
    const click = (b: HTMLElement) => act(() => b.click());
    const button = (text: string) =>
      Array.from(host.querySelectorAll("button")).find((b) =>
        b.textContent?.includes(text),
      )!;
    try {
      act(() => root.render(<App />));
      await until(() => !!host.textContent?.includes("System online"));
      click(button("Ask a question"));
      expect(host.querySelector("textarea")?.value).toBe("What is machine learning?");
      click(host.querySelector('[aria-label="Send message"]')!);
      await until(
        () =>
          !!host.querySelector(".assistant .markdown")?.textContent &&
          !!host.querySelector('[aria-label="Send message"]'),
      );
      expect(calls).toContain("/api/v1/chat");
      const answer = host.querySelector(".assistant .markdown")!.textContent;
      expect(answer).toContain("learns patterns from examples");
      await until(() => !!host.querySelector(".recent button"));
      click(button("New chat"));
      expect(host.querySelector("h1")?.textContent).toContain("mind");
      click(host.querySelector(".recent button")!);
      await until(
        () =>
          host.querySelector(".assistant .markdown")?.textContent === answer,
      );
      click(host.querySelector('[aria-label="Toggle activity panel"]')!);
      expect(host.querySelector(".inspector")?.textContent).toContain(
        "Synthesis",
      );
    } finally {
      act(() => root.unmount());
      host.remove();
      rl.close();
      proc.stdin.end();
      vi.unstubAllGlobals();
    }
  },
  20000,
);
