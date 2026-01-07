Movie Recommender App (Content-Based) - Files saved in: /mnt/data/movie_recommender_app

To run locally (on your machine):
1. Create a virtual environment (recommended) and install dependencies:
   python -m venv venv
   source venv/bin/activate   # Linux / macOS
   venv\Scripts\activate    # Windows PowerShell

   pip install flask scikit-learn pandas

2. Make directory structure expected by Flask:
   cd /mnt/data/movie_recommender_app
   mkdir templates
   move templates_index.html templates/index.html
   # On Windows PowerShell: Move-Item templates_index.html templates\index.html
   # On Linux/macOS: mv templates_index.html templates/index.html

3. Run the app:
   python app.py
   Then open http://127.0.0.1:5000 in your browser.

Notes:
- The simple recommender uses TF-IDF on combined text (title, genres, keywords, overview, tagline).
- No external API calls or poster images are used. To add posters, you can integrate TMDb API (requires API key).
- If a movie isn't found by exact title, the app will attempt a substring match.
