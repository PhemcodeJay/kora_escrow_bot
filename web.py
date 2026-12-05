"""Flask dashboard for deal coordination; it never signs or transfers funds."""
from __future__ import annotations

import asyncio
import hashlib
import os
import re
import secrets
from collections.abc import Callable
from decimal import Decimal, InvalidOperation
from typing import Any
from urllib.parse import urlsplit
import smtplib

from flask import (
    Flask,
    abort,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_wtf.csrf import CSRFProtect
from werkzeug.security import check_password_hash, generate_password_hash

from services.email import send_verification_email

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_MAX_USDT = Decimal(1000000000000)
_csrf = CSRFProtect()


def create_web_app(
    database_provider: Callable[[], Any],
    loop_provider: Callable[[], asyncio.AbstractEventLoop | None],
    *,
    secret_key: str | None = None,
    secure_cookie: bool | None = None,
) -> Flask:
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=secret_key if secret_key is not None else os.getenv("SESSION_SECRET", ""),
        WTF_CSRF_TIME_LIMIT=3600,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=(
            secure_cookie
            if secure_cookie is not None
            else os.getenv("APP_ENV", "development").lower() == "production"
        ),
        MAX_CONTENT_LENGTH=64 * 1024,
    )
    if not isinstance(app.config["SECRET_KEY"], str) or len(app.config["SECRET_KEY"]) < 32:
        raise RuntimeError("SESSION_SECRET must contain at least 32 characters.")
    _csrf.init_app(app)

    @app.template_filter("usdt")
    def format_usdt(value: Any) -> str:
        return format(Decimal(value).normalize(), "f")

    def db_call(method: str, *args: Any) -> Any:
        database = database_provider()
        loop = loop_provider()
        if database is None or loop is None or loop.is_closed():
            raise RuntimeError("The dashboard database is not available.")
        coroutine = getattr(database, method)(*args)
        return asyncio.run_coroutine_threadsafe(coroutine, loop).result(timeout=30)

    @app.before_request
    def load_user() -> None:
        g.user = None
        user_id = session.get("user_id")
        if isinstance(user_id, int):
            g.user = db_call("get_web_user", user_id)
            if g.user is None or g.user["email_verified_at"] is None:
                session.clear()
                g.user = None

    def build_verification_url(token: str) -> str:
        path = url_for("verify_email", token=token)
        public_base = (
            os.getenv("WEB_BASE_URL", "").strip()
            or os.getenv("RENDER_EXTERNAL_URL", "").strip()
        )
        if not public_base:
            if os.getenv("APP_ENV", "development").strip().lower() == "production":
                raise RuntimeError("WEB_BASE_URL must be configured for production email.")
            return url_for("verify_email", token=token, _external=True)
        parsed = urlsplit(public_base)
        if (
            parsed.scheme != "https"
            or not parsed.netloc
            or parsed.path not in ("", "/")
            or parsed.query
            or parsed.fragment
            or parsed.username
            or parsed.password
        ):
            raise RuntimeError("WEB_BASE_URL must be an HTTPS origin without path or credentials.")
        return public_base.rstrip("/") + path

    def send_verification(user_id: int, email: str) -> bool:
        token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        if not db_call("create_email_verification_token", user_id, token_hash):
            return False
        try:
            send_verification_email(email, build_verification_url(token))
        except (OSError, smtplib.SMTPException, RuntimeError):
            app.logger.exception("Could not send account verification email for user %s", user_id)
            return False
        return True

    @app.after_request
    def set_security_headers(response: Any) -> Any:
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "style-src 'self' https://cdn.jsdelivr.net; "
            "script-src 'self' https://cdn.jsdelivr.net; "
            "font-src https://cdn.jsdelivr.net; "
            "img-src 'self' data:; "
            "object-src 'none'; "
            "form-action 'self'; frame-ancestors 'none'; base-uri 'self'"
        )
        if app.config["SESSION_COOKIE_SECURE"]:
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        return response

    def login_required() -> None:
        if g.user is None:
            abort(401)

    def current_deal(deal_id: int) -> dict[str, Any]:
        login_required()
        deal = db_call(
            "get_web_deal",
            deal_id,
            g.user["id"],
            g.user["role"] == "admin",
        )
        if deal is None:
            abort(404)
        return deal

    @app.errorhandler(401)
    def unauthorized(_error: Any) -> Any:
        return redirect(url_for("login", next=request.path))

    @app.get("/")
    def index() -> Any:
        if g.user is None:
            return redirect(url_for("login"))
        deals = db_call(
            "list_web_deals",
            g.user["id"],
            g.user["role"] == "admin",
        )
        return render_template("dashboard.html", deals=deals)

    @app.route("/register", methods=["GET", "POST"])
    def register() -> Any:
        if request.method == "POST":
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            if len(email) > 254 or not _EMAIL_RE.fullmatch(email):
                flash("Enter a valid email address.", "danger")
            elif len(password) < 12 or len(password) > 128:
                flash("Use a password between 12 and 128 characters.", "danger")
            else:
                user = db_call(
                    "create_web_user",
                    email,
                    generate_password_hash(password, method="scrypt"),
                    "customer",
                )
                if user is None:
                    flash(
                        "If this address has an unverified account, request another verification email.",
                        "info",
                    )
                else:
                    if send_verification(user["id"], email):
                        flash("Check your email to verify your account before signing in.", "success")
                    else:
                        flash(
                            "Your account was created, but the verification email could not be sent. "
                            "Use the resend page after email delivery is configured.",
                            "warning",
                        )
                    return redirect(url_for("login"))
        return render_template("register.html")

    @app.route("/resend-verification", methods=["GET", "POST"])
    def resend_verification() -> Any:
        if request.method == "POST":
            email = request.form.get("email", "").strip().lower()
            if len(email) <= 254 and _EMAIL_RE.fullmatch(email):
                user = db_call("get_web_user_by_email", email)
                if user and user["email_verified_at"] is None:
                    send_verification(user["id"], email)
            flash(
                "If the address belongs to an unverified account, a verification email will be sent.",
                "info",
            )
            return redirect(url_for("login"))
        return render_template("resend_verification.html")

    @app.route("/verify-email/<token>", methods=["GET", "POST"])
    def verify_email(token: str) -> Any:
        if len(token) > 128:
            abort(404)
        if request.method == "POST":
            token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
            if db_call("verify_email_token", token_hash):
                flash("Email verified. You can now sign in.", "success")
                return redirect(url_for("login"))
            flash("This verification link is invalid, expired, or already used.", "danger")
            return redirect(url_for("resend_verification"))
        return render_template("verify_email.html", token=token)

    @app.route("/login", methods=["GET", "POST"])
    def login() -> Any:
        if request.method == "POST":
            email = request.form.get("email", "").strip().lower()
            user = db_call("get_web_user_by_email", email)
            password = request.form.get("password", "")
            if user is None or not check_password_hash(user["password_hash"], password):
                flash("Email or password is incorrect.", "danger")
            elif user["email_verified_at"] is None:
                flash("Verify your email before signing in. You can request another email below.", "warning")
            else:
                session.clear()
                session["user_id"] = user["id"]
                destination = request.args.get("next", "")
                if (
                    destination.startswith("/")
                    and not destination.startswith("//")
                    and "\\" not in destination
                ):
                    return redirect(destination)
                return redirect(url_for("index"))
        return render_template("login.html")

    @app.post("/logout")
    def logout() -> Any:
        session.clear()
        return redirect(url_for("login"))

    @app.post("/deals")
    def create_deal() -> Any:
        login_required()
        buyer_email = request.form.get("buyer_email", "").strip().lower()
        description = request.form.get("description", "").strip()
        try:
            amount = Decimal(request.form.get("amount_usdt", "").strip())
            milestone_titles = request.form.getlist("milestone_title")
            milestone_amounts = request.form.getlist("milestone_amount")
            milestones = [
                (title.strip(), Decimal(value.strip()))
                for title, value in zip(milestone_titles, milestone_amounts, strict=True)
            ]
            total = sum((milestone_amount for _, milestone_amount in milestones), Decimal(0))
            valid_amounts = (
                amount.is_finite()
                and Decimal(0) < amount <= _MAX_USDT
                and amount.as_tuple().exponent >= -6
                and len(milestones) in range(1, 21)
                and all(
                    title
                    and len(title) <= 120
                    and part.is_finite()
                    and Decimal(0) < part <= _MAX_USDT
                    and part.as_tuple().exponent >= -6
                    for title, part in milestones
                )
                and total == amount
            )
        except (InvalidOperation, ValueError):
            valid_amounts = False
            milestones = []
            amount = Decimal(0)

        if (
            len(buyer_email) > 254
            or (buyer_email and not _EMAIL_RE.fullmatch(buyer_email))
            or not description
            or len(description) > 2000
            or not valid_amounts
        ):
            flash(
                "Check the buyer email, description, and milestone amounts. "
                "Milestones must total the deal amount and use at most six decimals.",
                "danger",
            )
            return redirect(url_for("index"))

        invite_token = secrets.token_urlsafe(32)
        invite_token_hash = hashlib.sha256(invite_token.encode("utf-8")).hexdigest()
        deal_id = db_call(
            "create_web_deal",
            g.user["id"],
            buyer_email,
            amount,
            description,
            milestones,
            invite_token_hash,
        )
        session["new_invite_deal_id"] = deal_id
        session["new_invite_token"] = invite_token
        flash(
            f"Deal #{deal_id} created. Copy the one-time invitation link on the next page "
            "and share it privately with the intended counterparty.",
            "success",
        )
        return redirect(url_for("deal_detail", deal_id=deal_id))

    @app.get("/deals/<int:deal_id>")
    def deal_detail(deal_id: int) -> Any:
        deal = current_deal(deal_id)
        milestones = db_call("list_web_milestones", deal_id)
        is_seller = g.user["id"] == deal["seller_id"]
        is_buyer = g.user["id"] == deal["buyer_id"]
        invite_token = None
        if is_seller and session.get("new_invite_deal_id") == deal_id:
            invite_token = session.pop("new_invite_token", None)
            session.pop("new_invite_deal_id", None)
        return render_template(
            "deal.html",
            deal=deal,
            milestones=milestones,
            is_seller=is_seller,
            is_buyer=is_buyer,
            invite_url=(
                url_for("invite_deal", deal_id=deal_id, token=invite_token)
                if invite_token
                else None
            ),
        )

    @app.get("/invite/<int:deal_id>/<token>")
    def invite_deal(deal_id: int, token: str) -> Any:
        if g.user is None:
            return redirect(url_for("login", next=request.path))
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        deal = db_call("get_web_deal_by_invite", deal_id, token_hash)
        if deal is None:
            abort(404)
        milestones = db_call("list_web_milestones", deal_id)
        return render_template(
            "invite.html", deal=deal, milestones=milestones, token=token
        )

    @app.post("/invite/<int:deal_id>/<token>/accept")
    def accept_deal(deal_id: int, token: str) -> Any:
        if g.user is None:
            return redirect(url_for("login", next=request.path))
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        result = db_call("accept_web_deal", deal_id, g.user["id"], token_hash)
        flash(
            "Deal accepted." if result == "accepted" else "This invitation cannot be accepted.",
            "success" if result == "accepted" else "warning",
        )
        if result == "accepted":
            return redirect(url_for("deal_detail", deal_id=deal_id))
        abort(404)

    @app.post("/deals/<int:deal_id>/milestones/<int:milestone_id>/submit")
    def submit_milestone(deal_id: int, milestone_id: int) -> Any:
        deal = current_deal(deal_id)
        result = db_call("submit_web_milestone", deal_id, milestone_id, g.user["id"])
        messages = {
            "submitted": ("Milestone submitted for review.", "success"),
            "out_of_order": ("Complete earlier milestones first.", "warning"),
            "forbidden": ("Only the seller can submit work.", "danger"),
        }
        message, category = messages.get(result, ("This milestone cannot be submitted.", "warning"))
        flash(message, category)
        return redirect(url_for("deal_detail", deal_id=deal["id"]))

    @app.post("/deals/<int:deal_id>/milestones/<int:milestone_id>/accept")
    def accept_milestone(deal_id: int, milestone_id: int) -> Any:
        deal = current_deal(deal_id)
        result = db_call(
            "accept_web_milestone",
            deal_id,
            milestone_id,
            g.user["id"],
        )
        flash(
            "Milestone accepted; this does not release or transfer funds."
            if result == "accepted"
            else "This milestone cannot be accepted.",
            "success" if result == "accepted" else "warning",
        )
        return redirect(url_for("deal_detail", deal_id=deal["id"]))

    @app.post("/deals/<int:deal_id>/disputes")
    def open_dispute(deal_id: int) -> Any:
        deal = current_deal(deal_id)
        reason = request.form.get("reason", "").strip()
        if not reason or len(reason) > 1000:
            flash("Provide a dispute reason of up to 1,000 characters.", "danger")
        else:
            result = db_call(
                "open_web_dispute",
                deal_id,
                g.user["id"],
                reason,
            )
            flash(
                "Dispute opened for administrator review."
                if result == "disputed"
                else "This deal cannot be disputed.",
                "success" if result == "disputed" else "warning",
            )
        return redirect(url_for("deal_detail", deal_id=deal["id"]))

    @app.get("/admin")
    def admin() -> Any:
        login_required()
        if g.user["role"] != "admin":
            abort(404)
        disputes = db_call("list_open_web_disputes")
        return render_template("admin.html", disputes=disputes)

    @app.post("/admin/deals/<int:deal_id>/resolve")
    def resolve_dispute(deal_id: int) -> Any:
        login_required()
        if g.user["role"] != "admin":
            abort(404)
        resolution = request.form.get("resolution", "").strip()
        if not resolution or len(resolution) > 2000:
            flash("Enter a resolution of up to 2,000 characters.", "danger")
        else:
            result = db_call(
                "resolve_web_dispute", deal_id, g.user["id"], resolution
            )
            flash(
                "Dispute record resolved. This does not move funds."
                if result == "resolved"
                else "That dispute is no longer open.",
                "success" if result == "resolved" else "warning",
            )
        return redirect(url_for("admin"))

    return app
