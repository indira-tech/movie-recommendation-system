import os
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, flash, g
from werkzeug.security import generate_password_hash, check_password_hash
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, login_user, logout_user, login_required, current_user, UserMixin
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel
from sqlalchemy import func, text

# ---------- CONFIG ----------
# IMPORTANT: Replace "your_password_here" with your actual MySQL password
MYSQL_USER = "movie_user"
MYSQL_PASSWORD = "your_password_here"
MYSQL_HOST = "localhost"
MYSQL_PORT = 3306
MYSQL_DB = "movie_db"

SECRET_KEY = os.environ.get("FLASK_SECRET", "dev-secret-key")

app = Flask(__name__)
app.config['SECRET_KEY'] = SECRET_KEY
app.config['SQLALCHEMY_DATABASE_URI'] = (
    f"mysql+pymysql://{MYSQL_USER}:{MYSQL_PASSWORD}@{MYSQL_HOST}:{MYSQL_PORT}/{MYSQL_DB}?charset=utf8mb4"
)
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'


# ---------- MODELS ----------
class User(UserMixin, db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Movie(db.Model):
    __tablename__ = 'movies'
    id = db.Column(db.Integer, primary_key=True)
    tmdb_id = db.Column(db.Integer)
    title = db.Column(db.String(255), nullable=False)
    tags = db.Column(db.Text)
    poster_url = db.Column(db.String(500))
    overview = db.Column(db.Text)
    cast = db.Column(db.Text)
    crew = db.Column(db.Text)


class Rating(db.Model):
    __tablename__ = 'ratings'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    movie_id = db.Column(db.Integer, db.ForeignKey('movies.id', ondelete='CASCADE'), nullable=False)
    rating = db.Column(db.SmallInteger, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Favorite(db.Model):
    __tablename__ = 'favorites'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    movie_id = db.Column(db.Integer, db.ForeignKey('movies.id', ondelete='CASCADE'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class SearchHistory(db.Model):
    __tablename__ = 'search_history'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    query = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


# ---------- LOGIN ----------
@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


# ---------- RECOMMENDER SETUP ----------
with app.app_context():
    db.create_all()
    print("Loading movies into memory for TF-IDF...")
    # MODIFICATION: Include 'poster_url' in the initial DataFrame load
    movies_df = pd.read_sql_table('movies', con=db.engine)[['id', 'title', 'tags', 'poster_url']].fillna('')
    movies_df['tags'] = movies_df['tags'].astype(str)
    tfidf = TfidfVectorizer(stop_words='english', max_features=5000)
    tfidf_matrix = None
    cosine_sim = None
    title_to_index = pd.Series(dtype='int64')

    if len(movies_df) > 0:
        try:
            tfidf_matrix = tfidf.fit_transform(movies_df['tags'])
            cosine_sim = linear_kernel(tfidf_matrix, tfidf_matrix)
            title_to_index = pd.Series(movies_df.index, index=movies_df['title'].str.lower()).drop_duplicates()
        except ValueError:
            print("Warning: TF-IDF fit failed. Check data consistency.")


def recommend_titles(query_title, n=5):
    if cosine_sim is None:
        return []

    key = query_title.lower()
    if key not in title_to_index:
        matches = [t for t in movies_df['title'].str.lower() if key in t]
        if matches:
            key = matches[0]
        else:
            return []

    # Handle cases where multiple titles map to the same index (though duplicates were dropped)
    idx = title_to_index[key]
    if isinstance(idx, pd.Series):
        idx = idx.iloc[0]

    sim_scores = list(enumerate(cosine_sim[idx]))
    sim_scores = sorted(sim_scores, key=lambda x: x[1], reverse=True)
    sim_scores = sim_scores[1:n + 1]
    movie_indices = [i[0] for i in sim_scores]

    # MODIFICATION: Include 'poster_url' in the returned dictionary
    return movies_df.iloc[movie_indices][['id', 'title', 'poster_url']].to_dict(orient='records')


# ---------- ROUTES ----------
@app.before_request
def load_current_user():
    g.user = current_user


@app.route('/')
def index():
    # --- NEW: Lockout for unauthenticated users ---
    if not current_user.is_authenticated:
        # Render the locked-down welcome page
        return render_template('index.html',
                               query='',
                               history=[],
                               results=[],
                               is_locked=True  # Flag for template logic
                               )
    # --- END NEW ---

    query = request.args.get('q', '')
    show_all = request.args.get('all_results', '0') == '1'

    results = []
    history = []

    # This block now only runs IF the user is authenticated (checked above)
    history = db.session.scalars(
        db.select(SearchHistory)
        .where(SearchHistory.user_id == current_user.id)
        .order_by(SearchHistory.created_at.desc())
        .limit(10)
    ).all()

    total_count = 0

    if query:
        sh = SearchHistory(user_id=current_user.id, query=query)
        db.session.add(sh)
        db.session.commit()

        base_query = Movie.query.filter(Movie.title.ilike(f"%{query}%")).order_by(Movie.title)
        total_count = base_query.count()

        if show_all:
            results = base_query.limit(50).all()
        else:
            results = base_query.limit(5).all()

    return render_template('index.html',
                           results=results,
                           query=query,
                           history=history,
                           show_all=show_all,
                           total_count=total_count,
                           current_count=len(results),
                           is_locked=False  # User is authenticated
                           )


@app.route('/recommend', methods=['GET', 'POST'])
@login_required  # Only authenticated users can access this route
def recommend_route():
    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        if not title:
            flash("Please enter a movie title to get recommendations.")
            return redirect(url_for('index'))

        movie = Movie.query.filter(Movie.title.ilike(f"%{title}%")).first()
        recs = recommend_titles(title, n=5)

        return render_template('recommend.html', recs=recs, title=title, movie=movie)
    return redirect(url_for('index'))


@app.route('/movie/<int:movie_id>', methods=['GET', 'POST'])
def movie_page(movie_id):
    movie = Movie.query.get_or_404(movie_id)
    user_rating = None
    is_fav = False

    # Calculate Average Rating
    avg_rating_tuple = db.session.query(func.avg(Rating.rating)).filter(Rating.movie_id == movie_id).one()
    avg_rating = avg_rating_tuple[0]

    if current_user.is_authenticated:
        user_rating_obj = Rating.query.filter_by(user_id=current_user.id, movie_id=movie_id).first()
        if user_rating_obj:
            user_rating = user_rating_obj.rating
        is_fav = Favorite.query.filter_by(user_id=current_user.id, movie_id=movie_id).first() is not None

    if request.method == 'POST':
        if not current_user.is_authenticated:
            flash("You must login to rate or favorite movies.")
            return redirect(url_for('login'))

        # ⭐ Save rating
        if 'rating' in request.form:
            try:
                val = int(request.form.get('rating'))
                if val < 1 or val > 10:
                    raise ValueError()
            except ValueError:
                flash("Invalid rating. Use 1–10.")
                return redirect(url_for('movie_page', movie_id=movie_id))

            existing = Rating.query.filter_by(user_id=current_user.id, movie_id=movie_id).first()
            if existing:
                existing.rating = val
            else:
                r = Rating(user_id=current_user.id, movie_id=movie_id, rating=val)
                db.session.add(r)
            db.session.commit()
            flash("Rating saved.")
            return redirect(url_for('movie_page', movie_id=movie_id))

        # ❤️ Toggle favorite
        if 'toggle_fav' in request.form:
            fav = Favorite.query.filter_by(user_id=current_user.id, movie_id=movie_id).first()
            if fav:
                db.session.delete(fav)
                flash("Removed from favorites.")
            else:
                f = Favorite(user_id=current_user.id, movie_id=movie_id)
                db.session.add(f)
                flash("Added to favorites.")
            db.session.commit()
            return redirect(url_for('movie_page', movie_id=movie_id))

    # ✅ Pass movie details, user status, and average rating to template
    return render_template('movie.html', movie=movie, user_rating=user_rating, is_fav=is_fav, avg_rating=avg_rating)


@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '').strip()
        if not username or not password:
            flash("Provide username and password.")
            return redirect(url_for('register'))
        if User.query.filter_by(username=username).first():
            flash("Username already taken.")
            return redirect(url_for('register'))
        new = User(username=username, password_hash=generate_password_hash(password))
        db.session.add(new)
        db.session.commit()
        flash("Registered. Please log in.")
        return redirect(url_for('login'))
    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '').strip()
        user = User.query.filter_by(username=username).first()
        if user and check_password_hash(user.password_hash, password):
            login_user(user)
            flash("Logged in.")
            return redirect(url_for('index'))
        flash("Invalid credentials.")
        return redirect(url_for('login'))
    return render_template('login.html')


@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash("Logged out.")
    return redirect(url_for('index'))


@app.route('/profile')
@login_required
def profile():
    ratings = db.session.query(Rating, Movie).join(Movie, Rating.movie_id == Movie.id).filter(
        Rating.user_id == current_user.id).all()
    favorites = db.session.query(Favorite, Movie).join(Movie, Favorite.movie_id == Movie.id).filter(
        Favorite.user_id == current_user.id).all()
    history = db.session.scalars(
        db.select(SearchHistory)
        .where(SearchHistory.user_id == current_user.id)
        .order_by(SearchHistory.created_at.desc())
        .limit(50)
    ).all()
    return render_template('profile.html', ratings=ratings, favorites=favorites, history=history)


@app.route('/clear_history', methods=['POST'])
@login_required
def clear_history():
    db.session.execute(
        db.delete(SearchHistory).where(SearchHistory.user_id == current_user.id)
    )
    db.session.commit()
    flash("Search history cleared.")
    return redirect(url_for('profile'))


if __name__ == '__main__':
    app.run(debug=True)