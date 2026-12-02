"""Migrate and bootstrap a new container installation; never reset existing passwords."""
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)


def main():
    from sqlalchemy.engine import URL
    from sqlalchemy import select, text
    from sqlalchemy.orm import Session
    from alembic import command
    from alembic.config import Config
    from backend.database import make_engine
    from backend.models import User
    from backend.schemas import Login
    from pydantic import ValidationError
    from pwdlib import PasswordHash

    os.environ['DATABASE_URL'] = URL.create('mysql+pymysql', username=os.environ['DB_USER'],
        password=os.environ['DB_PASSWORD'], host=os.environ.get('DB_HOST', 'db'),
        port=int(os.environ.get('DB_PORT', '3306')), database=os.environ.get('DB_NAME', 'science_workbench'),
        query={'charset': 'utf8mb4'}).render_as_string(hide_password=False)
    engine = make_engine(os.environ['DATABASE_URL'])
    for attempt in range(30):
        try:
            with engine.connect() as connection:
                connection.execute(text('SELECT 1'))
            break
        except Exception:
            if attempt == 29:
                raise RuntimeError('数据库未就绪，请检查容器状态和私密配置。') from None
            time.sleep(2)
    command.upgrade(Config(str(ROOT / 'alembic.ini')), 'head')
    username = Login(username=os.environ.get('BOOTSTRAP_USERNAME', 'teacher'),
                     password='bootstrap-validation-only').username
    with Session(engine) as db:
        if db.scalar(select(User.id).where(User.username == username)) is None:
            password = os.environ.get('BOOTSTRAP_PASSWORD', '')
            try:
                Login(username=username, password=password)
            except ValidationError:
                # Pydantic's normal traceback includes input_value. Keep an
                # invalid deployment password out of container logs.
                raise RuntimeError('首次部署密码格式无效，请检查私密配置。') from None
            if len(password) < 12 or password.startswith('REPLACE_'):
                raise RuntimeError('首次部署需要设置至少12字符的教师密码。')
            db.add(User(username=username, name=os.environ.get('BOOTSTRAP_NAME', '教师')[:80],
                        password_hash=PasswordHash.recommended().hash(password)))
            db.commit()
            print('已创建本次部署的教师账号。', flush=True)
    engine.dispose()
    os.execvp(sys.executable, [sys.executable, '-m', 'uvicorn', 'backend.main:create_app', '--factory',
                             '--host', '0.0.0.0', '--port', '8000'])


if __name__ == '__main__':
    main()
