import { describe, expect, it, vi } from "vitest";
import { checkService } from "./api";

describe("Contrat de santé", () => {
  it("refuse une réponse HTTP 200 qui ne respecte pas le contrat", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({ ok: true, json: async () => ({}) }),
    );
    expect(await checkService("health", new AbortController().signal)).toBe(
      "down",
    );
  });
  it("confirme PostgreSQL uniquement lorsque ready et database sont positifs", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue({
          ok: true,
          json: async () => ({ status: "ready", database: "up" }),
        }),
    );
    expect(await checkService("ready", new AbortController().signal)).toBe(
      "up",
    );
  });
});
