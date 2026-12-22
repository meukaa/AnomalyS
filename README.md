# Запуск AnomalyS

Установите Python 3.12 и Docker Desktop с Docker Compose. Запустите Docker Desktop и дождитесь готовности Docker. Откройте терминал в корне репозитория.

## Первый запуск

Создайте и активируйте виртуальное окружение.

**macOS и Linux**

```bash
python3.12 -m venv .venv
source .venv/bin/activate
```

**Windows (PowerShell)**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Установите зависимости.

```bash
python -m pip install -r python-release/requirements.txt
```

## Запуск базы данных и сайта

При повторном запуске откройте Docker Desktop и активируйте окружение в корне репозитория второй командой для своей системы.

```bash
python database/start.py
cd python-release
python -m streamlit run app.py
```

При первом запуске скрипт создаёт `database/.env` с паролем, а PostgreSQL загружает учебные данные. Сохраните этот файл для повторных запусков.

Откройте [http://localhost:8501](http://localhost:8501). Для учебной базы должен быть свободен порт `5433`.
