// Check the generated Pages assets against the published CSV without private recordings.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const read = path => fs.readFileSync(path, "utf8").trim();
const [scores, study] = read("web/scores.js").split("\n").map(line =>
  JSON.parse(line.slice(line.indexOf("=") + 1, -1)));
const csv = read("artifacts/cross_test/cross_test_1C_29.csv").split("\n");
const headers = csv.shift().split(",");
const seen = new Set();
for (const line of csv) {
  const fields = line.split(",");
  const row = Object.fromEntries(headers.map((key, i) => [key, fields[i]]));
  const key = [row.dataset, row.sensor, row.method].join("/");
  assert(!seen.has(key), key);
  seen.add(key);
  const flight = scores[row.dataset];
  assert.equal(flight.split, "test");
  const data = flight[row.sensor];
  assert.deepEqual(data[row.method], [
    +row.M0_x, +row.M0_y, +row.M0_z, +row.M1, row.M2_ms ? +row.M2_ms : null, +row.M3_db, row.eligible
  ], key);
  assert.equal(data.B1[5], +row.B1_M3_db);
}
const tests = Object.values(scores).filter(s => s.split === "test");
assert.equal(seen.size, tests.length * 6);
assert.equal(tests.length, 29);
assert.equal(tests.filter(s => s.gyro.motion_fir[4] === null).length, 3);
assert.equal(Object.keys(study.minus).length, 2);
assert.deepEqual(Object.keys(study.frame).sort(), ["circle", "demo"]);
for (const [name, flight] of Object.entries(scores)) {
  for (const sensor of ["gyro", "acc"]) {
    const methods = flight[sensor];
    for (const method of ["B0", "B1", "motion_fir", "rls100"]) {
      const [, , , , delay, vibration, verdict] = methods[method];
      const ok = (delay === null || delay <= 3 + 1e-9) && vibration <= methods.B1[5] + 1e-9;
      assert.equal(verdict, sensor === "gyro" ? (ok ? "yes" : "no") : "", name);
    }
  }
  const script = read("web/signals/" + flight.file);
  const prefix = "signals[" + JSON.stringify(name) + "]=";
  assert(script.startsWith(prefix));
  const windows = JSON.parse(script.slice(prefix.length, -1));
  assert.equal(windows.length, 6);
  for (const [, time, psd] of windows) {
    assert.equal(time.length, 5);
    assert.equal(psd.length, 5);
    assert(time.every(a => a.length === flight.fs && a.every(Number.isFinite)));
    assert(psd.every(a => a.length === flight.fs / 2 + 1 && a.every(Number.isFinite)));
  }
}
console.log("Verified", seen.size, "CSV rows and", Object.keys(scores).length, "signal files");
