import json
import os
import secrets
from datetime import datetime
from hmac import compare_digest
from pathlib import Path

import click
from flask import Flask, abort, redirect, render_template, request, url_for

from .store import EVENTS, LANES, STATUSES, TIJUANA, Conflict, Store


def create_app(database=None, *, clock=None):
    app = Flask(__name__)
    app.config.update(
        STORE=Store(database or os.environ.get("NETWORKING_DB", ".local/networking.sqlite3"), clock=clock),
        TRUSTED_HOSTS=["127.0.0.1", "localhost", "[::1]"],
        MAX_CONTENT_LENGTH=32_768,
    )
    store = app.config["STORE"]
    token = secrets.token_urlsafe(32)

    @app.context_processor
    def labels():
        return dict(statuses=STATUSES, lanes=LANES, event_labels=EVENTS, token=token)

    @app.template_filter("local_time")
    def local_time(value):
        return datetime.fromisoformat(value).astimezone(TIJUANA).strftime("%d/%m/%Y · %H:%M")

    @app.before_request
    def verify_post():
        if request.method == "POST" and not compare_digest(
            request.form.get("token", "").encode(), token.encode()
        ):
            abort(403, "Vuelve a abrir la ficha y repite la acción.")

    @app.after_request
    def private_pages(response):
        response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'"
        )
        return response

    @app.get("/")
    def board():
        status = request.args.get("status", "")
        company = request.args.get("company", "")
        query = request.args.get("q", "")[:200]
        all_contacts = store.contacts()
        return render_template(
            "board.html",
            contacts=store.contacts(status, company, query),
            companies=sorted({row["company"] for row in all_contacts}),
            status=status, company=company, query=query,
            sent=store.sent_counts(),
            form={}, error="",
        )

    @app.get("/search")
    def search():
        return render_template("search.html")

    @app.post("/contacts")
    def add_contact():
        contact_id = store.add(request.form)
        return redirect(url_for("contact", contact_id=contact_id), code=303)

    @app.get("/contacts/<int:contact_id>")
    def contact(contact_id):
        profile, events = store.detail(contact_id)
        return render_template(
            "contact.html", profile=profile, events=events, form=profile,
            followed_up=any(event["kind"] == "followup" for event in events),
        )

    @app.post("/contacts/<int:contact_id>/edit")
    def edit_contact(contact_id):
        store.edit(contact_id, read_version(), request.form)
        return redirect(url_for("contact", contact_id=contact_id), code=303)

    @app.post("/contacts/<int:contact_id>/event")
    def record_event(contact_id):
        store.record(contact_id, read_version(), request.form.get("action", ""), request.form.get("text", ""))
        return redirect(url_for("contact", contact_id=contact_id), code=303)

    def read_version():
        try:
            version = int(request.form["version"])
        except (KeyError, ValueError) as exc:
            raise ValueError("Vuelve a abrir la ficha antes de continuar.") from exc
        return version

    def return_url():
        args = request.view_args or {}
        if "contact_id" in args:
            return url_for("contact", contact_id=args["contact_id"])
        return url_for("board")

    @app.errorhandler(ValueError)
    def invalid(error):
        if request.endpoint == "add_contact":
            return render_template(
                "board.html", contacts=store.contacts(), companies=[], sent=store.sent_counts(),
                form=request.form, error=str(error),
            ), 400
        if request.endpoint == "edit_contact":
            profile, events = store.detail(request.view_args["contact_id"])
            return render_template(
                "contact.html", profile=profile, events=events, form=request.form, error=str(error),
                followed_up=any(event["kind"] == "followup" for event in events),
            ), 400
        if request.endpoint == "record_event":
            profile, events = store.detail(request.view_args["contact_id"])
            return render_template(
                "contact.html", profile=profile, events=events, form=profile, event_error=str(error),
                action_data=request.form, followed_up=any(event["kind"] == "followup" for event in events),
            ), 400
        return render_template("error.html", error=str(error), back=return_url()), 400

    @app.errorhandler(Conflict)
    def conflict(error):
        return render_template("error.html", error=str(error), back=return_url()), 409

    @app.errorhandler(LookupError)
    def missing(error):
        return render_template("error.html", error=str(error), back=url_for("board")), 404

    @app.cli.command("import-batch")
    @click.argument("file", type=click.Path(exists=True, dir_okay=False, path_type=Path))
    @click.option("--ready", is_flag=True, help="Marca perfiles nuevos como listos tras revisar las fuentes.")
    def import_batch(file, ready):
        """Carga un lote JSON local. Conserva fichas e historial existentes."""
        try:
            records = json.loads(file.read_text(encoding="utf-8"))
            created, duplicates = store.import_batch(records, ready=ready)
        except (ValueError, OSError) as exc:
            raise click.ClickException(str(exc)) from exc
        click.echo(f"Agregados: {created}. Duplicados: {duplicates}.")

    return app
