import os

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

load_dotenv()

# echo=True prints the SQL the ORM generates (handy for the video)
engine = create_engine(os.environ["DATABASE_URL"], echo=False)
SessionLocal = sessionmaker(bind=engine)
