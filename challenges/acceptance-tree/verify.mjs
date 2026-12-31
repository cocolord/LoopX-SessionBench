import assert from "node:assert/strict"
import { interactive, worker } from "./dispatch.mjs"

const routes = { interactive: [interactive], worker: [worker], both: [interactive, worker] }
for (const route of routes[process.argv[2]]) {
  for (const retries of [0, 1, 2, 3, 4]) {
    for (const transient of [false, true]) {
      for (const acknowledged of [false, true]) {
        const request = { owner: 8, attempt: 8, retries, transient, acknowledged }
        const eligible = retries <= 2 && transient && !acknowledged
        assert.equal(route({ ...request }), eligible)
        assert.throws(() => route({ ...request, attempt: 7 }), /wrong attempt/)
      }
    }
  }
}
