"""Authentication views: registration, login, logout."""

from datetime import datetime, timezone

from flask import flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user

from app.auth import auth_bp
from app.auth.forms import LoginForm, RegistrationForm
from app.extensions import db, limiter
from app.models import Setting, User


@auth_bp.route("/register", methods=["GET", "POST"])
@limiter.limit("10 per hour")
def register():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))

    form = RegistrationForm()
    if form.validate_on_submit():
        raw_chess_username = form.chess_com_username.data.strip() if form.chess_com_username.data else None
        user = User(
            username=form.username.data,
            email=form.email.data.lower(),
            chess_com_username=raw_chess_username,
        )
        user.set_password(form.password.data)
        db.session.add(user)
        db.session.flush()  # obtain user.id before creating related Setting row

        db.session.add(Setting(user_id=user.id))
        db.session.commit()

        if raw_chess_username:
            # Automatically log in the user and guide them directly to the game importing screen
            login_user(user)
            return redirect(url_for("auth.import_games"))

        flash("Account created successfully. You may now log in.", "success")
        return redirect(url_for("auth.login"))

    return render_template("auth/register.html", form=form)


@auth_bp.route("/import-games", methods=["GET"])
@login_required
def import_games():
    """Dedicated post-signup or post-connect screen for importing Chess.com games."""
    return render_template("auth/import_games.html", chess_username=current_user.chess_com_username or "")


@auth_bp.route("/login", methods=["GET", "POST"])
@limiter.limit("20 per hour")
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))

    form = LoginForm()
    if form.validate_on_submit():
        identifier = form.username.data.strip()
        user = User.query.filter(
            (User.username == identifier) | (User.email == identifier.lower())
        ).first()

        if user is None or not user.check_password(form.password.data):
            flash("Invalid username/email or password.", "danger")
            return render_template("auth/login.html", form=form)

        if not user.is_active_account:
            flash("This account has been disabled.", "danger")
            return render_template("auth/login.html", form=form)

        login_user(user, remember=form.remember_me.data)
        user.last_login_at = datetime.now(timezone.utc)
        db.session.commit()

        next_page = request.args.get("next")
        if not next_page or not next_page.startswith("/"):
            next_page = url_for("main.dashboard")
        return redirect(next_page)

    return render_template("auth/login.html", form=form)


@auth_bp.route("/logout")
@login_required
def logout():
    logout_user()
    flash("You have been logged out.", "info")
    return redirect(url_for("main.index"))
