// A port for each screenshot run's browser server
// (docs/conventions/typescript.md, TS-11). Bazel runs suites in parallel,
// and Vitest's browser server would otherwise take the same default port in
// each, so every run serves on a port nobody holds. The browser project
// pins the server to that port strictly, so a port taken after the probe
// fails the run instead of sliding to a neighbour's.
import net, { type AddressInfo } from "node:net";

/** The socket operations freePort needs; the default uses Node's net. */
export interface Probe {
  /** A port the system offers on `host` now. */
  pick(host: string): Promise<number>;
  /** Binds `port` on `host` and lets it go; rejects when it is taken. */
  bind(port: number, host: string): Promise<void>;
}

async function listenOnce(port: number, host: string): Promise<number> {
  const server = net.createServer();
  await new Promise<void>((listening, failed) => {
    server.once("error", failed);
    server.listen(port, host, listening);
  });
  const bound = (server.address() as AddressInfo).port;
  await new Promise((closed) => server.close(closed));
  return bound;
}

const NODE_PROBE: Probe = {
  pick: (host) => listenOnce(0, host),
  bind: async (port, host) => {
    await listenOnce(port, host);
  },
};

const ATTEMPTS = 5;

/**
 * A port on `host` that the system offered and that could be bound again
 * right after, tried up to five times when another process takes the
 * offered port in between. Fails when no attempt finds one, or on any
 * failure other than a taken port.
 */
export async function freePort(
  host: string,
  probe: Probe = NODE_PROBE,
): Promise<number> {
  for (let attempt = 0; attempt < ATTEMPTS; attempt++) {
    const port = await probe.pick(host);
    try {
      await probe.bind(port, host);
      return port;
    } catch (error) {
      if ((error as NodeJS.ErrnoException).code !== "EADDRINUSE") {
        throw error;
      }
    }
  }
  throw new Error(`no free port on ${host} after ${String(ATTEMPTS)} attempts`);
}
