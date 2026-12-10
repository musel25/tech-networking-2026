import re
from datetime import datetime, timezone

import pytest

from networking.app import create_app
from networking.store import Store


PROFILE = {
    "profile_url": "https://mx.linkedin.com/in/alex-demo/es?trk=test",
    "name": "Alex Prueba",
    "company": "Amazon",
    "role": "Software Engineer",
    "location": "Seattle, WA",
    "lane": "tec_mexico",
    "source_url": "https://example.org/alex",
    "checked_on": "2026-12-03",
    "evidence": "Estudió en el Tec antes de trabajar en Seattle.",
    "note": "Hola, Alex. También estudié en el Tec. Me gustaría conocer tu experiencia.",
    "followup": "¿Qué te ayudó a conseguir tu primer puesto en EE. UU.?",
}


@pytest.fixture
def app(tmp_path):
    return create_app(
        tmp_path / "queue.sqlite3",
        clock=lambda: datetime(2026, 12, 3, 16, tzinfo=timezone.utc),
    )


def post(client, path, fields, *, from_path="/"):
    page = client.get(from_path)
    token = re.search(rb'name="token" value="([^"]+)"', page.data)[1].decode()
    return client.post(path, data={**fields, "token": token})


def add(client):
    response = post(client, "/contacts", PROFILE)
    assert response.status_code == 303
    return response.location


def test_board_and_profile_are_private_local_views(app):
    client = app.test_client()
    location = add(client)
    page = client.get(location)
    assert b"https://www.linkedin.com/in/alex-demo" in page.data
    assert b"Copiar nota" in page.data
    assert page.headers["Cache-Control"] == "no-store"
    assert client.get("/", headers={"Host": "example.com"}).status_code == 400
    assert client.post("/contacts", data=PROFILE).status_code == 403


def test_batch_is_atomic_and_keeps_existing_contact(app):
    store = app.config["STORE"]
    assert store.import_batch([PROFILE]) == (1, 0)
    assert store.import_batch([{**PROFILE, "profile_url": "https://linkedin.com/in/ALEX-DEMO", "note": "Otro"}]) == (0, 1)
    with pytest.raises(ValueError):
        store.import_batch([{**PROFILE, "profile_url": "https://linkedin.com/in/another"}, {**PROFILE, "profile_url": "https://linkedin.com.evil.test/in/demo"}])
    contacts = store.contacts()
    assert len(contacts) == 1
    assert contacts[0]["note"] == PROFILE["note"]


def test_ready_and_manual_send_record_exact_note_once(app):
    client = app.test_client()
    path = add(client)
    assert post(client, path + "/event", {"action": "sent", "version": 1}, from_path=path).status_code == 409
    assert post(client, path + "/event", {"action": "ready", "version": 1}, from_path=path).status_code == 303
    fields = {"action": "sent", "version": 2, "text": "  Nota efectivamente enviada.  "}
    assert post(client, path + "/event", fields, from_path=path).status_code == 303
    assert post(client, path + "/event", fields, from_path=path).status_code == 409
    store = app.config["STORE"]
    assert store.contacts("sent")[0]["status"] == "sent"
    _, events = store.detail(1)
    assert [(event["kind"], event["body"]) for event in events][:1] == [("sent", fields["text"])]
    assert store.sent_counts() == (1, 1)


def test_external_connection_does_not_count_as_current_invitation(app):
    client = app.test_client()
    path = add(client)
    assert post(client, path + "/event", {"action": "existing_accepted", "version": 1}, from_path=path).status_code == 303
    assert post(client, path + "/event", {"action": "followup", "version": 2, "text": PROFILE["followup"]}, from_path=path).status_code == 303
    assert post(client, path + "/event", {"action": "followup", "version": 3, "text": PROFILE["followup"]}, from_path=path).status_code == 409
    assert post(client, path + "/event", {"action": "replied", "version": 3, "text": "Comentó que aplicó al programa de recién graduados."}, from_path=path).status_code == 303
    store = app.config["STORE"]
    assert store.contacts("replied")[0]["status"] == "replied"
    assert store.sent_counts() == (0, 0)


def test_invalid_edits_preserve_saved_data_and_html_is_escaped(app):
    client = app.test_client()
    path = add(client)
    fields = {**PROFILE, "version": 1, "evidence": "<script>demo</script>", "note": "x" * 201}
    rejected = post(client, path + "/edit", fields, from_path=path)
    assert rejected.status_code == 400
    assert app.config["STORE"].detail(1)[0]["note"] == PROFILE["note"]
    fields["note"] = PROFILE["note"]
    assert post(client, path + "/edit", fields, from_path=path).status_code == 303
    assert post(client, path + "/edit", fields, from_path=path).status_code == 409
    assert b"&lt;script&gt;demo&lt;/script&gt;" in client.get(path).data


def test_queue_filters_by_status_company_and_name(app):
    client = app.test_client()
    add(client)
    assert b"Alex Prueba" in client.get("/?status=review&company=Amazon&q=alex").data
    assert b"Alex Prueba" not in client.get("/?status=ready").data
    assert b"Alex Prueba" not in client.get("/?company=Google").data


def test_tijuana_day_and_week_reconcile_midnight(tmp_path):
    instant = datetime(2026, 12, 7, 7, 55, tzinfo=timezone.utc)  # Sunday in Tijuana
    store = Store(tmp_path / "test.sqlite3", clock=lambda: instant)
    store.import_batch([PROFILE])
    store.record(1, 1, "ready")
    store.record(1, 2, "sent")
    assert store.sent_counts() == (1, 1)
    instant = datetime(2026, 12, 7, 8, 5, tzinfo=timezone.utc)  # Monday in Tijuana
    assert store.sent_counts() == (0, 0)


def test_vetted_batch_is_atomic_and_does_not_reopen_existing_profiles(app):
    store = app.config["STORE"]
    second = {**PROFILE, "profile_url": "https://www.linkedin.com/in/second-demo"}
    with pytest.raises(ValueError):
        store.import_batch([PROFILE, {**second, "source_url": ""}], ready=True)
    assert store.contacts() == []
    assert store.import_batch([PROFILE], ready=True) == (1, 0)
    assert store.contacts("ready")[0]["id"] == 1
    store.record(1, 2, "sent")
    assert store.import_batch([PROFILE, second], ready=True) == (1, 1)
    assert [row["id"] for row in store.contacts("ready")] == [2]
    assert store.sent_counts() == (1, 1)


def test_corrected_profile_url_preserves_history_and_blocks_old_alias(app):
    store = app.config["STORE"]
    store.import_batch([PROFILE], ready=True)
    store.record(1, 2, "sent", "La nota enviada.")
    corrected = {**PROFILE, "profile_url": "https://www.linkedin.com/in/corrected-demo"}
    store.edit(1, 3, corrected)
    assert store.import_batch([PROFILE, corrected], ready=True) == (0, 2)
    contact, events = store.detail(1)
    assert contact["profile_url"] == corrected["profile_url"]
    assert contact["status"] == "sent"
    assert any(event["body"] == "La nota enviada." for event in events)
    other = {**PROFILE, "profile_url": "https://www.linkedin.com/in/other-demo"}
    store.import_batch([other])
    client = app.test_client()
    assert post(client, "/contacts/2/edit", {**PROFILE, "version": 1}, from_path="/contacts/2").status_code == 409


def test_reply_before_followup_keeps_followup_available(app):
    client = app.test_client()
    path = add(client)
    assert post(client, path + "/event", {"action": "existing_accepted", "version": 1}, from_path=path).status_code == 303
    assert post(client, path + "/event", {"action": "replied", "version": 2, "text": "Me preguntó por mis intereses."}, from_path=path).status_code == 303
    assert b"Ya envi" in client.get(path).data
    fields = {"action": "followup", "version": 3, "text": PROFILE["followup"]}
    assert post(client, path + "/event", fields, from_path=path).status_code == 303
    assert post(client, path + "/event", {**fields, "version": 4}, from_path=path).status_code == 409
    assert app.config["STORE"].contacts("replied")[0]["id"] == 1


def test_batch_rejects_non_string_lane_with_an_actionable_error(app):
    store = app.config["STORE"]
    with pytest.raises(ValueError, match="vínculo"):
        store.import_batch([{**PROFILE, "lane": []}])
    assert store.contacts() == []
