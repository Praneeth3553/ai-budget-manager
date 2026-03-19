import os


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-change-me")
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # SQLite database in instance/ folder
    BASE_DIR = os.path.abspath(os.path.dirname(__file__))
    INSTANCE_DIR = os.path.join(BASE_DIR, "instance")
    os.makedirs(INSTANCE_DIR, exist_ok=True)
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URI",
        f"sqlite:///{os.path.join(INSTANCE_DIR, 'budget_manager.sqlite')}",
    )

    # Keep forms simple for this project; JSON endpoints won't use CSRF anyway.
    WTF_CSRF_ENABLED = False

    MAX_CONTENT_LENGTH = int(os.environ.get("MAX_CONTENT_LENGTH", 5 * 1024 * 1024))

    BASE_UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
    PROFILE_IMAGE_DIR = os.path.join(BASE_UPLOAD_DIR, "profile_images")
    os.makedirs(BASE_UPLOAD_DIR, exist_ok=True)
    os.makedirs(PROFILE_IMAGE_DIR, exist_ok=True)

