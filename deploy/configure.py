"""Create a private Compose configuration without changing the local website's .env."""
from getpass import getpass
import os
from pathlib import Path
import secrets


def main():
    path = Path(__file__).resolve().parents[1] / '.env.docker'
    if path.exists():
        raise SystemExit('.env.docker 已存在；请编辑现有文件，不会覆盖密码。')
    password = getpass('新容器教师账号密码（12–128 字符）: ')
    if not 12 <= len(password) <= 128 or password != password.strip() or any(c in password for c in '\r\n'):
        raise SystemExit('密码长度或格式不符合要求。')
    if getpass('再次输入密码: ') != password:
        raise SystemExit('两次输入不同。')
    api_key = getpass('DeepSeek API Key（可留空，之后在 .env.docker 设置）: ').strip()
    if any(c in api_key for c in '\r\n'):
        raise SystemExit('API Key 不能包含换行。')
    # Compose preserves backslashes inside single quotes, including the awkward
    # backslash+quote combination. Double quotes plus explicit dollar escaping
    # round-trip all legal password characters instead of silently changing them.
    def quoted(value):
        return '"' + value.replace('\\', '\\\\').replace('"', '\\"').replace('$', '$$') + '"'
    config = {'MYSQL_PASSWORD': secrets.token_urlsafe(32), 'MYSQL_ROOT_PASSWORD': secrets.token_urlsafe(32),
              'JWT_SECRET': secrets.token_urlsafe(48), 'BOOTSTRAP_USERNAME': 'teacher',
              'BOOTSTRAP_NAME': '教师', 'BOOTSTRAP_PASSWORD': password, 'DEEPSEEK_API_KEY': api_key,
              'APP_BIND': '127.0.0.1', 'APP_PORT': '8080'}
    # Exclusive creation also avoids overwriting a file created during prompts;
    # on POSIX, only its owner may read these deployment credentials.
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, 'w', encoding='utf-8') as file:
        file.write('\n'.join(f'{key}={quoted(value)}' for key, value in config.items()) + '\n')
    print('已创建私密 .env.docker。运行：docker compose --env-file .env.docker up --build -d')


if __name__ == '__main__':
    main()
