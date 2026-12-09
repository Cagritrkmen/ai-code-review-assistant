import os


def database_url() -> str:
    password = os.environ["DB_PASSWORD"]
    return f"postgresql://app:{password}@db:5432/app"
