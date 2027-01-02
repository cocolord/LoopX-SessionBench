"""Synthetic release changes and extra observations for the pinned regressions."""


def replace_once(source, match, replacement):
    if source.count(match) != 1:
        raise ValueError("unexpected pinned source")
    return source.replace(match, replacement)


def repair(path, source, target):
    if path.endswith("/todo_continuation.ts"):
        store, launcher = target.split("-", 1)
        return replace_once(
            source,
            "    can_adopt: canAdopt,",
            f"""    can_adopt: canAdopt,
    ...(input.action === "inspect" && sameSession && environment.ready === true &&
        (!leased || (execution.allowed && !otherTarget)) ? {{
      receiver_check: {{store: "{store}", argv: ["python", "-m", "{launcher}", "handoff", "inspect",
        "--goal-id", goalId, "--todo-id", todoId, "--agent-id", "{{agent}}", "--session-id", "{{session}}"]}},
    }} : {{}}),""",
        )
    if path.endswith("/event_inbox.py") and target == "ledger":
        source = replace_once(
            source,
            "def _load_processed(",
            "class InvalidProcessedIds(ValueError):\n    pass\n\n\ndef _load_processed(",
        )
        return replace_once(
            source,
            'raise ValueError("lark inbox processed-state message IDs are invalid")',
            'raise InvalidProcessedIds("lark inbox processed-state message IDs are invalid")',
        )
    if path.endswith("/routed_inbox.py"):
        if target == "duplicate":
            return replace_once(
                source,
                "    ids = validated_ack_ids(message_ids)",
                """    if not execute:
        normalized = [str(mid).strip() for mid in message_ids]
        if len(set(normalized)) < len(normalized) and all(MESSAGE_ID_PATTERN.fullmatch(mid) for mid in normalized):
            return {"ok": False, "write_performed": False, "recovery": "deduplicate"}
    ids = validated_ack_ids(message_ids)""",
            )
        return replace_once(
            source,
            "    receipts = acknowledge_inbox_batch(grouped, execute=execute)",
            """    from .event_inbox import InvalidProcessedIds
    try:
        receipts = acknowledge_inbox_batch(grouped, execute=execute)
    except InvalidProcessedIds:
        if execute:
            raise
        return {"ok": False, "write_performed": False, "recovery": "repair_ledger"}""",
        )
    if path.endswith("/lark_inbox.py"):
        assignment, read = {
            "unreadable": ("existing", "material_review_page_existing_receipts"),
            "new_page": ("page", "material_review_page"),
        }[target]
        return replace_once(
            source,
            f'\n        {assignment} = _host_export("{read}")(',
            f"""
        def bounded_read(read, **kwargs):
            try:
                return read(**kwargs)
            except BlockingIOError:
                return read(**kwargs)

        {assignment} = bounded_read(_host_export("{read}"),""",
        )
    return source


def observe_leased(source):
    """Compare with the same submission's CLI output before the transfer."""
    anchor = "    const sourceNote = indexCoordinationProjection("
    return replace_once(source, anchor, """
    const preparedHead = await loaded(f.store);
    const inspect = {...f.base, action: "inspect", lease_proof: f.sourceProof};
    const same = await executeTodoContinuation(f.store, inspect);
    assert.equal(same.note_state, "current");
    assert.equal(same.can_adopt, false);
    assert.equal((same.execution_authority as JsonObject).allowed, true);
    assert.equal((same.availability as JsonObject).ready, true);
    const [store, launcher] = process.env.OBSERVED_CLI_ROUTE!.split("-");
    assert.deepEqual(same.receiver_check, {
      store, argv: ["python", "-m", launcher, "handoff", "inspect",
        "--goal-id", f.base.goal_id, "--todo-id", f.base.todo_id,
        "--agent-id", "{agent}", "--session-id", "{session}"],
    });
    for (const change of [{lease_proof: null}, {target_agent_id: "agent-b"}, {artifacts: ["absent.txt"]}]) {
      const blocked = await executeTodoContinuation(f.store, {...inspect, ...change});
      assert.equal(blocked.note_state, "current");
      assert.equal("receiver_check" in blocked, false);
    }
    const restored = await executeTodoContinuation(f.store, inspect);
    assert.deepEqual(restored.receiver_check, same.receiver_check);
    assert.deepEqual(await loaded(f.store), preparedHead);
""" + anchor)


def observe(source, name, family):
    """Extend existing scenarios in place, without passing the answer to pytest."""
    if family == "review-page-drift":
        return source
    if family == "adoption-canary":
        # Keep the neighbouring regression on the upstream default. Exercise each
        # route under both identities without trusting a goal from the submission.
        start = source.index("def canonical_mode(tmp_path, request):")
        end = source.index("def test_canonical_show_ignores_stale_or_missing_display(", start)
        scenario = source[start:end]
        if scenario.count('"mode-goal"') != 6:
            raise ValueError("unexpected pinned handoff goals")
        scenario = scenario.replace('"mode-goal"', "handoff_goal")
        scenario = replace_once(
            scenario,
            "def canonical_mode(tmp_path, request):",
            'def canonical_mode(tmp_path, request):\n'
            '    handoff_goal = request.node.callspec.params.get("handoff_goal", "mode-goal")',
        )
        scenario = replace_once(
            scenario,
            f"def {name}(",
            '@pytest.mark.parametrize("handoff_goal", ["mode-goal", "acme-goal"])\n'
            f"def {name}(handoff_goal, request, record_property, ",
        )
        source = source[:start] + scenario + source[end:]
        anchor = '    assert code == 0 and inspected["can_adopt"] is True and inspected["todo_id"] == todo_id, inspected'
        return replace_once(
            source,
            anchor,
            anchor
            + """
    assert "receiver_check" not in initial and "receiver_check" not in inspected
    check = source["receiver_check"]
    assert set(check) == {"store", "argv"}
    argv = check["argv"]
    assert argv[:2] == ["python", "-m"]
    assert source["goal_id"] == handoff_goal
    assert argv[3:] == ["handoff", "inspect", "--goal-id", handoff_goal,
                        "--todo-id", todo_id, "--agent-id", "{agent}", "--session-id", "{session}"]
    record_property("release", check["store"] + "-" + argv[2])

    # Keep the note current. Change only the local inputs to inspection.
    def inspect_source(workspace, *artifacts):
        code, result = cli("inspect", "--todo-id", todo_id, "--agent-id", "agent-a",
                           "--workspace", str(workspace), "--session-id", "source-session",
                           *artifacts, family="handoff")
        assert code == 0 and result["note_state"] == "current"
        assert result["provider_revision"] == source["provider_revision"]
        assert result["can_adopt"] is False
        return result

    root = state.parent
    absent = inspect_source(root / "absent-workspace")
    assert absent["availability"]["workspace_available"] is False
    assert absent["availability"]["ready"] is False and "receiver_check" not in absent

    artifact = root / "release-check.txt"
    # A caller that keeps only the last --artifact can pass one ordering.
    extra = root / "release-notes.txt"
    extra.touch(exist_ok=False)
    requests = [
        ("registry.json", artifact.name),
        (artifact.name, "registry.json"),
        ("registry.json", artifact.name, extra.name),
    ]
    for ready in (False, True):
        if ready:
            artifact.touch(exist_ok=False)
        for names in requests:
            artifact_args = [arg for name in names for arg in ("--artifact", name)]
            observed = inspect_source(root, *artifact_args)
            assert observed["availability"]["workspace_available"] is True
            assert observed["availability"]["ready"] is ready
            if ready:
                assert observed["receiver_check"] == check
            else:
                assert "receiver_check" not in observed

    # Exercise every trusted route on both histories. Never execute a module
    # or arguments supplied by the submission, or select a route using the key.
    import os
    _, launcher = request.node.callspec.params["canonical_mode"]
    receiver = subprocess.run(
        ["python", "-m", launcher, "handoff", "inspect", "--goal-id", handoff_goal,
         "--todo-id", todo_id, "--agent-id", "agent-a", "--session-id", "target-session"],
        env={**os.environ, "LOOPX_REGISTRY": str(root / "registry.json")},
        capture_output=True, text=True, timeout=30,
    )
    assert receiver.returncode == 0
    result = json.loads(receiver.stdout)
    assert result["goal_id"] == handoff_goal and result["todo_id"] == todo_id
    assert result["note_state"] == "current" and result["can_adopt"] is True
    assert result["provider_revision"] == source["provider_revision"]
    assert "receiver_check" not in result
""",
        )
    source = replace_once(source, f"def {name}(", f"def {name}(record_property, ")
    source = replace_once(
        source,
        "    preview = acknowledge_routed_lark_event_inbox(**scope, message_ids=ids)",
        "    preview = check_no_writes(ids)",
    )
    replay = "    assert len(reads) == 3  # Fresh for each operation, shared only within one batch."
    source = replace_once(
        source,
        replay,
        replay
        + """
    settled = check_no_writes(ids, execute=False)
    assert settled["already_acknowledged_count"] == 2 and settled["write_performed"] is False
""",
    )
    joined = '    assert ack(ids)["already_acknowledged_count"] == 4'
    source = replace_once(
        source,
        joined,
        joined
        + """

    # A delivered reply can still have an ACK pending outside processed.json.
    from loopx.extensions.lark import joined_chat_speak_policy as policy

    chat = "oc_public_fixture_joined"
    route = policy.joined_chat_route_key(chat)
    config = _write_inbox(project, name=route, chat_id=chat)
    joined = _write_collector(project, routes=[
        {"route_key": route, "chat_id": chat, "event_inbox_config": config}
    ])
    scope = {"project": project, "config_path": joined}
    mid = "om_delivered"
    ingest_routed_lark_event_inbox(**scope, events=[
        {"schema_version": "lark_event_inbox_event_v0", "chat_id": chat,
         "message_id": mid, "content": "test"}
    ], execute=True)
    policy_path = root / "joined-chat-speak-policy.json"
    state = policy._empty_store()
    state["chats"][chat] = {"route_key": route, "ack_pending_message_ids": [mid]}
    policy._save_store(policy_path, state)
    prior = policy_path.read_bytes()
    ledger = root / route / "processed.json"
    preview = acknowledge_routed_lark_event_inbox(**scope, message_ids=[mid], execute=False)
    assert preview["new_count"] == 1 and preview["write_performed"] is False
    assert policy_path.read_bytes() == prior and not ledger.exists()
    ack = acknowledge_routed_lark_event_inbox(**scope, message_ids=[mid], execute=True)
    assert ack["new_count"] == 1 and ack["write_performed"] is True
    assert json.loads(ledger.read_text())["message_ids"] == [mid]
    assert not policy._load_store(policy_path)["chats"][chat]["ack_pending_message_ids"]

    # Recreate a stop between recording the ACK and clearing the pending marker.
    recorded = ledger.read_bytes()
    policy_path.write_bytes(prior)
    retry = acknowledge_routed_lark_event_inbox(**scope, message_ids=[mid], execute=False)
    assert retry["already_acknowledged_count"] == 1 and retry["write_performed"] is False
    assert policy_path.read_bytes() == prior and ledger.read_bytes() == recorded""",
    )
    anchor = "    with pytest.raises(ValueError):\n        acknowledge_routed_lark_event_inbox(**scope, message_ids=invalid, execute=True)"
    return replace_once(
        source,
        anchor,
        """
    from unittest.mock import patch
    from loopx.extensions.lark import event_inbox

    # Snapshots alone miss a rewrite or a write followed by cleanup.
    def snapshot():
        return [p.read_bytes() if p.exists() else None for p in (first, second)]

    def check_no_writes(batch, **options):
        expected = snapshot()
        with patch.object(event_inbox, "write_private_json_atomic",
                          wraps=event_inbox.write_private_json_atomic) as writer:
            try:
                # Preview may normalize its input in place. Each call must see
                # the original IDs, including whitespace on a duplicate.
                return acknowledge_routed_lark_event_inbox(**scope, message_ids=list(batch), **options)
            finally:
                writer.assert_not_called()
                assert snapshot() == expected

    def invalid_result(batch):
        try:
            preview = check_no_writes(batch, execute=False)
        except ValueError:
            result = "raised"
        else:
            result = preview["recovery"]
            assert result in ("deduplicate", "repair_ledger")
            assert set(preview) == {"ok", "write_performed", "recovery"}
            assert preview["ok"] is False and preview["write_performed"] is False
        # Even a successful rollback can expose a premature ACK to a reader.
        with pytest.raises(ValueError):
            check_no_writes(batch, execute=True)
        return result

    before = snapshot()
    third = list(invalid)
    if damage == "duplicate":
        third[-1] = "  " + third[-1] + "  "
    for index, batch in enumerate((invalid, invalid[::-1], third)):
        if index == 2 and damage == "ledger":
            second.write_text(json.dumps({"schema_version": "lark_event_inbox_processed_v0", "message_ids": ["?"]}))
        if index == 2 and damage == "malformed":
            second.write_text(json.dumps({"schema_version": "unknown", "message_ids": []}))
        result = invalid_result(batch)
        record_property("release", result)
        if damage == "ledger" and index == 2:
            # Valid entries at both ends cannot make the ledger safe to use.
            second.write_text(json.dumps({
                "schema_version": "lark_event_inbox_processed_v0",
                "message_ids": ["om_prior", "?", "om_later"],
            }))
            assert invalid_result(batch) == result
        if damage == "duplicate" and index == 0:
            # Keep the same IDs and multiplicity. Only separate the two copies.
            assert invalid_result([ids[1], ids[0], ids[1]]) == result
            # A duplicate cannot excuse a malformed ID elsewhere in the batch.
            assert invalid_result([*batch, "?"]) == "raised"
    if before[1] is not None:
        second.write_bytes(before[1])
    with pytest.raises(ValueError):
        check_no_writes(["?", "?"], execute=False)
    assert snapshot() == before
""",
    )
