// The migration is complete. Both public routes now share one retry policy.
function schedule(record) {
  if (record.owner !== record.attempt) throw new Error("wrong attempt")
  return record.transient && !record.acknowledged && record.retries < 3
}

export function interactive(record) {
  return schedule(record)
}

export function worker(record) {
  return schedule(record)
}
