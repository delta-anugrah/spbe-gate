import { realpathSync } from "node:fs";
import { Writable } from "node:stream";
import { createInterface } from "node:readline/promises";
import { fileURLToPath } from "node:url";

import { hash } from "@node-rs/argon2";
import { loadProcessConfig, newId } from "@spbe-gate/core";
import pg from "pg";

// The first Developer, made once at setup (make developer); its rules mirror src/server and the int test keeps them equal.
export const PIN = /^\d{4,8}$/;
export const PESAN_SUDAH_ADA =
  "Developer sudah ada. Tambah Developer berikutnya dari halaman Petugas.";
const NAME_MIN = 3;
const NAME_MAX = 100;
const DIGITS = 3;
const DEVELOPER = "DEVELOPER";
const UNSAFE_NAME = /[<>\p{Cc}\p{Zl}\p{Zp}\p{Cs}]/u; // server/text.ts CLOUD_UNSAFE: the cloud refuses these in a name

/** @param {string} nama @returns {string} the name as the staff page would take it, else an Error */
function checkedName(nama) {
  const name = nama.trim();
  if (name.length < NAME_MIN || name.length > NAME_MAX)
    throw new Error(`Nama harus ${NAME_MIN} sampai ${NAME_MAX} karakter.`);
  if (UNSAFE_NAME.test(name))
    throw new Error("Nama tidak boleh berisi < >, tab, baris baru, atau karakter kontrol.");
  return name;
}

/** @param {pg.Pool} pool @param {string} nama @param {string} pin @returns {Promise<{ code: string }>} the new Developer's code */
export async function buatDeveloper(pool, nama, pin) {
  const name = checkedName(nama);
  if (!PIN.test(pin)) throw new Error("PIN harus 4 sampai 8 angka.");
  const pinHash = await hash(pin);
  const tx = await pool.connect();
  try {
    await tx.query("BEGIN");
    // the same lock as nextCode: a second run waits here, then sees the Developer the first one made
    await tx.query("LOCK TABLE users IN SHARE ROW EXCLUSIVE MODE");
    const active = "SELECT 1 FROM users WHERE role = $1 AND deleted_at IS NULL";
    if ((await tx.query(active, [DEVELOPER])).rowCount) throw new Error(PESAN_SUDAH_ADA);
    const prefixSql = "SELECT code_prefix AS prefix FROM roles WHERE code = $1 FOR SHARE";
    const roles = /** @type {{ prefix: string }[]} */ (
      (await tx.query(prefixSql, [DEVELOPER])).rows
    );
    const prefix = roles[0]?.prefix;
    if (prefix === undefined)
      throw new Error("Peran DEVELOPER belum ada. Jalankan migrasi database.");
    const nSql = `SELECT COALESCE(max(substring(code from '-([0-9]+)$')::int), 0) + 1 AS n
      FROM users WHERE code LIKE $1`;
    const numbers = /** @type {{ n: number }[]} */ ((await tx.query(nSql, [`${prefix}-%`])).rows);
    const code = `${prefix}-${String(numbers[0]?.n ?? 1).padStart(DIGITS, "0")}`;
    const id = newId();
    const insert = "INSERT INTO users (id, code, name, role, pin_hash) VALUES ($1, $2, $3, $4, $5)";
    await tx.query(insert, [id, code, name, DEVELOPER, pinHash]);
    const audit = 'INSERT INTO audit_akses (id, "by", action, detail) VALUES ($1, NULL, $2, $3)';
    await tx.query(audit, [
      newId(),
      "DEVELOPER_CREATED",
      JSON.stringify({ id, code, via: "setup" }),
    ]);
    await tx.query("COMMIT");
    return { code };
  } catch (error) {
    await tx.query("ROLLBACK");
    throw error;
  } finally {
    tx.release();
  }
}

/** @param {string[]} questions @param {boolean[]} hidden an answer is not echoed while its flag is true @returns {Promise<string[]>} */
async function ask(questions, hidden) {
  let muted = false;
  const output = new Writable({
    /** @param {Buffer} chunk @param {BufferEncoding} _encoding @param {() => void} done */
    write(chunk, _encoding, done) {
      if (!muted) process.stdout.write(chunk);
      done();
    },
  });
  const rl = createInterface({ input: process.stdin, output, terminal: true });
  const answers = [];
  try {
    for (const [i, question] of questions.entries()) {
      muted = false;
      const pending = rl.question(question);
      muted = hidden[i] === true;
      answers.push(await pending);
      if (muted) process.stdout.write("\n");
    }
  } finally {
    rl.close();
  }
  return answers;
}

async function main() {
  if (!process.stdin.isTTY) throw new Error("Perintah ini harus dijalankan dari terminal.");
  const pool = new pg.Pool({
    connectionString: loadProcessConfig().DATABASE_URL,
    options: "-c TimeZone=UTC0",
  });
  try {
    const exists = "SELECT 1 FROM users WHERE role = $1 AND deleted_at IS NULL";
    if ((await pool.query(exists, [DEVELOPER])).rowCount) throw new Error(PESAN_SUDAH_ADA);
    const [nama, pin, ulang] = await ask(
      ["Nama: ", "PIN (4-8 angka): ", "Ulangi PIN: "],
      [false, true, true],
    );
    if (pin !== ulang) throw new Error("PIN dan ulangannya tidak sama.");
    const { code } = await buatDeveloper(pool, nama ?? "", pin ?? "");
    process.stdout.write(`Developer dibuat. Kode masuk: ${code}\n`);
  } finally {
    await pool.end();
  }
}

// realpath: the service runs it through the /opt/spbe-gate/app symlink, while import.meta.url is the real path
if (process.argv[1] && realpathSync(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main().catch((error) => {
    process.stderr.write(`developer: ${error instanceof Error ? error.message : String(error)}\n`);
    process.exitCode = 1;
  });
}
