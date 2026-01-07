from flask import Flask
from flask_sqlalchemy import SQLAlchemy

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = "mysql+pymysql://root:root@localhost:3306/movie_db"
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False  # optional but recommended
db = SQLAlchemy(app)

class Movie(db.Model):
    __tablename__ = 'movies'  # match your MySQL table name
    id = db.Column(db.Integer, primary_key=True)
    tmdb_id = db.Column(db.Integer)
    title = db.Column(db.String(255), nullable=False)
    tags = db.Column(db.Text)
    poster_url = db.Column(db.String(500))
