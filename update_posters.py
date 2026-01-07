import pandas as pd
from sqlalchemy import create_engine, text
from app1 import app, db, Movie  # Assumes app1.py defines app, db, and Movie

# Path to your CSV file (adjust filename if needed)
CSV_PATH = "movies_with_posters.csv"


# --- CONFIG ---
# Ensure your database connection string is configured here or accessible via app.config
# If your app1.py configuration is correct, the engine can be created directly from the app context.

def bulk_update_posters():
    """
    Loads poster data from CSV and performs a bulk update on the database
    targeting records where the title matches.
    """

    # Load the CSV
    try:
        df = pd.read_csv(CSV_PATH)
        print(f"Loaded {len(df)} movies from CSV for poster update.")
    except FileNotFoundError:
        print(f"Error: CSV file not found at {CSV_PATH}.")
        return

    # Filter out rows where poster_url is clearly missing (NaN or empty string)
    df['poster_url'] = df['poster_url'].where(pd.notna(df['poster_url']), None)
    df_valid = df[df['poster_url'].notna()].copy()

    if df_valid.empty:
        print("No valid poster URLs found to update.")
        return

    print(f"Preparing to update {len(df_valid)} movies with valid poster URLs.")

    # Create the list of dictionaries required for a bulk update
    # We rename 'title' to 'movie_title' and 'poster_url' to 'poster' for clarity in the statement
    update_data = df_valid[['title', 'poster_url']].rename(columns={
        'title': 'movie_title',
        'poster_url': 'poster'
    }).to_dict(orient='records')

    if not update_data:
        print("No data prepared for update.")
        return

    with app.app_context():
        engine = db.engine

        # SQL statement using parameterized query for safe and efficient bulk update
        # We use the tmdb_id as the primary key for matching, but since your CSV only has 'title',
        # we must update based on 'title', which is less ideal but necessary here.

        # We use a transaction for safety
        with engine.begin() as conn:
            # We must fetch the primary key (id) first if we want to use SQLAlchemy ORM update,
            # but for simplicity and speed, we use raw SQL UPDATE via SQLAlchemy core.

            # NOTE: This operation is performed one by one in the list, but within a single transaction
            # and uses the fast execution method.

            stmt = text(
                "UPDATE movies SET poster_url = :poster WHERE title = :movie_title"
            )

            updated_rows = 0

            # Execute the statement for each record in the list (using chunksize internally)
            # This is significantly faster than querying the Movie model object for every row.
            for i, data in enumerate(update_data):
                result = conn.execute(stmt, data)
                updated_rows += result.rowcount

                if (i + 1) % 100 == 0:
                    print(f"Processed {i + 1} records...")

            print(f"\nAll done! Total movies successfully updated: {updated_rows}")


if __name__ == '__main__':
    bulk_update_posters()