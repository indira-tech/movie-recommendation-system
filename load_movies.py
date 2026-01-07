# load_movies.py
import os, json
import pandas as pd
# Import 'text' is required to execute raw SQL commands (SET FOREIGN_KEY_CHECKS)
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

# ---------- CONFIG ----------
MYSQL_USER = "movie_user"
MYSQL_PASSWORD = "your_password_here"  # MUST BE CHANGED
MYSQL_HOST = "localhost"
MYSQL_PORT = 3306
MYSQL_DB = "movie_db"

MOVIES_CSV_PATH = "tmdb_5000_movies.csv"
CREDITS_CSV_PATH = "tmdb_5000_credits.csv"


# ---------- HELPERS ----------
def extract_names_from_json_str(s, key='name'):
    """Extracts all names/values from a JSON string column for comprehensive TF-IDF tags."""
    try:
        if pd.isna(s) or s == "[]":
            return ""
        arr = json.loads(s.replace("'", '"'))
        names = [d.get(key, '') for d in arr if isinstance(d, dict)]
        return " ".join(names)
    except Exception:
        return ""


def extract_top_n(s, key='name', n=3):
    """Extracts top N names for concise display."""
    try:
        if pd.isna(s) or s == "[]":
            return "N/A"
        arr = json.loads(s.replace("'", '"'))
        names = [d.get(key, '') for d in arr if isinstance(d, dict)]
        return ", ".join(names[:n])
    except Exception:
        return "N/A"


def get_director(x):
    """Extracts the Director's name from the crew JSON string."""
    try:
        if pd.isna(x) or x == "[]":
            return "N/A"
        for i in json.loads(x.replace("'", '"')):
            if i.get('job') == 'Director':
                return i.get('name', 'N/A')
        return "N/A"
    except Exception:
        return "N/A"


def prepare_dataframe(movies_path, credits_path):
    # 1. Load DataFrames
    movies_df = pd.read_csv(movies_path)
    credits_df = pd.read_csv(credits_path)

    credits_df.rename(columns={'movie_id': 'id'}, inplace=True)

    # 2. Merge DataFrames on 'id'
    df = pd.merge(movies_df, credits_df, on='id', suffixes=('_movie', '_credit'))

    # Fix the KeyError: 'title' by explicitly naming the column we want
    if 'title_movie' in df.columns:
        df.rename(columns={'title_movie': 'title'}, inplace=True)
        if 'title_credit' in df.columns:
            df.drop(columns=['title_credit'], inplace=True)

    df.rename(columns={'id': 'tmdb_id'}, inplace=True)

    # 3. Process Data for Tags and Display
    df['genres_parsed'] = df['genres'].apply(extract_names_from_json_str)
    df['keywords_parsed'] = df['keywords'].apply(extract_names_from_json_str)
    df['cast_parsed'] = df['cast'].apply(extract_names_from_json_str)
    df['crew_parsed'] = df['crew'].apply(extract_names_from_json_str)

    df['cast_display'] = df['cast'].apply(lambda x: extract_top_n(x, key='name', n=3))
    df['crew_display'] = df['crew'].apply(get_director)

    # 4. Final Cleanup and Tag Creation
    df['overview'] = df['overview'].fillna("")
    df['tagline'] = df['tagline'].fillna("")
    df['title'] = df['title'].fillna("")

    df['tags'] = (
            df['title'] + " " + df['genres_parsed'] + " " + df['keywords_parsed'] + " " +
            df['overview'] + " " + df['tagline'] + " " + df['cast_parsed'] + " " + df['crew_parsed']
    ).str.lower()

    # 5. Select final columns and prepare for DB insertion
    final_cols = [
        'tmdb_id', 'title', 'tags', 'overview',
        'cast_display', 'crew_display'
    ]

    if 'poster_url' in df.columns:
        final_cols.append('poster_url')

    out = df[final_cols].rename(columns={
        'cast_display': 'cast',
        'crew_display': 'crew'
    })

    out = out.drop_duplicates(subset=['title']).reset_index(drop=True)
    return out


# ---------- MAIN ----------
def main():
    engine = create_engine(
        f"mysql+pymysql://{MYSQL_USER}:{MYSQL_PASSWORD}@{MYSQL_HOST}:{MYSQL_PORT}/{MYSQL_DB}?charset=utf8mb4")

    if not os.path.exists(MOVIES_CSV_PATH) or not os.path.exists(CREDITS_CSV_PATH):
        print(
            f"Error: Required CSV files not found. Ensure '{MOVIES_CSV_PATH}' and '{CREDITS_CSV_PATH}' are in your project root.")
        return

    df = prepare_dataframe(MOVIES_CSV_PATH, CREDITS_CSV_PATH)
    print("Prepared dataframe shape:", df.shape)

    if 'poster_url' not in df.columns:
        df['poster_url'] = None
        print("Note: 'poster_url' column was missing, added with None values. Run fetch_posters.py later to populate.")

    try:
        # --- START TEMPORARY FOREIGN KEY DISABLE BLOCK ---
        with engine.connect() as conn:
            # Disable foreign key checks to allow DROP TABLE movies despite dependencies
            conn.execute(text("SET FOREIGN_KEY_CHECKS = 0;"))
            conn.commit()

            # This executes DROP TABLE, CREATE TABLE, and INSERT data
            df.to_sql('movies', conn, if_exists='replace', index=False, chunksize=500, method='multi')

            # Re-enable foreign key checks
            conn.execute(text("SET FOREIGN_KEY_CHECKS = 1;"))
            conn.commit()

        print("Inserted movies into DB successfully.")
        print("The 'movies' table has been rebuilt with Overview, Cast, and Crew data.")

    except SQLAlchemyError as e:
        print("Error inserting to DB:", e)


if __name__ == "__main__":
    main()