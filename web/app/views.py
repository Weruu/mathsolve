"""Серверно відрендерені сторінки MathSolve (Flask + Jinja2)."""

from __future__ import annotations

from flask import Blueprint, redirect, render_template, url_for
from flask_jwt_extended import get_jwt_identity, jwt_required

from .models import Computation, User, db

pages_bp = Blueprint("pages", __name__)


def _current_user() -> User | None:
    user_id = get_jwt_identity()
    return db.session.get(User, user_id) if user_id else None


@pages_bp.get("/")
@jwt_required(optional=True)
def index():
    return render_template("index.html", page="home", user=_current_user())


@pages_bp.get("/register")
@jwt_required(optional=True)
def register_page():
    if get_jwt_identity():
        return redirect(url_for("pages.solve_page"))
    return render_template("auth.html", page="register", user=None, mode="register")


@pages_bp.get("/login")
@jwt_required(optional=True)
def login_page():
    if get_jwt_identity():
        return redirect(url_for("pages.solve_page"))
    return render_template("auth.html", page="login", user=None, mode="login")


@pages_bp.get("/solve")
@jwt_required(optional=True)
def solve_page():
    user = _current_user()
    if user is None:
        return redirect(url_for("pages.login_page"))
    return render_template("solve.html", page="solve", user=user)


@pages_bp.get("/history")
@jwt_required(optional=True)
def history_page():
    user = _current_user()
    if user is None:
        return redirect(url_for("pages.login_page"))
    items = (db.session.query(Computation).filter_by(user_id=user.id)
             .order_by(Computation.created_at.desc()).all())
    return render_template("history.html", page="history", user=user, items=items)


@pages_bp.get("/history/<item_id>")
@jwt_required(optional=True)
def history_detail_page(item_id: str):
    user = _current_user()
    if user is None:
        return redirect(url_for("pages.login_page"))
    item = db.session.query(Computation).filter_by(id=item_id, user_id=user.id).first()
    if item is None:
        return render_template("error.html", page="error", user=user, code=404,
                               message="Запис не знайдено"), 404
    return render_template("history_detail.html", page="history", user=user, item=item)
