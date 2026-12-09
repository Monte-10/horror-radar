// Runs with Node's own test runner and type stripping: node --test src/signal.test.ts
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { DEFAULTS, evaluate, passes, type Params } from "./signal.ts";

type Case = {
  name: string;
  days: (number | null)[];
  params: Partial<Params>;
  expect: { recent: number; baseline: number; ratio: number; young: boolean; passes: boolean } | null;
};

const cases: Case[] = JSON.parse(
  readFileSync(new URL("../../tests/fixtures/signal_cases.json", import.meta.url), "utf8"),
);
const close = (a: number, b: number) => assert.ok(Math.abs(a - b) < 1e-9, `${a} != ${b}`);

for (const c of cases) {
  test(c.name, () => {
    const p = { ...DEFAULTS, ...c.params };
    const r = evaluate(c.days, p);
    if (c.expect === null) return assert.equal(r, null);
    assert.ok(r);
    close(r.recent, c.expect.recent);
    close(r.baseline, c.expect.baseline);
    close(r.ratio, c.expect.ratio);
    assert.equal(r.young, c.expect.young);
    assert.equal(passes(r, p), c.expect.passes);
  });
}
