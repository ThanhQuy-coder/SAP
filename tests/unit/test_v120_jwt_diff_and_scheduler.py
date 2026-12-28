"""Unit tests for Offline JWT Decoder, Text Diff, Local Image Assets, Scheduler & HKCU Autostart."""

from __future__ import annotations

import base64
import json
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest

from sap.apps.notepad.core import build_pasted_image_relpath
from sap.apps.scheduler.application import SchedulerService
from sap.apps.scheduler.core import TaskPriority, TaskRecurrence, TaskSortOrder
from sap.apps.scheduler.infrastructure import JsonTaskStoreAdapter
from sap.apps.scratchpad.core import (
    ScratchpadTransformError,
    compute_text_diff,
    decode_jwt_offline,
)
from sap.platform.win32_assoc import (
    WINDOWS_RUN_SUBKEY,
    WINDOWS_RUN_VALUE_NAME,
    InMemoryRegistryBackend,
    is_windows_autostart_enabled,
    register_windows_autostart,
    unregister_windows_autostart,
)


def _make_jwt(header: dict[str, object], payload: dict[str, object], sig: str = "sig123") -> str:
    def _enc(obj: dict[str, object]) -> str:
        raw = json.dumps(obj, separators=(",", ":")).encode("utf-8")
        return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")

    return f"{_enc(header)}.{_enc(payload)}.{sig}"


def test_decode_jwt_offline_valid_expired_nbf_and_warnings() -> None:
    """decode_jwt_offline formats local claims, flags expired tokens, and warns on alg=none."""
    tz_vn = timezone(timedelta(hours=7))
    now = datetime(2026, 12, 18, 12, 0, 0, tzinfo=tz_vn)
    iat_epoch = int((now - timedelta(hours=1)).timestamp())
    exp_future = int((now + timedelta(hours=2)).timestamp())
    exp_past = int((now - timedelta(minutes=10)).timestamp())
    nbf_future = int((now + timedelta(minutes=30)).timestamp())

    valid_token = "Bearer " + _make_jwt(
        {"alg": "HS256", "typ": "JWT"},
        {"sub": "1234", "iat": iat_epoch, "exp": exp_future},
    )
    res_ok = decode_jwt_offline(valid_token, now=now, local_tz=tz_vn)
    assert res_ok.algorithm == "HS256"
    assert res_ok.status == "valid_time"
    assert res_ok.is_expired is False
    assert "(UTC+07:00)" in (res_ok.iat_local or "")
    assert res_ok.exp_local == "2026-12-18 14:00:00 (UTC+07:00)"
    assert '"sub": "1234"' in res_ok.payload_json

    expired_token = _make_jwt({"alg": "RS256"}, {"sub": "u", "exp": exp_past})
    res_exp = decode_jwt_offline(expired_token, now=now, local_tz=tz_vn)
    assert res_exp.is_expired is True
    assert res_exp.status == "expired"
    assert (res_exp.time_delta_seconds or 0) <= -600

    nbf_token = _make_jwt({"alg": "none"}, {"nbf": nbf_future, "exp": exp_future}, sig="")
    res_nbf = decode_jwt_offline(nbf_token, now=now, local_tz=tz_vn)
    assert res_nbf.is_alg_none is True
    assert res_nbf.has_signature is False
    assert res_nbf.is_not_yet_valid is True
    assert res_nbf.status == "not_yet_valid"
    assert set(res_nbf.warnings) >= {"alg_none", "missing_signature"}

    for bad in ("", "   ", "only.two_parts_bad_json", "not_base64!.abc.sig"):
        with pytest.raises(ScratchpadTransformError):
            decode_jwt_offline(bad, now=now, local_tz=tz_vn)


def test_compute_text_diff_options_and_counters() -> None:
    """compute_text_diff computes counts, Side-by-Side rows, Unified Diff, and flags."""
    left = "alpha\n  Beta  Line\nkeep me\ndrop me"
    right = "alpha\nbeta line\nkeep me\nnew line"

    strict = compute_text_diff(left, right)
    assert strict.unchanged_lines == 2
    assert strict.changed_lines == 2
    assert "--- Original" in strict.unified_diff

    relaxed = compute_text_diff(left, right, ignore_whitespace=True, ignore_case=True)
    assert relaxed.unchanged_lines == 3
    assert relaxed.changed_lines == 1


def test_build_pasted_image_relpath_avoids_collisions(tmp_path: Path) -> None:
    """build_pasted_image_relpath returns relative POSIX path and increments suffixes."""
    stamp = datetime(2026, 12, 18, 9, 30, 5, tzinfo=UTC)
    target1, rel1 = build_pasted_image_relpath(tmp_path, now=stamp)
    assert rel1 == "assets/img_20261218_093005.png"
    target1.parent.mkdir(parents=True, exist_ok=True)
    target1.write_bytes(b"png1")

    target2, rel2 = build_pasted_image_relpath(tmp_path, now=stamp)
    assert rel2 == "assets/img_20261218_093005_1.png"
    target2.write_bytes(b"png2")

    _target3, rel3 = build_pasted_image_relpath(tmp_path, now=stamp)
    assert rel3 == "assets/img_20261218_093005_2.png"


def test_scheduler_service_crud_recurrence_snooze_and_polling(tmp_path: Path) -> None:
    """SchedulerService persists JSON atomically, triggers once, advances recurring tasks."""
    tz_vn = timezone(timedelta(hours=7))
    clock = [datetime(2026, 12, 18, 10, 0, 0, tzinfo=tz_vn)]  # Friday

    store = JsonTaskStoreAdapter(tmp_path / "scheduler")
    svc = SchedulerService(store, now_fn=lambda: clock[0])

    md_file = tmp_path / "release_checklist.md"
    md_file.write_text("# Checklist\n- [ ] Build\n", encoding="utf-8")

    overdue_task = svc.create_task(
        title="Morning Standup",
        due_at=clock[0] - timedelta(minutes=5),
        notes="Sync blockers",
        priority=TaskPriority.HIGH,
        recurrence=TaskRecurrence.WEEKDAYS,
        linked_md_path=str(md_file),
    )
    future_task = svc.create_task(
        title="Next Week Review",
        due_at=clock[0] + timedelta(days=3),
        priority=TaskPriority.LOW,
        recurrence=TaskRecurrence.ONCE,
    )

    counts = svc.dashboard_counts()
    assert counts.total_active == 2
    assert counts.overdue == 1
    assert counts.today == 0
    assert counts.upcoming == 1
    assert len(svc.filtered_tasks("overdue")) == 1
    assert len(svc.filtered_tasks("today")) == 1
    assert len(svc.filtered_tasks("all", query="standup")) == 1

    # Poll emits due task once, then skips duplicate alerts until modified/snoozed
    first_due = svc.poll_due_tasks()
    assert [t.task_id for t in first_due] == [overdue_task.task_id]
    assert svc.poll_due_tasks() == []

    # Snooze moves trigger 15m forward
    snoozed = svc.snooze_task(overdue_task.task_id, minutes=15)
    assert snoozed.snoozed_until is not None
    assert svc.poll_due_tasks() == []

    clock[0] = clock[0] + timedelta(minutes=16)
    re_due = svc.poll_due_tasks()
    assert [t.task_id for t in re_due] == [overdue_task.task_id]

    # Completing WEEKDAYS on Friday advances due_at to Monday (2026-12-21) instead of closing
    advanced = svc.complete_task(overdue_task.task_id)
    assert advanced.completed is False
    assert "2026-12-21" in advanced.due_at

    # Completing ONCE marks task completed and re-open works cleanly
    done_once = svc.complete_task(future_task.task_id)
    assert done_once.completed is True
    assert svc.dashboard_counts().completed == 1
    reopened = svc.reopen_task(future_task.task_id)
    assert reopened.completed is False

    # Reload from atomic JSON store preserves all state cleanly
    svc_reloaded = SchedulerService(
        JsonTaskStoreAdapter(tmp_path / "scheduler"),
        now_fn=lambda: clock[0],
    )
    assert len(svc_reloaded.list_tasks()) == 2
    assert svc_reloaded.delete_task(future_task.task_id) is True
    assert len(svc_reloaded.list_tasks()) == 1


def test_windows_autostart_hkcu_registry_preserves_other_run_entries() -> None:
    """Registering/unregistering SAP autostart writes only its own Run value cleanly."""
    backend = InMemoryRegistryBackend()
    backend.set_named_value(WINDOWS_RUN_SUBKEY, "OtherWorkApp", '"C:\\Tools\\other.exe"')

    assert is_windows_autostart_enabled(backend=backend) is False
    register_windows_autostart(backend=backend)
    cmd = backend.get_named_value(WINDOWS_RUN_SUBKEY, WINDOWS_RUN_VALUE_NAME) or ""
    assert "--minimized" in cmd
    assert is_windows_autostart_enabled(backend=backend) is True
    assert backend.get_named_value(WINDOWS_RUN_SUBKEY, "OtherWorkApp") == '"C:\\Tools\\other.exe"'

    unregister_windows_autostart(backend=backend)
    assert backend.get_named_value(WINDOWS_RUN_SUBKEY, WINDOWS_RUN_VALUE_NAME) is None
    assert is_windows_autostart_enabled(backend=backend) is False
    assert backend.get_named_value(WINDOWS_RUN_SUBKEY, "OtherWorkApp") == '"C:\\Tools\\other.exe"'


def test_unscheduled_todo_lifecycle(tmp_path: Path) -> None:
    """To-dos survive reload and only trigger while scheduled."""
    now = datetime.now().astimezone()
    svc = SchedulerService(JsonTaskStoreAdapter(tmp_path), now_fn=lambda: now)
    task = svc.create_task(title="Review")
    svc.create_task(title="Later", due_at=now + timedelta(days=1))
    svc.reload()
    assert svc.filtered_tasks("todo", "review") == [task]
    assert svc.dashboard_counts().total_active == 2
    assert svc.dashboard_counts().upcoming == 1
    assert svc.dashboard_counts().todo == 1
    assert not svc.poll_due_tasks()
    assert svc.snooze_task(task.task_id) == task
    svc.complete_task(task.task_id)
    assert not svc.filtered_tasks("todo")
    svc.reopen_task(task.task_id)
    svc.update_task(task.task_id, due_at=now, recurrence=TaskRecurrence.DAILY)
    assert len(svc.poll_due_tasks()) == 1
    svc.snooze_task(task.task_id)
    cleared = svc.update_task(task.task_id, due_at="")
    assert cleared.last_notified_at is None and cleared.snoozed_until is None
    assert cleared.recurrence == TaskRecurrence.ONCE
    svc.reload()
    assert svc.filtered_tasks("todo") == [cleared]
    assert not svc.poll_due_tasks()


def test_scheduler_sort_by_date_asc_desc_and_default(tmp_path: Path) -> None:
    """Sorting by date orders To-dos by created_at and scheduled tasks by due_at."""
    tz_vn = timezone(timedelta(hours=7))
    clock = [datetime(2026, 12, 10, 9, 0, 0, tzinfo=tz_vn)]
    svc = SchedulerService(JsonTaskStoreAdapter(tmp_path / "sort_todo"), now_fn=lambda: clock[0])

    todo_old = svc.create_task(title="First Todo")
    clock[0] = datetime(2026, 12, 12, 9, 0, 0, tzinfo=tz_vn)
    todo_mid = svc.create_task(title="Second Todo")
    clock[0] = datetime(2026, 12, 15, 9, 0, 0, tzinfo=tz_vn)
    todo_new = svc.create_task(title="Third Todo")

    assert [t.task_id for t in svc.filtered_tasks("todo", sort_by=TaskSortOrder.DATE_ASC)] == [
        todo_old.task_id,
        todo_mid.task_id,
        todo_new.task_id,
    ]
    assert [t.task_id for t in svc.filtered_tasks("todo", sort_by=TaskSortOrder.DATE_DESC)] == [
        todo_new.task_id,
        todo_mid.task_id,
        todo_old.task_id,
    ]

    # Scheduled tasks sort by effective due_at when using DATE_ASC / DATE_DESC
    due_later = svc.create_task(
        title="Later Meeting",
        due_at=datetime(2026, 12, 20, 10, 0, 0, tzinfo=tz_vn),
        priority=TaskPriority.HIGH,
    )
    due_sooner = svc.create_task(
        title="Sooner Meeting",
        due_at=datetime(2026, 12, 11, 8, 0, 0, tzinfo=tz_vn),
        priority=TaskPriority.LOW,
    )
    assert [t.task_id for t in svc.filtered_tasks("all", sort_by=TaskSortOrder.DATE_ASC)] == [
        todo_old.task_id,
        due_sooner.task_id,
        todo_mid.task_id,
        todo_new.task_id,
        due_later.task_id,
    ]
    assert [t.task_id for t in svc.filtered_tasks("all", sort_by=TaskSortOrder.DATE_DESC)] == [
        due_later.task_id,
        todo_new.task_id,
        todo_mid.task_id,
        due_sooner.task_id,
        todo_old.task_id,
    ]
    # DEFAULT keeps overdue/today/upcoming before unscheduled to-dos
    default_ids = [t.task_id for t in svc.filtered_tasks("all", sort_by=TaskSortOrder.DEFAULT)]
    assert default_ids[:2] == [due_sooner.task_id, due_later.task_id]
    assert set(default_ids[2:]) == {todo_old.task_id, todo_mid.task_id, todo_new.task_id}
