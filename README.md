# 🐝 BookBees

> Book worms are outdated, join the BookBees.

BookBees is a small Flask web app where readers share ratings and reviews of the books they love. Each book gets a card on the home page, and every book has its own page listing all the reviews written about it. Reviews are written in a rich-text editor, and a book's rating is the average of all its reviews.

## Features

- **Browse books**: the home page shows every reviewed book as a card with its genre and average rating.
- **Book pages**: click a card to see the book's author, genre, average rating and all reader reviews.
- **Add a review**: pick a 1–5 rating, write a review with a rich-text editor (bold, italic, headings, lists, quotes, links) and submit with your name and email. Only the name is ever shown on the site.
- **Smart title search**: as you type a title, a dropdown suggests books that already exist (keyboard and mouse supported). Choosing one auto-fills and locks the author and genre, so you only add your rating and review.
- **New books on the fly**: if the title doesn't exist yet, you add the author and genre and the book is created with your review.
- **Video reviews**: each book page has a Video Reviews section. Readers upload an MP4 or WebM (up to 100 MB and 5 minutes) with a 1–5 rating and an optional caption (50 characters max) through `/add_video`.
- **Approval**: new videos stay hidden until the admin approves them on the password-protected `/admin` page, where videos can also be deleted.
- **Live average rating**: every new review, and every approved video, recalculates the book's rating.
- **Word limit**: reviews are capped at 2,000 words, with a live counter in the editor and a server-side check.
- **Safe HTML**: review HTML is sanitised with `bleach` (only a small set of tags, and links limited to `http`, `https` and `mailto`).
- **CSRF protection** on the form via Flask-WTF.

## Tech Stack
# 🐝 BookBees

> Book worms are outdated, join the BookBees.

BookBees is a small Flask web app where readers share ratings and reviews of the books they love. Each book gets a card on the home page, and every book has its own page listing all the reviews written about it. Reviews are written in a rich-text editor, and a book's rating is the average of all its reviews. Readers have accounts, and every reader has a public profile page that collects everything they have submitted.

## Features

- **Browse books**: the home page shows every reviewed book as a card with its genre and average rating.
- **Book pages**: click a card to see the book's author, genre, average rating and all reader reviews.
- **User accounts**: sign up with a username, email and password, and log in with either your username or your email. Passwords are stored hashed, never in plain text.
- **Public profiles**: every account has a page at `/u/<username>` listing all of that person's written reviews and videos. Reviewer names on book pages link to it.
- **Add a review** (login required): pick a 1–5 rating and write a review with a rich-text editor (bold, italic, headings, lists, quotes, links). It is saved to your account.
- **Smart title search**: as you type a title, a dropdown suggests books that already exist (keyboard and mouse supported). Choosing one auto-fills and locks the author and genre, so you only add your rating and review.
- **New books on the fly**: if the title doesn't exist yet, you add the author and genre and the book is created with your review.
- **Video reviews** (login required): each book page has a Video Reviews section. Readers upload an MP4 or WebM (up to 100 MB and 5 minutes) with a 1–5 rating and an optional caption (50 characters max) through `/add_video`.
- **Approval**: new videos stay hidden until the admin approves them on the password-protected `/admin` page, where videos and reviews can also be deleted. On a profile, the owner sees their own pending videos (marked "Waiting for approval"); visitors only see approved ones.
- **Live average rating**: every new review, and every approved video, recalculates the book's rating.
- **Word limit**: reviews are capped at 2,000 words, with a live counter in the editor and a server-side check.
- **Safe HTML**: review HTML is sanitised with `bleach` (only a small set of tags, and links limited to `http`, `https` and `mailto`).
- **CSRF protection** on every form via Flask-WTF.

## Tech Stack

| Layer | Tools |
|---|---|
| Backend | Python, Flask |
| Accounts | Flask-Login (sessions), Werkzeug password hashing |
| Forms & validation | Flask-WTF, WTForms, email-validator |
| Database | PostgreSQL (Neon), SQLAlchemy 2.0, Flask-SQLAlchemy, pg8000 driver |
| Video storage | Cloudinary (the database only stores each video's URL) |
| Sanitising | bleach |
| Frontend | Jinja2 templates, Bootstrap-Flask, custom CSS, CKEditor 5 (CDN), vanilla JS |

## Project Structure

```
BookBees/
├── main.py              # Flask app: config, models, forms, routes
├── requirements.txt
├── .gitignore
├── static/
│   ├── images/
│   │   └── hero.jpg     # home page hero image
│   ├── css/
│   │   └── title-autocomplete.css   # dropdown styles shared by both forms
│   └── js/
│       └── title-autocomplete.js    # title search dropdown shared by both forms
└── templates/
    ├── base.html        # layout, header (log in / profile link), footer and global styles
    ├── index.html       # home page with the book cards
    ├── add.html         # add-review form (CKEditor + title autocomplete)
    ├── add_video.html   # upload-a-video form
    ├── review.html      # single book page with its reviews and approved videos
    ├── register.html    # sign-up form
    ├── login.html       # log-in form
    ├── profile.html     # a person's public profile: their reviews and videos
    ├── admin_login.html # admin password page
    └── admin.html       # approve / delete videos, delete reviews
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
CLOUDINARY_URL=cloudinary://API_KEY:API_SECRET@CLOUD_NAME
ADMIN_PASSWORD=choose-a-strong-password
```

| Variable | Description |
|---|---|
| `CSRF_KEY` | Flask's secret key. It signs the CSRF tokens **and the login sessions**, so keep it secret and don't change it on a live site (everyone would be logged out). Generate one with `python -c "import secrets; print(secrets.token_hex(32))"`. |
| `DATABASE_URL` | The Postgres connection string (for Neon, copy it from the dashboard). The app rewrites it to use the `pg8000` driver and enables SSL itself. |
| `CLOUDINARY_URL` | Where uploaded videos are stored. Create a free account at [cloudinary.com](https://cloudinary.com) and copy the "API environment variable" from the dashboard. Without it the site works, but video uploads are switched off. |
| `ADMIN_PASSWORD` | Password for `/admin`. Without it nobody can log in to approve videos. |

### 4. Run the app

```bash
python main.py
```

Open <http://127.0.0.1:5000>. The `books`, `reviews`, `videos` and `users` tables are created automatically on first start. Approve uploaded videos at <http://127.0.0.1:5000/admin>.

> **Upgrading an existing database?** Nothing to do by hand. On start-up the app adds the columns that newer versions need (`reviews.name`, `books.cover_id`, `reviews.user_id`, `reviews.created_at`, `videos.user_id`) and creates the new `users` table. Existing reviews and videos are kept and show up as *guest* posts: they stay visible on the book pages exactly as before, but they are not linked to any profile.

## How It Works

- **Models**: `User` (username, lower-case username, email, password hash) has many `Review`s and `Video`s. `Book` (title, genre, author, average rating) also has many `Review`s (name, email, rating, review HTML, optional `user_id`) and many `Video`s (name, email, rating, caption, Cloudinary URL, approved flag, optional `user_id`).
- **Accounts** (`/register`, `/login`, `/logout`): usernames are 3–30 letters, numbers or underscores and are unique regardless of upper/lower case. Emails are stored in lower case and are never displayed. Passwords are 8–128 characters. A wrong username and a wrong password give the same message, and `?next=` only ever redirects to a page on this site.
- **Posting**: `/add` and `/add_video` need a logged-in user (anyone else is sent to the login page and brought back afterwards). The review or video is saved with the account's id; the username and email are also copied into the old `name` / `email` columns so the admin page keeps working.
- **Profiles** (`/u/<username>`): lists the person's written reviews (newest first, each linking to its book) and their videos, plus how many they have posted and the average rating they give. `/u/sara_k` redirects to the correctly capitalised address. Profiles are listed in `sitemap.xml` once they have a written review or an approved video.
- **Old guest posts**: reviews and videos made before accounts existed have no `user_id`. They keep showing the name that was typed, without a link.
- **Adding a review** (`/add`): the title is matched case-insensitively. If the book exists, the review is attached to it and the book's rating is recomputed as the average of its reviews and approved videos; the submitted author and genre are ignored. If it's new, author and genre are required and the book is created together with the review.
- **Adding a video** (`/add_video`): same book matching as above (a video can also create a new book). The file is checked (MP4/WebM by name and by its first bytes, at most 100 MB), sent to Cloudinary, and its length is checked against the 5 minute limit. The video is saved as *not approved*.
- **Approval** (`/admin`): after logging in with `ADMIN_PASSWORD` the admin sees pending videos and can approve or delete them. Approving makes the video visible and counts its rating towards the book's average; deleting also removes the file from Cloudinary. A book that exists only because of a deleted video is removed too, and a book stays off the home page until it has a written review or an approved video. The admin login is separate from user accounts.
- **Search endpoint** (`/search_books?q=...`): returns up to 8 matching books as JSON for the autocomplete dropdown (needs at least 2 characters).
- **Routes**: `/` (home), `/add` (review form), `/add_video` (video form), `/review_page/<book_id>` (book detail), `/register`, `/login`, `/logout` (POST), `/u/<username>` (profile), `/search_books` (JSON), `/admin/login`, `/admin`.

## Notes

- Book titles are limited to 50 characters and must be unique.
- There is no password reset or email verification yet (the app doesn't send email). Someone who forgets their password cannot recover the account on their own.
- Users cannot yet edit or delete their own posts; only the admin can remove reviews and videos.
- Video uploads pass through the Flask server on their way to Cloudinary, so the host must allow request bodies of about 100 MB and requests that last a few minutes (with gunicorn, use something like `--timeout 300`). Hosts with tiny request limits, such as most serverless platforms, are not a good fit.

## License

© 2026 BookBees. All rights reserved.
| Layer | Tools |
|---|---|
| Backend | Python, Flask |
| Forms & validation | Flask-WTF, WTForms, email-validator |
| Database | PostgreSQL (Neon), SQLAlchemy 2.0, Flask-SQLAlchemy, pg8000 driver |
| Video storage | Cloudinary (the database only stores each video's URL) |
| Sanitising | bleach |
| Frontend | Jinja2 templates, Bootstrap-Flask, custom CSS, CKEditor 5 (CDN), vanilla JS |

## Project Structure

```
BookBees/
├── main.py              # Flask app: config, models, forms, routes
├── requirements.txt
├── .gitignore
├── static/
│   ├── images/
│   │   └── hero.jpg     # home page hero image
│   ├── css/
│   │   └── title-autocomplete.css   # dropdown styles shared by both forms
│   └── js/
│       └── title-autocomplete.js    # title search dropdown shared by both forms
└── templates/
    ├── base.html        # layout, header, footer and global styles
    ├── index.html       # home page with the book cards
    ├── add.html         # add-review form (CKEditor + title autocomplete)
    ├── add_video.html   # upload-a-video form
    ├── review.html      # single book page with its reviews and approved videos
    ├── admin_login.html # admin password page
    └── admin.html       # approve / delete videos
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
CLOUDINARY_URL=cloudinary://API_KEY:API_SECRET@CLOUD_NAME
ADMIN_PASSWORD=choose-a-strong-password
```

| Variable | Description |
|---|---|
| `CSRF_KEY` | Flask's secret key, used for CSRF tokens. Generate one with `python -c "import secrets; print(secrets.token_hex(32))"`. |
| `DATABASE_URL` | The Postgres connection string (for Neon, copy it from the dashboard). The app rewrites it to use the `pg8000` driver and enables SSL itself. |
| `CLOUDINARY_URL` | Where uploaded videos are stored. Create a free account at [cloudinary.com](https://cloudinary.com) and copy the "API environment variable" from the dashboard. Without it the site works, but video uploads are switched off. |
| `ADMIN_PASSWORD` | Password for `/admin`. Without it nobody can log in to approve videos. |

### 4. Run the app

```bash
python main.py
```

Open <http://127.0.0.1:5000>. The `books`, `reviews` and `videos` tables are created automatically on first start. Approve uploaded videos at <http://127.0.0.1:5000/admin>.

> **Upgrading an older database?** `create_all()` only creates missing tables, it never adds columns to existing ones. Reviews now have a `name` column, so drop the old `reviews` and `books` tables in Neon (reviews first) and restart the app to recreate them.

## How It Works

- **Models**: `Book` (title, genre, author, average rating) has many `Review`s (name, email, rating, review HTML) and many `Video`s (name, email, rating, caption, Cloudinary URL, approved flag).
- **Adding a review** (`/add`): the title is matched case-insensitively. If the book exists, the review is attached to it and the book's rating is recomputed as the average of its reviews; the submitted author and genre are ignored. If it's new, author and genre are required and the book is created together with the review.
- **Adding a video** (`/add_video`): same book matching as above (a video can also create a new book). The file is checked (MP4/WebM by name and by its first bytes, at most 100 MB), sent to Cloudinary, and its length is checked against the 5 minute limit. The video is saved as *not approved*.
- **Approval** (`/admin`): after logging in with `ADMIN_PASSWORD` the admin sees pending videos and can approve or delete them. Approving makes the video visible and counts its rating towards the book's average; deleting also removes the file from Cloudinary. A book that exists only because of a deleted video is removed too, and a book stays off the home page until it has a written review or an approved video.
- **Search endpoint** (`/search_books?q=...`): returns up to 8 matching books as JSON for the autocomplete dropdown (needs at least 2 characters).
- **Routes**: `/` (home), `/add` (review form), `/add_video` (video form), `/review_page/<book_id>` (book detail), `/search_books` (JSON), `/admin/login`, `/admin`.

## Notes

- Book titles are limited to 50 characters and must be unique.
- Reviews and videos are not tied to user accounts. Each one stores the name and email entered with it, but only the name is displayed.
- Video uploads pass through the Flask server on their way to Cloudinary, so the host must allow request bodies of about 100 MB and requests that last a few minutes (with gunicorn, use something like `--timeout 300`). Hosts with tiny request limits, such as most serverless platforms, are not a good fit.

## License

© 2026 BookBees. All rights reserved.