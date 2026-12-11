# 🐝 BookBees

> Book worms are outdated, join the BookBees.

BookBees is a small Flask web app where readers share ratings and reviews of the books they love. Each book gets a card on the home page, and every book has its own page listing all the reviews written about it. Reviews are written in a rich-text editor, and a book's rating is the average of all its reviews.

## Features

- **Browse books**: the home page shows every reviewed book as a card with its genre and average rating.
- **Book pages**: click a card to see the book's author, genre, average rating and all reader reviews.
- **Add a review**: pick a 1–5 rating, write a review with a rich-text editor (bold, italic, headings, lists, quotes, links) and submit with your email.
- **Smart title search**: as you type a title, a dropdown suggests books that already exist (keyboard and mouse supported). Choosing one auto-fills and locks the author and genre, so you only add your rating and review.
- **New books on the fly**: if the title doesn't exist yet, you add the author and genre and the book is created with your review.
- **Live average rating**: every new review recalculates the book's rating.
- **Word limit**: reviews are capped at 2,000 words, with a live counter in the editor and a server-side check.
- **Safe HTML**: review HTML is sanitised with `bleach` (only a small set of tags, and links limited to `http`, `https` and `mailto`).
- **CSRF protection** on the form via Flask-WTF.

## Tech Stack

| Layer | Tools |
|---|---|
| Backend | Python, Flask |
| Forms & validation | Flask-WTF, WTForms, email-validator |
| Database | PostgreSQL (Neon), SQLAlchemy 2.0, Flask-SQLAlchemy, pg8000 driver |
| Sanitising | bleach |
| Frontend | Jinja2 templates, Bootstrap-Flask, custom CSS, CKEditor 5 (CDN), vanilla JS |

## Project Structure

```
BookBees/
├── main.py              # Flask app: config, models, forms, routes
├── requirements.txt
├── .gitignore
├── static/
│   └── images/
│       └── hero.jpg     # home page hero image
└── templates/
    ├── base.html        # layout, header, footer and global styles
    ├── index.html       # home page with the book cards
    ├── add.html         # add-review form (CKEditor + title autocomplete)
    └── review.html      # single book page with its reviews
```

## Getting Started

### Prerequisites

- Python 3.9 or newer
- A PostgreSQL database. The app is set up for [Neon](https://neon.tech) (free tier works), but any Postgres database reachable over SSL will do.

### 1. Clone the repo

```bash
git clone https://github.com/qirathussain/BookBees.git
cd BookBees
```

### 2. Create a virtual environment and install dependencies

```bash
python -m venv venv

# macOS / Linux
source venv/bin/activate

# Windows
venv\Scripts\activate

pip install -r requirements.txt
```

### 3. Configure environment variables

Create a `.env` file in the project root (it is already git-ignored):

```env
CSRF_KEY=replace-with-a-long-random-string
DATABASE_URL=postgresql://USER:PASSWORD@HOST/DBNAME?sslmode=require
```

| Variable | Description |
|---|---|
| `CSRF_KEY` | Flask's secret key, used for CSRF tokens. Generate one with `python -c "import secrets; print(secrets.token_hex(32))"`. |
| `DATABASE_URL` | The Postgres connection string (for Neon, copy it from the dashboard). The app rewrites it to use the `pg8000` driver and enables SSL itself. |

### 4. Run the app

```bash
python main.py
```

Open <http://127.0.0.1:5000>. The `books` and `reviews` tables are created automatically on first start.

## How It Works

- **Models**: `Book` (title, genre, author, average rating) has many `Review`s (email, rating, review HTML, book).
- **Adding a review** (`/add`): the title is matched case-insensitively. If the book exists, the review is attached to it and the book's rating is recomputed as the average of its reviews; the submitted author and genre are ignored. If it's new, author and genre are required and the book is created together with the review.
- **Search endpoint** (`/search_books?q=...`): returns up to 8 matching books as JSON for the autocomplete dropdown (needs at least 2 characters).
- **Routes**: `/` (home), `/add` (form), `/review_page/<book_id>` (book detail), `/search_books` (JSON).

## Notes

- Book titles are limited to 50 characters and must be unique.
- Reviews are not tied to user accounts; they are identified only by the email entered with the review.

## License

© 2026 BookBees. All rights reserved.