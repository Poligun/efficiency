import net from "node:net";

import { describe, expect, it } from "vitest";

import { freePort } from "./ports";

/** An error as Node's net reports one, with its code. */
function netError(message: string, code: string): Error {
  return Object.assign(new Error(message), { code });
}

describe("freePort", () => {
  it("returns a port the host can bind now", async () => {
    const port = await freePort("127.0.0.1");
    const server = net.createServer();
    await new Promise<void>((listening, failed) => {
      server.once("error", failed);
      server.listen(port, "127.0.0.1", listening);
    });
    await new Promise((closed) => server.close(closed));
    expect(port).toBeGreaterThan(0);
  });

  it("probes again when the port it picked is taken before the check", async () => {
    const picks = [41000, 41001];
    const tried: number[] = [];
    const port = await freePort("127.0.0.1", {
      pick: () => Promise.resolve(picks.shift() ?? 0),
      bind: (candidate) => {
        tried.push(candidate);
        return candidate === 41000
          ? Promise.reject(netError("taken", "EADDRINUSE"))
          : Promise.resolve();
      },
    });
    expect(port).toBe(41001);
    expect(tried).toEqual([41000, 41001]);
  });

  it("gives up after its attempts, saying so", async () => {
    await expect(
      freePort("127.0.0.1", {
        pick: () => Promise.resolve(41000),
        bind: () => Promise.reject(netError("taken", "EADDRINUSE")),
      }),
    ).rejects.toThrow(/no free port on 127\.0\.0\.1/);
  });

  it("passes any other failure on", async () => {
    await expect(
      freePort("127.0.0.1", {
        pick: () => Promise.resolve(41000),
        bind: () => Promise.reject(netError("denied", "EACCES")),
      }),
    ).rejects.toThrow(/denied/);
  });
});
