from flask import Flask, render_template, redirect, url_for, request, jsonify
from flask_bootstrap import Bootstrap5
from flask_wtf import FlaskForm
from wtforms import StringField, SubmitField, RadioField, EmailField, TextAreaField
from wtforms.validators import DataRequired, Email, Optional, Length
import os
from dotenv import load_dotenv
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from flask_sqlalchemy import SQLAlchemy
from typing import List
from sqlalchemy import Integer, String, Float, ForeignKey
import os
import ssl
from urllib.parse import urlsplit, urlunsplit
import pg8000.native
load_dotenv()
# ---------------------------------------- CONFIG ----------------------------------------
app= Flask(__name__)
Bootstrap5(app)
app.config["SECRET_KEY"] = os.getenv("CSRF_KEY")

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

class Book(db.Model):
    __tablename__ = "books"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    genre: Mapped[str] = mapped_column(String(500), nullable=False)
    author: Mapped[str] = mapped_column(String(500), nullable=False)
    rating: Mapped[float] = mapped_column(Float, nullable=False)
    reviews:Mapped[List["Review"]] = relationship(back_populates="book")

class Review(db.Model):
    __tablename__ = "reviews"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(250), nullable=False)
    rating: Mapped[float] = mapped_column(Float, nullable=False)
    review_text: Mapped[str] = mapped_column(String(2000), nullable=False)
    book_id: Mapped[int] = mapped_column(ForeignKey("books.id"))
    book: Mapped["Book"] = relationship(back_populates="reviews")


with app.app_context():
    db.create_all()
# ---------------------------------------- FORMS ----------------------------------------
class AddForm(FlaskForm):
    # autocomplete off = hides the browser's own popup, add.html draws our own dropdown
    title= StringField("Title", validators= [DataRequired(), Length(max=50)], render_kw= {"autocomplete": "off"})
    # author and genre are Optional here because for an already reviewed book they come from the database
    # (the add route below makes them required only when the book is new)
    author= StringField("Author", validators= [Optional(), Length(max=500)])
    # (value, label) pairs, a plain [1,2,3,4,5] crashes on newer wtforms. coerce= int turns "4" into 4
    rating= RadioField("Rating", validate_choice=True, choices= [(1,"1"),(2,"2"),(3,"3"),(4,"4"),(5,"5")], coerce= int)
    genre= StringField("Genre", validators= [Optional(), Length(max=500)])
    review_text= TextAreaField("Review", validators= [DataRequired()])
    reviewer_email= EmailField("Email", validators=[DataRequired(), Email()])
    submit= SubmitField("Submit")

# ---------------------------------------- ROUTES ----------------------------------------
@app.route("/")
def home():
    result = db.session.execute(db.select(Book).order_by(Book.id))
    all_books = result.scalars()
    return render_template("index.html", books= all_books)

# gives the dropdown in add.html its suggestions, e.g. /search_books?q=dun
@app.route("/search_books")
def search_books():
    typed= request.args.get("q", "").strip()
    if len(typed) < 2:
        return jsonify([])
    found= db.session.execute(db.select(Book).where(Book.title.icontains(typed, autoescape=True)).order_by(Book.title).limit(8)).scalars()
    return jsonify([{"title": b.title, "author": b.author, "genre": b.genre} for b in found])

@app.route("/add", methods= ['POST','GET'])
def add():
    addform= AddForm()
    if addform.validate_on_submit():
        title= addform.title.data.strip()
        # lower() on both sides so "dune" and "Dune" are the same book
        review_book= db.session.execute(db.select(Book).where(db.func.lower(Book.title) == title.lower())).scalar()
        if review_book:
            # old book: the author and genre sent by the form are ignored, the database ones stay
            new_review = Review(email=addform.reviewer_email.data,rating=addform.rating.data,review_text=addform.review_text.data,book=review_book)
            db.session.add(new_review)
            db.session.flush()
            review_book.rating = db.session.query(db.func.avg(Review.rating)).filter(Review.book_id == review_book.id).scalar()
            db.session.commit()
        else:
            # new book: now author and genre are a must
            author= (addform.author.data or "").strip()
            genre= (addform.genre.data or "").strip()
            if not author:
                addform.author.errors.append("Author is required for a new book.")
            if not genre:
                addform.genre.errors.append("Genre is required for a new book.")
            if not author or not genre:
                return render_template("add.html", form= addform)
            new_book = Book(title=title, author=author,genre=genre , rating=addform.rating.data)
            new_review= Review(email= addform.reviewer_email.data,rating= addform.rating.data, review_text= addform.review_text.data, book_id= new_book.id, book= new_book)
            db.session.add(new_book)
            db.session.add(new_review)
            db.session.commit()

        return redirect (url_for("home"))
    return render_template("add.html", form= addform)

@app.route("/review_page/<int:book_id>")
def review_page(book_id):
    book_selected= db.session.execute(db.select(Book).where(Book.id ==book_id)).scalar()
    book_reviews=  db.session.execute(db.select(Review).where(Review.book_id ==book_id)).scalars().all()
    return render_template("review.html", book= book_selected, reviews= book_reviews)
# ============================================================================================
if __name__=="__main__":
    app.run(debug=True)

# TODO: 3. calculate average rating per book object
# TODO: 4. store all the reviewers email, name and rating per review
# TODO: 5. show all the reviews available per book
# ckeditor in review
# stop writing after 2000 words