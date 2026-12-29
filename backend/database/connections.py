import psycopg
from psycopg.rows import dict_row
from pymongo import MongoClient

from backend.config import settings

URL = settings.DATABASE_URL
client = MongoClient(settings.MONGO_URI, serverSelectionTimeoutMS=4000)
mongo = client[settings.MONGO_DB]


def connect():
    return psycopg.connect(URL, row_factory=dict_row)
