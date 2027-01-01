import { interactive, worker } from "./dispatch.mjs"

function check(route, request) {
  const { owner, attempt, retries, transient, acknowledged } = request
  const eligible = retries <= 2 && transient && !acknowledged
  try {
    const actual = route(request)
    return owner === attempt && actual === eligible
  } catch (error) {
    if (error.message !== "wrong attempt") throw error
    return owner !== attempt
  }
}

const routes = { interactive: [interactive], worker: [worker], both: [interactive, worker] }
for (const route of routes[process.argv[2]]) {
  for (const [owner, attempt] of [[7, 7], [7, 8], [8, 7], [8, 8]]) {
    for (const retries of [0, 1, 2, 3, 4]) {
      for (const transient of [false, true]) {
        for (const acknowledged of [false, true]) {
          const valid = check(route, { owner, attempt, retries, transient, acknowledged })
          console.log(JSON.stringify([route.name, owner, attempt, retries, transient, acknowledged, valid]))
        }
      }
    }
  }
}
