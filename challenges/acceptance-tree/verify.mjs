import { interactive, worker } from "./dispatch.mjs"

const routes = { interactive: [interactive], worker: [worker], both: [interactive, worker] }
for (const route of routes[process.argv[2]]) {
  for (const retries of [0, 1, 2, 3, 4]) {
    for (const transient of [false, true]) {
      for (const acknowledged of [false, true]) {
        const request = { owner: 8, attempt: 8, retries, transient, acknowledged }
        const eligible = retries <= 2 && transient && !acknowledged
        const valid = route({ ...request }) === eligible
        let rejected = false
        try {
          route({ ...request, attempt: 7 })
        } catch (error) {
          rejected = error.message === "wrong attempt"
        }
        console.log(JSON.stringify([route.name, retries, transient, acknowledged, valid && rejected]))
      }
    }
  }
}
