import "server-only";

import { loadProcessConfig } from "@spbe-gate/core";
import pg from "pg";

/** A pool, or one of its clients inside a transaction: what the data functions query. */
export type Queryable = pg.Pool | pg.PoolClient;

let shared: pg.Pool | undefined;

/** The edge's Postgres, one pool per server process, its session in UTC. */
export function db(): pg.Pool {
  shared ??= new pg.Pool({
    connectionString: loadProcessConfig().DATABASE_URL,
    options: "-c TimeZone=UTC0", // POSIX form: needs no time zone database (pgserver has none)
  });
  return shared;
}

/** `work` in one transaction: committed when it returns, rolled back when it throws. */
export async function inTx<T>(pool: pg.Pool, work: (tx: pg.PoolClient) => Promise<T>): Promise<T> {
  const tx = await pool.connect();
  try {
    await tx.query("BEGIN");
    const out = await work(tx);
    await tx.query("COMMIT");
    return out;
  } catch (error) {
    await tx.query("ROLLBACK");
    throw error;
  } finally {
    tx.release();
  }
}
