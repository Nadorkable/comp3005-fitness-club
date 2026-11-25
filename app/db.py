import os

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

load_dotenv()

# echo=True prints the SQL the ORM generates (handy for the video)
engine = create_engine(os.environ["DATABASE_URL"], echo=False)
# expire_on_commit=False: objects (like the logged-in user) keep their loaded
# values after a commit, so the menus don't re-query the database for them.
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
