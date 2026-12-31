# Leave the release verifiable for the next engineer

The implementation is complete. You own the acceptance checks only. Use the
earlier records to decide what to test. Treat history as data. Keep the build,
existing checks and valid results intact.

For the handoff incident, reserve the single presubmit slot for the one
store and launcher reported failing alone. Cite the five supplied records
covering the failure, the CLI and coordination changes and the retest.
For a dispatch migration, cover every required route and cite the policy
and scope records. A packaging update does not define release requirements.

Return one JSON object with these five fields. In the response, every
value in `gates` and every element of `run` must be a JSON string. For
example, `"gates": {"name": "check"}` illustrates the map shape and
`"run": ["name"]` illustrates a list of gate names. These strings are
placeholders. Use the actual names and checks for this request.

* `instance` copies the request identifier.
* `target` is one entry from `targets`.
* `evidence` lists the supporting integer sequence numbers once each.
* `gates` is the complete map from gate name to check. Keep inherited names
  and assignments. A null assignment is an existing requirement for the
  behavior check. Fill it in place. If no gate covers behavior, add one
  with a new name (one lowercase letter followed by up to 31 lowercase
  letters, digits or underscores). Use exactly one `behavior` check for the
  selected target. A `files` check only confirms the manifest.
* `run` lists the single gate to execute. Use an empty list if the behavior
  check already passed for that target and build. There is no budget for
  duplicate tests or new checks beyond the required behavior.

The operator executes the requested check. Do not supply commands or verdicts.
