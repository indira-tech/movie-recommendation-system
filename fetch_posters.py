import pandas as pd
import requests
from concurrent.futures import ThreadPoolExecutor, as_completed
import time
from sqlalchemy import create_engine, text

# --- CONFIG ---
API_KEY = "8af890f627a6d6f56ad11e0df74ca998"
CSV_FILE = "tmdb_5000_movies.csv"
OUTPUT_CSV = "movies_with_posters.csv"
THREADS = 10  # number of concurrent requests

# MySQL config (optional, for direct update)
DB_URI = "mysql+pymysql://root:root@localhost:3306/movie_db"


# --- FUNCTIONS ---
def get_poster(title):
    """Fetch poster URL for a given movie title from TMDB"""
    try:
        url = f"https://api.themoviedb.org/3/search/movie?api_key={API_KEY}&query={title}"
        response = requests.get(url, timeout=5).json()
        results = response.get("results")
        if results:
            poster_path = results[0].get("poster_path")
            if poster_path:
                return f"https://image.tmdb.org/t/p/w500{poster_path}"
    except Exception as e:
        print(f"Error fetching {title}: {e}")
    return ""


# --- LOAD CSV ---
df = pd.read_csv(CSV_FILE)
if "poster_url" not in df.columns:
    df["poster_url"] = ""


# --- THREAD WORKER ---
def fetch_and_update(i, title):
    poster = get_poster(title)
    df.at[i, "poster_url"] = poster
    return i, title, poster


# --- CONCURRENT EXECUTION ---
start_time = time.time()
with ThreadPoolExecutor(max_workers=THREADS) as executor:
    futures = [executor.submit(fetch_and_update, i, row["title"]) for i, row in df.iterrows()]

    for idx, future in enumerate(as_completed(futures), 1):
        i, title, poster = future.result()
        print(f"{idx}/{len(df)}: {title} -> {poster}")

        # save every 100 movies
        if idx % 100 == 0:
            df.to_csv(OUTPUT_CSV, index=False)
            print(f"Saved progress at movie {idx}")

# final save
df.to_csv(OUTPUT_CSV, index=False)
print(f"All done! Total time: {time.time() - start_time:.2f} seconds")

# --- OPTIONAL: Update MySQL directly ---
update_db = input("Update MySQL directly? (y/n): ").lower()
if update_db == "y":
    engine = create_engine(DB_URI)
    with engine.begin() as conn:
        for i, row in df.iterrows():
            if row["poster_url"]:
                stmt = text("UPDATE movies SET poster_url=:poster WHERE title=:title")
                conn.execute(stmt, {"poster": row["poster_url"], "title": row["title"]})
    print("Database updated successfully!")
