import os
import re
import sqlite3
from contextlib import closing, contextmanager
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit
from zoneinfo import ZoneInfo


LANES = {
    "tec_tijuana": "Tec y Tijuana / Baja California",
    "tec_mexico": "Tec y trayectoria en México",
    "tec": "Tec",
    "tijuana": "Tijuana / Baja California",
    "mexico": "Otra trayectoria en México",
}
STATUSES = {
    "review": "Por revisar",
    "ready": "Lista",
    "sent": "Invitación enviada",
    "accepted": "Conexión aceptada",
    "replied": "Respondió",
    "skipped": "Descartada",
}
EVENTS = {
    "added": "Perfil agregado",
    "edited": "Ficha o borrador actualizado",
    "ready": "Marcada como lista",
    "sent": "Invitación enviada",
    "accepted": "Conexión aceptada",
    "existing_sent": "Invitación previa registrada",
    "existing_accepted": "Conexión previa registrada",
    "followup": "Seguimiento enviado",
    "replied": "Respuesta registrada",
    "skipped": "Perfil descartado",
    "reopen": "Perfil devuelto a revisión",
}
TRANSITIONS = {
    "ready": ({"review"}, "ready"),
    "sent": ({"ready"}, "sent"),
    "accepted": ({"sent"}, "accepted"),
    "existing_sent": ({"review", "ready"}, "sent"),
    "existing_accepted": ({"review", "ready"}, "accepted"),
    "followup": ({"accepted", "replied"}, None),
    "replied": ({"accepted"}, "replied"),
    "skipped": ({"review", "ready"}, "skipped"),
    "reopen": ({"ready", "skipped"}, "review"),
}
LIMITS = {
    "name": 120, "company": 120, "role": 160, "location": 140,
    "source_url": 2000, "checked_on": 10, "evidence": 2000,
    "note": 200, "followup": 1500,
}
REQUIRED = {"name", "company", "role", "location"}
TIJUANA = ZoneInfo("America/Tijuana")
SCHEMA = """
    CREATE TABLE IF NOT EXISTS contacts (
        id INTEGER PRIMARY KEY,
        profile_url TEXT NOT NULL UNIQUE,
        name TEXT NOT NULL,
        company TEXT NOT NULL,
        role TEXT NOT NULL,
        location TEXT NOT NULL,
        lane TEXT NOT NULL,
        source_url TEXT NOT NULL,
        checked_on TEXT NOT NULL,
        evidence TEXT NOT NULL,
        note TEXT NOT NULL,
        followup TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'review',
        version INTEGER NOT NULL DEFAULT 1
    );
    CREATE TABLE IF NOT EXISTS profile_aliases (
        profile_url TEXT PRIMARY KEY,
        contact_id INTEGER NOT NULL REFERENCES contacts(id)
    );
    CREATE TABLE IF NOT EXISTS events (
        id INTEGER PRIMARY KEY,
        contact_id INTEGER NOT NULL REFERENCES contacts(id),
        kind TEXT NOT NULL,
        occurred_at TEXT NOT NULL,
        body TEXT NOT NULL DEFAULT ''
    );
    CREATE INDEX IF NOT EXISTS events_contact ON events(contact_id, id);
    CREATE INDEX IF NOT EXISTS events_kind_time ON events(kind, occurred_at);
"""


class Conflict(Exception):
    pass


def profile_url(value):
    url = urlsplit(value.strip())
    host = url.hostname or ""
    if (
        url.scheme not in {"http", "https"}
        or not (host == "linkedin.com" or host.endswith(".linkedin.com"))
        or url.netloc.lower() != host
    ):
        raise ValueError("Usa una URL de perfil de LinkedIn.")
    match = re.fullmatch(r"/in/([^/]+)(?:/[a-z]{2}(?:-[a-z]{2})?)?/?", url.path, re.I)
    if not match:
        raise ValueError("Usa una URL de perfil de LinkedIn con /in/.")
    slug = unquote(match[1]).lower()
    if not slug or any(not (char.isalnum() or char in "-_") for char in slug):
        raise ValueError("El enlace de LinkedIn contiene un identificador inválido.")
    return "https://www.linkedin.com/in/" + quote(slug)


def note_length(text):
    return len(text.encode("utf-16-le")) // 2


def checked_fields(fields, today):
    values = {}
    for key, maximum in LIMITS.items():
        value = fields.get(key, "")
        if not isinstance(value, str):
            raise ValueError(f"El campo {key} debe ser texto.")
        value = value.strip()
        length = note_length(value) if key == "note" else len(value)
        if length > maximum:
            raise ValueError(f"El campo {key} admite hasta {maximum} caracteres.")
        if key in REQUIRED and not value:
            raise ValueError(f"Falta el campo {key}.")
        values[key] = value

    lane = fields.get("lane", "")
    if not isinstance(lane, str) or lane not in LANES:
        raise ValueError("Selecciona el vínculo con México.")
    if values["source_url"]:
        url = urlsplit(values["source_url"])
        if url.scheme != "https" or not url.hostname or url.username or url.password:
            raise ValueError("La fuente debe ser un enlace HTTPS público.")
    if values["checked_on"]:
        try:
            checked = date.fromisoformat(values["checked_on"])
        except ValueError as exc:
            raise ValueError("Indica la fecha de revisión en formato AAAA-MM-DD.") from exc
        if checked > today:
            raise ValueError("La fecha de revisión debe ser de hoy o anterior.")
        values["checked_on"] = checked.isoformat()
    return dict(values, lane=lane)


def ensure_ready(contact):
    if not all(contact[key] for key in ("source_url", "checked_on", "evidence", "note", "followup")):
        raise ValueError("Para marcar el perfil como listo, guarda la fuente, fecha, evidencia, nota y seguimiento.")


class Store:
    def __init__(self, path, *, clock=None):
        self.path = Path(path)
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        os.close(os.open(self.path, os.O_CREAT | os.O_WRONLY, 0o600))
        with self.connect() as db:
            db.executescript(SCHEMA)

    @contextmanager
    def connect(self, *, write=False):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            if write:
                db.execute("BEGIN IMMEDIATE")
            yield db

    def today(self):
        return self.clock().astimezone(TIJUANA).date()

    def _log(self, db, contact_id, kind, body=""):
        stamp = self.clock().astimezone(timezone.utc).isoformat(timespec="seconds")
        db.execute(
            "INSERT INTO events (contact_id, kind, occurred_at, body) VALUES (?, ?, ?, ?)",
            (contact_id, kind, stamp, body),
        )

    def _insert(self, db, fields):
        raw_url = fields.get("profile_url")
        if not isinstance(raw_url, str):
            raise ValueError("Falta el enlace de LinkedIn.")
        canonical = profile_url(raw_url)
        if db.execute('SELECT 1 FROM profile_aliases WHERE profile_url = ?', (canonical,)).fetchone():
            return None
        values = checked_fields(fields, self.today())
        columns = ", ".join(values)
        placeholders = ", ".join("?" for _ in values)
        row = db.execute(
            f"INSERT INTO contacts (profile_url, {columns}) VALUES (?, {placeholders}) "
            "ON CONFLICT(profile_url) DO NOTHING RETURNING id",
            (canonical, *values.values()),
        ).fetchone()
        if row is not None:
            self._log(db, row["id"], "added")
            return row["id"]
        return None

    def add(self, fields):
        with self.connect(write=True) as db:
            contact_id = self._insert(db, fields)
            if contact_id is None:
                raise Conflict("Ese perfil ya está en la cola. Busca su ficha para ver el historial.")
            return contact_id

    def import_batch(self, records, *, ready=False):
        if not isinstance(records, list) or any(not isinstance(row, dict) for row in records):
            raise ValueError("El lote debe ser una lista JSON de perfiles.")
        with self.connect(write=True) as db:
            created = 0
            for fields in records:
                contact_id = self._insert(db, fields)
                if contact_id is None:
                    continue
                created += 1
                if ready:
                    ensure_ready(self._contact(db, contact_id))
                    db.execute(
                        "UPDATE contacts SET status = 'ready', version = 2 WHERE id = ?",
                        (contact_id,),
                    )
                    self._log(db, contact_id, "ready")
            return created, len(records) - created

    def _contact(self, db, contact_id, version=None):
        contact = db.execute("SELECT * FROM contacts WHERE id = ?", (contact_id,)).fetchone()
        if contact is None:
            raise LookupError("No existe ese perfil.")
        if version is not None and contact["version"] != version:
            raise Conflict("Otra acción cambió esta ficha. Abre el perfil de nuevo y revisa el historial.")
        return contact

    def edit(self, contact_id, version, fields):
        values = checked_fields(fields, self.today())
        with self.connect(write=True) as db:
            contact = self._contact(db, contact_id, version)
            if contact["status"] == "ready":
                ensure_ready(values)
            old_url = contact["profile_url"]
            new_url = profile_url(fields.get("profile_url", old_url))
            if new_url != old_url:
                self._remember_old_url(db, contact_id, old_url, new_url)
                values["profile_url"] = new_url
            if all(contact[key] == value for key, value in values.items()):
                return
            assignments = ", ".join(f"{key} = ?" for key in values)
            db.execute(
                f"UPDATE contacts SET {assignments}, version = version + 1 WHERE id = ?",
                (*values.values(), contact_id),
            )
            self._log(db, contact_id, "edited")

    def _remember_old_url(self, db, contact_id, old_url, new_url):
        other = db.execute(
            "SELECT id AS contact_id FROM contacts WHERE profile_url = ? "
            "UNION SELECT contact_id FROM profile_aliases WHERE profile_url = ?",
            (new_url, new_url),
        ).fetchall()
        if any(row["contact_id"] != contact_id for row in other):
            raise Conflict("El enlace ya pertenece a otra ficha. Revisa su historial antes de invitar.")
        db.execute(
            "INSERT OR IGNORE INTO profile_aliases (profile_url, contact_id) VALUES (?, ?)",
            (old_url, contact_id),
        )

    def record(self, contact_id, version, action, body=""):
        if action not in TRANSITIONS:
            raise ValueError("Selecciona una acción válida.")
        maximum = 200 if action in {"sent", "existing_sent"} else 2000
        if note_length(body) > maximum:
            raise ValueError(f"El texto admite hasta {maximum} caracteres.")
        if action in {"followup", "replied"} and not body.strip():
            raise ValueError("Escribe el mensaje o una nota sobre la respuesta.")
        if action not in {"sent", "existing_sent", "followup", "replied", "skipped"}:
            body = ""

        with self.connect(write=True) as db:
            contact = self._contact(db, contact_id, version)
            allowed, target = TRANSITIONS[action]
            if contact["status"] not in allowed:
                raise Conflict("La acción no corresponde al estado actual del perfil.")
            if action == "ready":
                ensure_ready(contact)
            if action == "followup" and db.execute(
                "SELECT 1 FROM events WHERE kind = 'followup' AND contact_id = ?", (contact_id,)
            ).fetchone():
                raise Conflict("Ya registraste el primer mensaje de seguimiento.")
            db.execute(
                "UPDATE contacts SET status = ?, version = version + 1 WHERE id = ?",
                (target or contact["status"], contact_id),
            )
            self._log(db, contact_id, action, body)

    def detail(self, contact_id):
        with self.connect() as db:
            contact = self._contact(db, contact_id)
            rows = db.execute(
                "SELECT * FROM events WHERE contact_id = ? ORDER BY id DESC", (contact_id,)
            ).fetchall()
            return contact, rows

    def contacts(self, status="", company="", query=""):
        with self.connect() as db:
            rows = db.execute("SELECT * FROM contacts ORDER BY id DESC").fetchall()
        query = query.casefold()
        lane_order = {lane: index for index, lane in enumerate(LANES)}
        visible = [
            row for row in rows
            if (not status or row["status"] == status)
            and (not company or row["company"] == company)
            and query in " ".join(row[key] for key in ("name", "company", "role", "location")).casefold()
        ]
        return sorted(
            visible,
            key=lambda row: (row["status"] not in {"ready", "review"}, lane_order[row["lane"]], row["status"] != "ready"),
        )

    def sent_counts(self):
        today = self.today()
        monday = today - timedelta(days=today.weekday())
        starts = [
            datetime.combine(day, time(), tzinfo=TIJUANA).astimezone(timezone.utc).isoformat(timespec="seconds")
            for day in (today, monday)
        ]
        with self.connect() as db:
            row = db.execute(
                "SELECT COUNT(*) FILTER (WHERE occurred_at >= ?), COUNT(*) FROM events "
                "WHERE kind = 'sent' AND occurred_at >= ?", starts
            ).fetchone()
            return tuple(row)
