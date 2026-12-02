// @vitest-environment jsdom
import React, { act } from "react";
import { createRoot, Root } from "react-dom/client";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { Account } from "../src/App";
import { Settings, Knowledge } from "../src/panels";
import { Markdown } from "../src/markdown";
import { parseEvents } from "../src/api";
import type { Preferences } from "../src/types";

let host: HTMLDivElement, root: Root;
const prefs: Preferences = {
  memory: false,
  appearance: "dark",
  language: "English",
  style: "Balanced",
  model: "starter",
  voice: "",
  allow_speech_service: false,
};
beforeEach(() => {
  (globalThis as any).IS_REACT_ACT_ENVIRONMENT = true;
  host = document.createElement("div");
  document.body.append(host);
  root = createRoot(host);
  HTMLDialogElement.prototype.showModal = vi.fn();
  HTMLDialogElement.prototype.close = vi.fn();
});
afterEach(() => {
  act(() => root.unmount());
  host.remove();
  vi.unstubAllGlobals();
});
it("retains fragmented stream events across reads", () => {
  const one = parseEvents(
    'data: {"type":"token","data":"a"}\n\ndata: {"type":"do',
  );
  expect(one.events[0].data).toBe("a");
  expect(parseEvents(one.rest + 'ne","data":{}}\n\n').events[0].type).toBe(
    "done",
  );
});
it("renders safe highlighted markdown and removes embedded active elements", () => {
  act(() =>
    root.render(
      <Markdown
        text={
          "# Example\n\n<script>alert(1)</script>\n\n```python\ndef add(x):\n    return x+1\n```"
        }
      />,
    ),
  );
  expect(host.querySelector("script")).toBeNull();
  expect(host.querySelector(".token.keyword")?.textContent).toBe("def");
});
it("sign-in failure is visible and password field is labeled", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(
      async () =>
        new Response('{"detail":"Username or password is incorrect."}', {
          status: 401,
        }),
    ),
  );
  act(() => root.render(<Account onLogin={() => {}} cancel={() => {}} />));
  expect(
    host.querySelector("input[type=password]")?.parentElement?.textContent,
  ).toContain("Password");
  await act(async () => {
    host
      .querySelector("form")!
      .dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
  });
  expect(host.querySelector("[role=alert]")?.textContent).toMatch(/incorrect/);
});
it("saves memory preference and disables unavailable key storage", () => {
  const save = vi.fn();
  act(() =>
    root.render(
      <Settings
        prefs={prefs}
        save={save}
        account="test"
        health={{ keys: false }}
        notify={() => {}}
        openAccount={() => {}}
        logout={() => {}}
      />,
    ),
  );
  act(() =>
    host.querySelector<HTMLInputElement>("input[type=checkbox]")!.click(),
  );
  expect(save).toHaveBeenCalledWith({ ...prefs, memory: true });
  expect(
    host.querySelector<HTMLInputElement>("input[type=password]")?.disabled,
  ).toBe(true);
});
it("uploads a selected file and refreshes the library", async () => {
  const calls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string, opts: RequestInit) => {
      calls.push(opts.method + " " + path);
      if (opts.method === "POST")
        expect((opts.body as FormData).get("file")).toBeInstanceOf(File);
      return new Response(
        JSON.stringify(opts.method === "POST" ? { id: "doc1" } : []),
        { status: 200 },
      );
    }),
  );
  await act(async () =>
    root.render(<Knowledge project={null} notify={() => {}} ask={() => {}} />),
  );
  const picker = host.querySelector<HTMLInputElement>("input[type=file]")!;
  Object.defineProperty(picker, "files", {
    value: [new File(["a sample"], "trial.txt", { type: "text/plain" })],
  });
  await act(async () =>
    picker.dispatchEvent(new Event("change", { bubbles: true })),
  );
  expect(calls).toEqual([
    "GET /api/v1/documents",
    "POST /api/v1/documents",
    "GET /api/v1/documents",
  ]);
});
