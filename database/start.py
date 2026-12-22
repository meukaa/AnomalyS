import os
import secrets
import subprocess
from pathlib import Path


DATABASE_DIR = Path(__file__).resolve().parent
PASSWORD_BYTES = 32


def create_env_file(path):
    # Создаём файл с доступом только для владельца, сохраняя существующий пароль.
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return

    with os.fdopen(fd, "w", encoding="utf-8") as file:
        password = secrets.token_hex(PASSWORD_BYTES)
        file.write(f"POSTGRES_PASSWORD={password}\n")


def main():
    create_env_file(DATABASE_DIR / ".env")
    command = ["docker", "compose", "up", "-d", "--wait"]
    subprocess.run(command, cwd=DATABASE_DIR, check=True)


if __name__ == "__main__":
    main()
