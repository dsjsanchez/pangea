import assert from "node:assert/strict";
import { webcrypto } from "node:crypto";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { runInNewContext } from "node:vm";
import ts from "typescript";

const source = readFileSync(new URL("../src/lib/uuid.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.CommonJS },
});

function load(crypto) {
  const exports = {};
  runInNewContext(outputText, { exports, crypto, Uint8Array });
  return exports.createUuid;
}

test("uses native randomUUID when available", () => {
  const expected = "12345678-1234-4234-8234-123456789abc";
  assert.equal(load({ randomUUID: () => expected })(), expected);
});

test("generates distinct UUID v4 identifiers without randomUUID on HTTP", () => {
  const createUuid = load({ getRandomValues: (bytes) => webcrypto.getRandomValues(bytes) });
  const ids = Array.from({ length: 1000 }, () => createUuid());
  for (const id of ids) {
    assert.match(id, /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
  }
  assert.equal(new Set(ids).size, ids.length);
});
