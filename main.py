from flask import Flask, render_template, redirect, url_for
from flask_bootstrap import Bootstrap5
from flask_wtf import FlaskForm
from wtforms import StringField, SubmitField, RadioField, EmailField, TextAreaField
from wtforms.validators import DataRequired, Email
import os
from dotenv import load_dotenv
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from flask_sqlalchemy import SQLAlchemy
from typing import List
from sqlalchemy import Integer, String, Float, ForeignKey, DateTime, Boolean 
load_dotenv()
# ---------------------------------------- CONFIG ----------------------------------------
app= Flask(__name__)
Bootstrap5(app)
app.config["SECRET_KEY"] = os.getenv("CSRF_KEY")

# ---------------------------------------- DATABASE ----------------------------------------
class Base(DeclarativeBase):
    pass

app.config['SQLALCHEMY_DATABASE_URI'] = "sqlite:///bookbees.db"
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
# ---------------------------------------- ROUTES ----------------------------------------
class AddForm(FlaskForm):
    title= StringField("Title", validators= [DataRequired()])
    author= StringField("Author", validators= [DataRequired()])
    rating= RadioField("Rating", validate_choice=True, choices= [1,2,3,4,5])
    genre= StringField("Genre", validators= [DataRequired()])
    review_text= TextAreaField("Review", validators= [DataRequired()])
    reviewer_email= EmailField("Email", validators=[DataRequired(), Email()])
    submit= SubmitField("Submit")

# ---------------------------------------- ROUTES ----------------------------------------
@app.route("/")
def home():
    result = db.session.execute(db.select(Book).order_by(Book.id))
    all_books = result.scalars()
    return render_template("index.html", books= all_books)

@app.route("/add", methods= ['POST','GET'])
def add():
    addform= AddForm()
    if addform.validate_on_submit():
        review_book= db.session.execute(db.select(Book).where(Book.title == addform.title.data)).scalar()
        if review_book:
            new_review = Review(email=addform.reviewer_email.data,rating=addform.rating.data,review_text=addform.review_text.data,book=review_book)
            db.session.add(new_review)
            db.session.flush()
            review_book.rating = db.session.query(db.func.avg(Review.rating)).filter(Review.book_id == review_book.id).scalar()
            db.session.commit()
        else:
            new_book = Book(title=addform.title.data, author=addform.author.data,genre=addform.genre.data , rating=addform.rating.data)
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
