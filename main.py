from flask import Flask, render_template, redirect, url_for, request, jsonify, flash, session, abort
from flask_bootstrap import Bootstrap5
from flask_wtf import FlaskForm, CSRFProtect
from flask_wtf.file import FileField, FileRequired, FileAllowed
from wtforms import StringField, SubmitField, RadioField, EmailField, TextAreaField, PasswordField, BooleanField
from wtforms.validators import DataRequired, Email, Optional, Length, ValidationError, EqualTo, Regexp
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from dotenv import load_dotenv
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, joinedload
from flask_sqlalchemy import SQLAlchemy
from typing import List, Optional as Opt
from datetime import datetime, timezone
from functools import wraps
from sqlalchemy import Integer, String, Float, ForeignKey, Text, Boolean, DateTime, or_, inspect
from sqlalchemy.exc import IntegrityError
from werkzeug.exceptions import RequestEntityTooLarge
import os
import re
import ssl
import html
import hmac
import time
from urllib.parse import urlsplit, urlunsplit, urlencode
import json
import urllib.request
from markupsafe import Markup   # installed together with Flask
import bleach   # pip install bleach  (cleans the HTML that CKEditor sends)
import cloudinary            # pip install cloudinary  (stores the uploaded videos)
import cloudinary.uploader

load_dotenv()

# cloudinary reads CLOUDINARY_URL the moment it is imported, which is BEFORE load_dotenv() ran,
# so we make it read the environment again now that the .env file is loaded
cloudinary.reset_config()
cloudinary.config(secure=True)

REVIEW_MAX_WORDS = 2000
NAME_MAX_CHARS = 50
CAPTION_MAX_CHARS = 50
VIDEO_MAX_MB = 100                           # Cloudinary's free plan stops at 100 MB per video
VIDEO_MAX_BYTES = VIDEO_MAX_MB * 1000 * 1000
VIDEO_MAX_MINUTES = 5
VIDEO_MAX_SECONDS = VIDEO_MAX_MINUTES * 60
COVER_LOOKUP_TIMEOUT = 3                     # seconds to wait for Open Library before giving up on a cover
COVER_FETCH_BATCH = 8                        # books the admin "find covers" button looks up per click
USERNAME_MIN_CHARS = 3
USERNAME_MAX_CHARS = 30                      # must stay <= NAME_MAX_CHARS, the username is copied into reviews.name / videos.name
PASSWORD_MIN_CHARS = 8
PASSWORD_MAX_CHARS = 128                     # an upper limit so nobody can make the server hash a gigantic "password"
# usernames nobody may register, so no one can pretend to be the site
RESERVED_USERNAMES = {"admin", "administrator", "anonymous", "guest", "bookbees", "moderator", "support", "root", "system"}

# ---------------------------------------- CONFIG ----------------------------------------
app= Flask(__name__)
Bootstrap5(app)
app.config["SECRET_KEY"] = os.getenv("CSRF_KEY")
# Flask refuses any request bigger than this (the extra 1 MB is room for the other form fields)
app.config["MAX_CONTENT_LENGTH"] = VIDEO_MAX_BYTES + 1_000_000
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["REMEMBER_COOKIE_SAMESITE"] = "Lax"
# the admin page, the login / logout buttons and the other plain POST forms need CSRF tokens too
CSRFProtect(app)

# Flask-Login keeps track of who is logged in (it stores the user's id in the session cookie)
login_manager = LoginManager(app)
login_manager.login_view = "login"                       # where @login_required sends visitors who are not logged in
login_manager.login_message = "Please log in to continue."
login_manager.login_message_category = "warning"         # base.html already styles alert-warning

ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD")

def newest_static_change() -> int:
    # time of the most recently changed file in static/. It is added to the CSS link as ?v=...
    # so browsers download the new file after an update instead of showing an old cached copy
    newest = 0
    for folder, _, names in os.walk(app.static_folder):
        for name in names:
            newest = max(newest, int(os.path.getmtime(os.path.join(folder, name))))
    return newest

STATIC_VERSION = newest_static_change()

# makes these numbers available inside every template, e.g. {{ max_words }}
@app.context_processor
def inject_limits():
    return {
        "max_words": REVIEW_MAX_WORDS,
        "name_max": NAME_MAX_CHARS,
        "caption_max": CAPTION_MAX_CHARS,
        "video_max_mb": VIDEO_MAX_MB,
        "video_max_bytes": VIDEO_MAX_BYTES,
        "video_max_minutes": VIDEO_MAX_MINUTES,
        "video_max_seconds": VIDEO_MAX_SECONDS,
        "static_v": STATIC_VERSION,
    }

# ---------------------------------------- DATABASE ----------------------------------------
def build_db_url(raw: str) -> str:
    # Neon gives postgresql://...?sslmode=require&channel_binding=require
    # SQLAlchemy needs the pg8000 driver name, and pg8000 can't read the ?query part
    parts = urlsplit(raw)
    return urlunsplit(("postgresql+pg8000", parts.netloc, parts.path, "", ""))

class Base(DeclarativeBase):
    pass

app.config["SQLALCHEMY_DATABASE_URI"] = build_db_url(os.environ["DATABASE_URL"])
app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
    "connect_args": {"ssl_context": ssl.create_default_context()},
    "pool_pre_ping": True,   # Neon suspends idle compute, this reconnects cleanly
    "pool_recycle": 300,
}
db = SQLAlchemy(model_class=Base)
db.init_app(app)

class User(UserMixin, db.Model):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(USERNAME_MAX_CHARS), nullable=False)        # as typed, e.g. "Sara_K"
    # lower-case copy, UNIQUE, so "sara_k" and "Sara_K" can never be two different people
    username_lower: Mapped[str] = mapped_column(String(USERNAME_MAX_CHARS), nullable=False, unique=True)
    email: Mapped[str] = mapped_column(String(250), nullable=False, unique=True)             # always stored in lower case, never displayed
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)                  # the password itself is never stored
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    # newest first, so a profile page can simply loop over these
    reviews: Mapped[List["Review"]] = relationship(back_populates="user", order_by="Review.id.desc()")
    videos: Mapped[List["Video"]] = relationship(back_populates="user", order_by="Video.id.desc()")

    def set_password(self, password: str):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

class Book(db.Model):
    __tablename__ = "books"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    genre: Mapped[str] = mapped_column(String(500), nullable=False)
    author: Mapped[str] = mapped_column(String(500), nullable=False)
    rating: Mapped[float] = mapped_column(Float, nullable=False)
    # Open Library's picture number for the cover. None = not looked up yet, 0 = looked up but there is no cover
    cover_id: Mapped[Opt[int]] = mapped_column(Integer, nullable=True)
    reviews:Mapped[List["Review"]] = relationship(back_populates="book")
    videos:Mapped[List["Video"]] = relationship(back_populates="book")

    def cover_image(self, size="M"):
        # size: S, M or L. Returns None when the book has no cover, the pages then show a honey block with the first letter
        if not self.cover_id:
            return None
        return f"https://covers.openlibrary.org/b/id/{int(self.cover_id)}-{size}.jpg"

class Review(db.Model):
    __tablename__ = "reviews"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # the name is what the site shows, the email is only stored (never displayed)
    name: Mapped[str] = mapped_column(String(NAME_MAX_CHARS), nullable=False)
    email: Mapped[str] = mapped_column(String(250), nullable=False)
    rating: Mapped[float] = mapped_column(Float, nullable=False)
    # Text, not String(2000): 2000 words of HTML is far more than 2000 characters
    review_text: Mapped[str] = mapped_column(Text, nullable=False)
    # the account that wrote it. None = an old "guest" review from before accounts existed
    user_id: Mapped[Opt[int]] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    created_at: Mapped[Opt[datetime]] = mapped_column(DateTime, nullable=True, default=lambda: datetime.now(timezone.utc))   # None for old reviews
    book_id: Mapped[int] = mapped_column(ForeignKey("books.id"))
    book: Mapped["Book"] = relationship(back_populates="reviews")
    user: Mapped[Opt["User"]] = relationship(back_populates="reviews")

    @property
    def author_name(self):
        # the live username for account reviews, the typed name for old guest reviews
        return self.user.username if self.user else self.name

class Video(db.Model):
    __tablename__ = "videos"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(NAME_MAX_CHARS), nullable=False)
    email: Mapped[str] = mapped_column(String(250), nullable=False)
    rating: Mapped[float] = mapped_column(Float, nullable=False)
    caption: Mapped[str] = mapped_column(String(CAPTION_MAX_CHARS), nullable=False, default="")
    # the file itself lives on Cloudinary, the database only keeps where to find it
    video_url: Mapped[str] = mapped_column(String(500), nullable=False)
    public_id: Mapped[str] = mapped_column(String(250), nullable=False)   # Cloudinary's id, needed to delete the file
    duration: Mapped[Opt[float]] = mapped_column(Float, nullable=True)    # seconds
    # a new video stays hidden until the admin approves it
    approved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    user_id: Mapped[Opt[int]] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)   # None = old guest video
    book_id: Mapped[int] = mapped_column(ForeignKey("books.id"))
    book: Mapped["Book"] = relationship(back_populates="videos")
    user: Mapped[Opt["User"]] = relationship(back_populates="videos")

    @property
    def author_name(self):
        return self.user.username if self.user else self.name

    @property
    def poster_url(self):
        # Cloudinary makes a picture of the first frame when the file ending is changed to .jpg
        return self.video_url.rpartition(".")[0] + ".jpg"

    @property
    def mime_type(self):
        return "video/webm" if self.video_url.lower().endswith(".webm") else "video/mp4"


# create_all() only creates MISSING TABLES, it never adds a column to a table that already exists.
# A database made by an older version of the app can therefore lack columns the models expect, and every
# page that reads that table fails with "Internal Server Error" (e.g. the book page and reviews.name).
# Each entry here is added at start-up if it is missing. Old rows get the DEFAULT, so nothing is lost.
COLUMN_UPGRADES = [
    # (table, column, column definition)
    ("reviews", "name", f"VARCHAR({NAME_MAX_CHARS}) NOT NULL DEFAULT 'Anonymous'"),
    ("books", "cover_id", "INTEGER"),   # empty for old books until the admin clicks "Find covers"
    # accounts: old reviews and videos keep user_id empty (= guest posts); the "users" table itself is made by create_all()
    ("reviews", "user_id", "INTEGER REFERENCES users(id)"),
    ("reviews", "created_at", "TIMESTAMP"),
    ("videos", "user_id", "INTEGER REFERENCES users(id)"),
]

# create_all() builds these indexes for a brand new table, but not for a table that already existed
INDEX_UPGRADES = [
    "CREATE INDEX IF NOT EXISTS ix_reviews_user_id ON reviews (user_id)",
    "CREATE INDEX IF NOT EXISTS ix_videos_user_id ON videos (user_id)",
]

def upgrade_old_schema():
    existing_tables = set(inspect(db.engine).get_table_names())
    for table, column, definition in COLUMN_UPGRADES:
        if table not in existing_tables:
            continue   # create_all() has just built it with every column
        have = {c["name"] for c in inspect(db.engine).get_columns(table)}
        if column in have:
            continue
        try:
            # table, column and definition are constants from the list above, never user input
            db.session.execute(db.text(f"ALTER TABLE {table} ADD COLUMN {column} {definition}"))
            db.session.commit()
            app.logger.warning("Added missing column %s.%s to the database", table, column)
        except Exception:
            # another worker may have added it a moment ago; log it and carry on
            db.session.rollback()
            app.logger.exception("Could not add column %s.%s", table, column)
    for statement in INDEX_UPGRADES:
        try:
            db.session.execute(db.text(statement))   # constants from the list above, never user input
            db.session.commit()
        except Exception:
            db.session.rollback()
            app.logger.exception("Could not run %s", statement)

with app.app_context():
    db.create_all()
    upgrade_old_schema()

# ---------------------------------------- REVIEW HTML HELPERS ----------------------------------------
# only the tags the CKEditor toolbar in add.html can produce
ALLOWED_TAGS = ["p", "br", "strong", "em", "h2", "h3", "ul", "ol", "li", "blockquote", "a"]

def clean_review_html(raw: str) -> str:
    # removes scripts, event handlers, unknown tags; links may only be http / https / mailto
    return bleach.clean(
        raw or "",
        tags=ALLOWED_TAGS,
        attributes={"a": ["href"]},
        protocols=["http", "https", "mailto"],
        strip=True,
    )

@app.template_filter("review_html")
def review_html_filter(raw: str):
    # used in review.html. The HTML is cleaned again here (it was already cleaned when saved), so
    # only the allowed tags ever reach the page, and Markup tells Jinja not to escape them
    return Markup(clean_review_html(raw))

def review_plain_text(raw_html: str) -> str:
    # closing block tags become spaces so words of two paragraphs don't glue together
    spaced = re.sub(r"</(p|li|h2|h3|blockquote)>|<br\s*/?>", " ", raw_html, flags=re.I)
    no_tags = re.sub(r"<[^>]+>", "", spaced)
    return html.unescape(no_tags).replace("\xa0", " ").strip()

@app.template_filter("plain_review")
def plain_review_filter(raw: str) -> str:
    # used on the admin page: the review without any HTML, so a short preview can be shown
    return review_plain_text(raw or "")

def count_words(raw_html: str) -> int:
    return len(review_plain_text(raw_html).split())

# ---------------------------------------- USER HELPERS ----------------------------------------
@login_manager.user_loader
def load_user(user_id):
    # Flask-Login calls this on every request with the id it stored in the session cookie
    try:
        return db.session.get(User, int(user_id))
    except (TypeError, ValueError):
        return None

# a real hash to compare against when the typed username doesn't exist, so a wrong username and a wrong
# password take the same time and a stranger can't use the speed of the answer to find out who has an account
DUMMY_PASSWORD_HASH = generate_password_hash("not-a-real-password")

def safe_next_url():
    # "?next=/add" lets the login page send people back to where they were going.
    # Only paths on THIS site are accepted, so nobody can build a link that bounces a user to another website.
    target = (request.args.get("next") or "").strip()
    if not target.startswith("/") or target.startswith("//") or "\\" in target:
        return None
    parts = urlsplit(target)
    if parts.scheme or parts.netloc:
        return None
    return target

# ---------------------------------------- BOOK HELPERS ----------------------------------------
def strip_text(value):
    # used as a WTForms filter so "  Sara  " is saved as "Sara"
    return value.strip() if isinstance(value, str) else value

def recalc_rating(book: Book):
    # a book's rating is the average of ALL its written reviews and its APPROVED videos
    review_sum, review_count = db.session.execute(
        db.select(db.func.coalesce(db.func.sum(Review.rating), 0), db.func.count(Review.id))
        .where(Review.book_id == book.id)
    ).one()
    video_sum, video_count = db.session.execute(
        db.select(db.func.coalesce(db.func.sum(Video.rating), 0), db.func.count(Video.id))
        .where(Video.book_id == book.id, Video.approved.is_(True))
    ).one()
    total = review_count + video_count
    if total:
        book.rating = (review_sum + video_sum) / total
    else:
        book.rating = 0   # nothing counts any more (e.g. the last review was deleted and a video still waits for approval)

def get_or_create_book(form):
    # shared by /add and /add_video. Returns the Book, or None when the form has to be shown again.
    title = form.title.data.strip()
    # lower() on both sides so "dune" and "Dune" are the same book
    book = db.session.execute(db.select(Book).where(db.func.lower(Book.title) == title.lower())).scalar()
    if book:
        # old book: the author and genre sent by the form are ignored, the database ones stay
        return book
    # new book: now author and genre are a must
    author = (form.author.data or "").strip()
    genre = (form.genre.data or "").strip()
    if not author:
        form.author.errors.append("Author is required for a new book.")
    if not genre:
        form.genre.errors.append("Genre is required for a new book.")
    if not author or not genre:
        return None
    # the rating given here is only the starting value, recalc_rating() keeps it correct afterwards
    book = Book(title=title, author=author, genre=genre, rating=form.rating.data,
                cover_id=find_cover_id(title, author))   # picture lookup happens once; a failure leaves None = retry later
    db.session.add(book)
    return book

def find_cover_id(title: str, author: str):
    # Asks Open Library (free, no key needed) for the picture number of this book's cover.
    # Returns the number, 0 when Open Library has no cover for the book, or None when the lookup itself failed
    # (no internet, timeout...). None means "try again later", so a hiccup never marks a book as cover-less.
    try:
        params = urlencode({"title": title, "author": author, "limit": 5, "fields": "cover_i"})
        req = urllib.request.Request("https://openlibrary.org/search.json?" + params,
                                     headers={"User-Agent": "BookBees/1.0 (book review site)"})
        with urllib.request.urlopen(req, timeout=COVER_LOOKUP_TIMEOUT) as response:
            data = json.loads(response.read(1_000_000))
        for doc in data.get("docs", []):
            cover = doc.get("cover_i")
            # bool is a kind of int in Python, so JSON "true" must be refused explicitly
            if isinstance(cover, int) and not isinstance(cover, bool) and cover > 0:
                return cover
        return 0
    except Exception:
        app.logger.warning("Open Library cover lookup failed for %r", title)
        return None

def video_uploads_enabled() -> bool:
    return bool(cloudinary.config().cloud_name and cloudinary.config().api_key and cloudinary.config().api_secret)

def delete_cloudinary_video(public_id: str):
    # best effort: if this fails the database is still right, only a stray file stays on Cloudinary
    try:
        cloudinary.uploader.destroy(public_id, resource_type="video", invalidate=True)
    except Exception:
        app.logger.exception("Could not delete %s from Cloudinary", public_id)

# ---------------------------------------- FORMS ----------------------------------------
# the title / author / genre / rating boxes are the same on the review form and the video form
RATING_CHOICES = [(1,"1"),(2,"2"),(3,"3"),(4,"4"),(5,"5")]

class AddForm(FlaskForm):
    # autocomplete off = hides the browser's own popup, add.html draws our own dropdown
    title= StringField("Title", validators= [DataRequired(), Length(max=50)], render_kw= {"autocomplete": "off"})
    # author and genre are Optional here because for an already reviewed book they come from the database
    # (the add route below makes them required only when the book is new)
    author= StringField("Author", validators= [Optional(), Length(max=500)])
    # (value, label) pairs, a plain [1,2,3,4,5] crashes on newer wtforms. coerce= int turns "4" into 4
    rating= RadioField("Rating", validate_choice=True, choices= RATING_CHOICES, coerce= int)
    genre= StringField("Genre", validators= [Optional(), Length(max=500)])
    # required=False: CKEditor hides the real textarea, so the browser's own "required" check
    # would fail on a box nobody can see. The checks below run on the server instead.
    review_text= TextAreaField("Review", render_kw= {"required": False})
    # no name / email boxes any more: a review is posted by the logged-in user
    submit= SubmitField("Submit")

    # runs automatically for the review_text field (validate_<fieldname>)
    def validate_review_text(self, field):
        cleaned = clean_review_html(field.data)
        if not review_plain_text(cleaned):
            raise ValidationError("Please write a review.")
        if count_words(cleaned) > REVIEW_MAX_WORDS:
            raise ValidationError(f"Review is too long. The limit is {REVIEW_MAX_WORDS} words.")

class VideoForm(FlaskForm):
    title= StringField("Title", validators= [DataRequired(), Length(max=50)],
                       render_kw= {"autocomplete": "off",
                                   "data-found-hint": "✓ This book is already on BookBees. Author and genre are filled in, just add your rating and video."})
    author= StringField("Author", validators= [Optional(), Length(max=500)])
    rating= RadioField("Rating", validate_choice=True, choices= RATING_CHOICES, coerce= int)
    genre= StringField("Genre", validators= [Optional(), Length(max=500)])
    caption= StringField("Caption (optional)", validators=[Optional(), Length(max=CAPTION_MAX_CHARS)], filters=[strip_text],
                         render_kw={"maxlength": CAPTION_MAX_CHARS},
                         description=f"A short line about your video, up to {CAPTION_MAX_CHARS} characters.")
    video= FileField(f"Video (MP4 or WebM, up to {VIDEO_MAX_MB} MB and {VIDEO_MAX_MINUTES} minutes)",
                     validators=[FileRequired("Please choose a video file."),
                                 FileAllowed(["mp4", "webm"], "Only MP4 or WebM videos are allowed.")],
                     render_kw={"accept": ".mp4,.webm,video/mp4,video/webm"})
    submit= SubmitField("Upload video")

    def validate_video(self, field):
        stream = getattr(field.data, "stream", None)
        if stream is None:
            return
        # 1) size: jump to the end of the file to see how big it is, then back to the start
        stream.seek(0, os.SEEK_END)
        size = stream.tell()
        stream.seek(0)
        if size > VIDEO_MAX_BYTES:
            raise ValidationError(f"That file is too large. The limit is {VIDEO_MAX_MB} MB.")
        if size == 0:
            raise ValidationError("That file is empty.")
        # 2) the file name can be faked, so also look at the first bytes of the file itself:
        #    an MP4 has "ftyp" at byte 4, a WebM starts with the bytes 1A 45 DF A3
        head = stream.read(12)
        stream.seek(0)
        if not (head[4:8] == b"ftyp" or head[:4] == b"\x1a\x45\xdf\xa3"):
            raise ValidationError("That doesn't look like a real MP4 or WebM video.")

class RegisterForm(FlaskForm):
    username= StringField("Username", filters=[strip_text],
                          validators=[DataRequired(),
                                      Length(min=USERNAME_MIN_CHARS, max=USERNAME_MAX_CHARS,
                                             message=f"Your username must be {USERNAME_MIN_CHARS}-{USERNAME_MAX_CHARS} characters long."),
                                      Regexp(r"^[A-Za-z0-9_]+$", message="Use only letters, numbers and underscores.")],
                          render_kw={"autocomplete": "username"},
                          description=f"{USERNAME_MIN_CHARS}-{USERNAME_MAX_CHARS} letters, numbers or underscores. It is shown next to your reviews and videos and is your profile address.")
    email= EmailField("Email", filters=[strip_text], validators=[DataRequired(), Email(), Length(max=250)],
                      render_kw={"autocomplete": "email"},
                      description="Only used to log in. Never shown on the site.")
    password= PasswordField("Password",
                            validators=[DataRequired(),
                                        Length(min=PASSWORD_MIN_CHARS, max=PASSWORD_MAX_CHARS,
                                               message=f"Your password must be {PASSWORD_MIN_CHARS}-{PASSWORD_MAX_CHARS} characters long.")],
                            render_kw={"autocomplete": "new-password"},
                            description=f"At least {PASSWORD_MIN_CHARS} characters.")
    confirm= PasswordField("Repeat password", validators=[DataRequired(), EqualTo("password", message="The two passwords don't match.")],
                           render_kw={"autocomplete": "new-password"})
    submit= SubmitField("Create account")

    def validate_username(self, field):
        lowered = field.data.lower()
        if lowered in RESERVED_USERNAMES:
            raise ValidationError("That username is not available.")
        if db.session.execute(db.select(User.id).where(User.username_lower == lowered)).first():
            raise ValidationError("That username is already taken.")

    def validate_email(self, field):
        if db.session.execute(db.select(User.id).where(User.email == field.data.lower())).first():
            raise ValidationError("An account with this email already exists. Try logging in.")

class LoginForm(FlaskForm):
    identifier= StringField("Username or email", filters=[strip_text], validators=[DataRequired(), Length(max=250)],
                            render_kw={"autocomplete": "username"})
    password= PasswordField("Password", validators=[DataRequired(), Length(max=PASSWORD_MAX_CHARS)],
                            render_kw={"autocomplete": "current-password"})
    remember= BooleanField("Keep me logged in on this device")
    submit= SubmitField("Log in")

# ---------------------------------------- ROUTES ----------------------------------------
SEARCH_MAX_CHARS = 100   # longest search text we look at
SEARCH_MAX_WORDS = 6     # only the first few words of a search are used

@app.route("/")
def home():
    # a book shows up once it has a written review or an approved video
    # (a book that was created by a video which is still waiting for approval stays hidden)
    visible = or_(Book.reviews.any(), Book.videos.any(Video.approved.is_(True)))
    query = db.select(Book).where(visible)

    # search box on the home page: /?q=dune
    # every word typed must appear in the title, the author or the genre (so "frank herbert dune" finds Dune)
    typed = request.args.get("q", "").strip()[:SEARCH_MAX_CHARS]
    for word in typed.split()[:SEARCH_MAX_WORDS]:
        query = query.where(or_(
            Book.title.icontains(word, autoescape=True),    # autoescape: a typed % or _ is just a letter
            Book.author.icontains(word, autoescape=True),
            Book.genre.icontains(word, autoescape=True),
        ))

    # newest written review first. Each book is ranked by the id of its latest review, so a book that just
    # got a review jumps to the top. Books that only have approved videos follow, newest book first.
    latest_review = (db.select(db.func.max(Review.id))
                     .where(Review.book_id == Book.id).correlate(Book).scalar_subquery())
    query = query.order_by(db.func.coalesce(latest_review, 0).desc(), Book.id.desc())

    # .all() (not the lazy scalars() result) so the template can count the books with |length
    all_books = db.session.execute(query).scalars().all()
    return render_template("index.html", books= all_books, q= typed)

# gives the dropdown in add.html its suggestions, e.g. /search_books?q=dun
@app.route("/search_books")
def search_books():
    typed= request.args.get("q", "").strip()
    if len(typed) < 2:
        return jsonify([])
    found= db.session.execute(db.select(Book).where(Book.title.icontains(typed, autoescape=True)).order_by(Book.title).limit(8)).scalars()
    return jsonify([{"title": b.title, "author": b.author, "genre": b.genre} for b in found])

@app.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("home"))
    form = RegisterForm()
    if form.validate_on_submit():
        new_user = User(username=form.username.data, username_lower=form.username.data.lower(),
                        email=form.email.data.lower())
        new_user.set_password(form.password.data)
        db.session.add(new_user)
        try:
            db.session.commit()
        except IntegrityError:
            # two people registered the same username / email at the same moment: the database's UNIQUE rule caught it
            db.session.rollback()
            form.username.errors.append("That username or email was just taken. Please try again.")
            return render_template("register.html", form=form)
        login_user(new_user)
        flash(f"Welcome to BookBees, {new_user.username}!", "success")
        return redirect(safe_next_url() or url_for("home"))
    return render_template("register.html", form=form)

@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("home"))
    form = LoginForm()
    if form.validate_on_submit():
        typed = form.identifier.data.lower()
        found = db.session.execute(
            db.select(User).where(or_(User.username_lower == typed, User.email == typed))
        ).scalars().first()
        # always run one password check (see DUMMY_PASSWORD_HASH), then decide
        password_ok = check_password_hash(found.password_hash if found else DUMMY_PASSWORD_HASH, form.password.data)
        if found and password_ok:
            login_user(found, remember=form.remember.data)
            flash(f"Welcome back, {found.username}!", "success")
            return redirect(safe_next_url() or url_for("home"))
        time.sleep(1)   # slows down anyone guessing passwords
        # the same message for "no such user" and "wrong password", so nobody can find out who has an account
        form.password.errors.append("Wrong username / email or password.")
    return render_template("login.html", form=form)

@app.post("/logout")
def logout():
    logout_user()
    flash("You have been logged out.", "success")
    return redirect(url_for("home"))

@app.route("/u/<username>")
def profile(username):
    # anyone can open this page: it lists what one person has submitted
    person = db.session.execute(db.select(User).where(User.username_lower == username.lower())).scalar()
    if person is None:
        abort(404)
    if username != person.username:
        # /u/SARA_k and /u/sara_K show the same page, so send them to the one real spelling
        return redirect(url_for("profile", username=person.username), code=301)

    is_owner = current_user.is_authenticated and current_user.id == person.id
    person_reviews = db.session.execute(
        db.select(Review).options(joinedload(Review.book)).where(Review.user_id == person.id).order_by(Review.id.desc())
    ).scalars().all()
    video_query = db.select(Video).options(joinedload(Video.book)).where(Video.user_id == person.id).order_by(Video.id.desc())
    if not is_owner:
        video_query = video_query.where(Video.approved.is_(True))   # visitors only see approved videos, the owner sees all of theirs
    person_videos = db.session.execute(video_query).scalars().all()

    approved_videos = [v for v in person_videos if v.approved]
    pending_count = len(person_videos) - len(approved_videos)
    ratings = [r.rating for r in person_reviews] + [v.rating for v in approved_videos]
    average_given = sum(ratings) / len(ratings) if ratings else None
    return render_template("profile.html", person=person, reviews=person_reviews, videos=person_videos,
                           video_count=len(approved_videos), pending_count=pending_count,
                           average_given=average_given, is_owner=is_owner)

@app.route("/add", methods= ['POST','GET'])
@login_required
def add():
    addform= AddForm()
    if addform.validate_on_submit():
        # the cleaned HTML is what gets saved, never the raw text from the browser
        review_html= clean_review_html(addform.review_text.data)
        review_book= get_or_create_book(addform)
        if review_book is None:
            return render_template("add.html", form= addform)
        # name and email are copied from the account, so the old columns stay filled (and the admin page keeps working)
        new_review = Review(name=current_user.username, email=current_user.email, user_id=current_user.id,
                            rating=addform.rating.data, review_text=review_html, book=review_book)
        db.session.add(new_review)
        db.session.flush()
        recalc_rating(review_book)
        db.session.commit()
        flash("Thanks! Your review has been added.", "success")
        return redirect (url_for("home"))
    return render_template("add.html", form= addform)

@app.route("/add_video", methods= ['POST','GET'])
@login_required
def add_video():
    videoform= VideoForm()
    if request.method == "GET" and request.args.get("title"):
        # the "Add a video" button on a book page sends the title along so it is already filled in
        videoform.title.data= request.args["title"][:50]

    if videoform.validate_on_submit():
        if not video_uploads_enabled():
            videoform.video.errors.append("Video uploads are not set up on this site yet.")
            return render_template("add_video.html", form= videoform)

        # sort out the book BEFORE uploading, so a missing author or genre doesn't waste an upload
        video_book= get_or_create_book(videoform)
        if video_book is None:
            return render_template("add_video.html", form= videoform)

        # 1) send the file to Cloudinary (in chunks, it can be up to 100 MB)
        try:
            uploaded= cloudinary.uploader.upload_large(
                videoform.video.data.stream,
                resource_type="video",
                folder="bookbees/videos",
                chunk_size=6_000_000,
            )
        except Exception:
            app.logger.exception("Cloudinary upload failed")
            db.session.rollback()
            videoform.video.errors.append("The upload failed. Please try again in a moment.")
            return render_template("add_video.html", form= videoform)

        # 2) Cloudinary tells us how long the video is, this is the real 5 minute check
        length= uploaded.get("duration") or 0
        if length > VIDEO_MAX_SECONDS + 1:
            delete_cloudinary_video(uploaded["public_id"])
            db.session.rollback()
            videoform.video.errors.append(f"That video is too long. The limit is {VIDEO_MAX_MINUTES} minutes.")
            return render_template("add_video.html", form= videoform)

        # 3) save it in the database, hidden until the admin approves it
        try:
            new_video= Video(name=current_user.username, email=current_user.email, user_id=current_user.id,
                             rating=videoform.rating.data, caption=videoform.caption.data or "",
                             video_url=uploaded["secure_url"], public_id=uploaded["public_id"],
                             duration=length or None, approved=False, book=video_book)
            db.session.add(new_video)
            db.session.commit()
        except Exception:
            app.logger.exception("Could not save the video")
            db.session.rollback()
            delete_cloudinary_video(uploaded["public_id"])   # don't leave a file nobody can see
            videoform.video.errors.append("Something went wrong while saving. Please try again.")
            return render_template("add_video.html", form= videoform)

        flash("Thanks! Your video was uploaded and will appear on the book page once it has been approved.", "success")
        return redirect(url_for("home"))
    return render_template("add_video.html", form= videoform)

# the browser sent more than MAX_CONTENT_LENGTH, show the video form again with a clear message
@app.errorhandler(RequestEntityTooLarge)
def file_too_big(error):
    if request.endpoint != "add_video":
        return "That request is too large.", 413
    videoform= VideoForm(formdata=None)   # formdata=None: don't read the huge request again
    videoform.video.errors= [f"That file is too large. The limit is {VIDEO_MAX_MB} MB."]
    return render_template("add_video.html", form= videoform), 413

@app.route("/review_page/<int:book_id>")
def review_page(book_id):
    book_selected= db.session.execute(db.select(Book).where(Book.id ==book_id)).scalar()
    if book_selected is None:
        abort(404)   # an id that doesn't exist: a proper "not found" for visitors and search engines
    # joinedload fetches each author's account in the same query (the page shows their username and links to their profile)
    book_reviews=  db.session.execute(db.select(Review).options(joinedload(Review.user)).where(Review.book_id ==book_id)).scalars().all()
    # visitors only ever see approved videos
    book_videos= db.session.execute(db.select(Video).options(joinedload(Video.user)).where(Video.book_id ==book_id, Video.approved.is_(True)).order_by(Video.id)).scalars().all()
    return render_template("review.html", book= book_selected, reviews= book_reviews, videos= book_videos)

# ---------------------------------------- SEO: robots.txt and sitemap.xml ----------------------------------------
def site_base_url() -> str:
    # set SITE_URL (e.g. https://bookbees.example.com) in the environment so the sitemap always uses your
    # real address; without it the address the visitor used is taken
    configured = (os.getenv("SITE_URL") or "").strip().rstrip("/")
    return configured or request.url_root.rstrip("/")

@app.route("/robots.txt")
def robots_txt():
    lines = [
        "User-agent: *",
        "Disallow: /admin",
        "Disallow: /add",
        "Disallow: /add_video",
        "Disallow: /login",
        "Disallow: /register",
        "Disallow: /logout",
        "Disallow: /search_books",
        "",
        f"Sitemap: {site_base_url()}/sitemap.xml",
        "",
    ]
    return app.response_class("\n".join(lines), mimetype="text/plain")

@app.route("/sitemap.xml")
def sitemap_xml():
    base = site_base_url()
    # same rule as the home page: a book is listed once it has a review or an approved video
    visible = or_(Book.reviews.any(), Book.videos.any(Video.approved.is_(True)))
    book_ids = db.session.execute(db.select(Book.id).where(visible).order_by(Book.id)).scalars().all()

    # a profile is listed once the person has something public: a written review or an approved video
    has_public_post = or_(User.reviews.any(), User.videos.any(Video.approved.is_(True)))
    usernames = db.session.execute(db.select(User.username).where(has_public_post).order_by(User.id)).scalars().all()

    paths = ["/"] + [f"/review_page/{book_id}" for book_id in book_ids] + [f"/u/{name}" for name in usernames]
    entries = "".join(f"  <url><loc>{html.escape(base + path)}</loc></url>\n" for path in paths)
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n'
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
           f"{entries}</urlset>\n")
    return app.response_class(xml, mimetype="application/xml")

# ---------------------------------------- ADMIN (approve / delete videos, delete reviews) ----------------------------------------
def admin_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not session.get("is_admin"):
            return redirect(url_for("admin_login"))
        return view(*args, **kwargs)
    return wrapper

@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    error = None
    if request.method == "POST":
        typed = request.form.get("password", "")
        # compare_digest compares in constant time; no ADMIN_PASSWORD in .env = nobody can log in
        if ADMIN_PASSWORD and hmac.compare_digest(typed.encode(), ADMIN_PASSWORD.encode()):
            session["is_admin"] = True
            return redirect(url_for("admin"))
        time.sleep(1)   # slows down anyone guessing passwords
        error = "Wrong password."
    return render_template("admin_login.html", error=error, configured=bool(ADMIN_PASSWORD))

@app.route("/admin")
@admin_required
def admin():
    pending = db.session.execute(db.select(Video).where(Video.approved.is_(False)).order_by(Video.id)).scalars().all()
    approved = db.session.execute(db.select(Video).where(Video.approved.is_(True)).order_by(Video.id.desc())).scalars().all()
    # newest first; joinedload fetches each review's book in the same query instead of one query per review
    reviews = db.session.execute(
        db.select(Review).options(joinedload(Review.book)).order_by(Review.id.desc())
    ).scalars().all()
    covers_todo = db.session.scalar(db.select(db.func.count(Book.id)).where(Book.cover_id.is_(None)))
    return render_template("admin.html", pending=pending, approved=approved, reviews=reviews, covers_todo=covers_todo)

def remove_book_if_empty(book: Book):
    # a book that only existed because of the review or video that was just deleted would be an empty shell
    has_reviews = db.session.scalar(db.select(db.func.count(Review.id)).where(Review.book_id == book.id))
    has_videos = db.session.scalar(db.select(db.func.count(Video.id)).where(Video.book_id == book.id))
    if not has_reviews and not has_videos:
        db.session.delete(book)

@app.post("/admin/videos/<int:video_id>/approve")
@admin_required
def approve_video(video_id):
    video = db.get_or_404(Video, video_id)
    video.approved = True
    db.session.flush()
    recalc_rating(video.book)   # now the video's rating counts towards the book's average
    db.session.commit()
    flash("Video approved. It is now visible on the book page.", "success")
    return redirect(url_for("admin"))

@app.post("/admin/videos/<int:video_id>/delete")
@admin_required
def delete_video(video_id):
    video = db.get_or_404(Video, video_id)
    book = video.book
    public_id = video.public_id
    was_approved = video.approved
    db.session.delete(video)
    db.session.flush()
    if was_approved:
        recalc_rating(book)
    remove_book_if_empty(book)
    db.session.commit()
    delete_cloudinary_video(public_id)
    flash("Video deleted.", "success")
    return redirect(url_for("admin"))

@app.post("/admin/reviews/<int:review_id>/delete")
@admin_required
def delete_review(review_id):
    review = db.get_or_404(Review, review_id)
    book = review.book
    db.session.delete(review)
    db.session.flush()
    recalc_rating(book)          # the book's average no longer includes this review
    remove_book_if_empty(book)
    db.session.commit()
    flash("Review deleted.", "success")
    return redirect(url_for("admin"))

@app.post("/admin/covers/fetch")
@admin_required
def fetch_covers():
    # looks up covers for books that were never checked (the ones added before covers existed).
    # A few per click, because every lookup is a web request that can take a couple of seconds.
    todo = db.session.execute(db.select(Book).where(Book.cover_id.is_(None)).order_by(Book.id).limit(COVER_FETCH_BATCH)).scalars().all()
    answered = found = 0
    for book in todo:
        result = find_cover_id(book.title, book.author)
        if result is None:
            continue                      # Open Library did not answer, so this book stays "not looked up"
        book.cover_id = result
        answered += 1
        found += 1 if result else 0
    db.session.commit()
    left = db.session.scalar(db.select(db.func.count(Book.id)).where(Book.cover_id.is_(None)))
    if todo and not answered:
        flash("Could not reach Open Library. Please try again in a moment.", "error")
    else:
        message = f"Checked {answered} book{'s' if answered != 1 else ''}, found {found} cover{'s' if found != 1 else ''}."
        if left:
            message += f" {left} still to check, click the button again."
        flash(message, "success")
    return redirect(url_for("admin"))

@app.post("/admin/logout")
def admin_logout():
    session.pop("is_admin", None)
    return redirect(url_for("home"))
# ============================================================================================
if __name__=="__main__":
    app.run()