# httpbin gateway

Асинхронний шлюз до httpbin: Python 3.12, FastAPI, httpx.

### Запуск

```powershell
docker compose up --build -d
```

Сервіс: <http://localhost:8000>, документація: <http://localhost:8000/docs>.
httpbin локальний. Інший upstream задається змінною `UPSTREAM_URL`

### Зупинка

```powershell
docker compose down
```

### Приклади запитів

bash (Linux, macOS, Git Bash):

```powershell
# JSON GET: query передається далі, у відповідь додається "patched": true
curl.exe "http://localhost:8000/get?foo=bar&a=1&a=2"

# JSON POST: довільний JSON; у відповіді "form", "origin" і "json"
curl.exe -X POST http://localhost:8000/post -H "Content-Type: application/json" -d '{\"foo\": \"bar\"}'

# HTML: окреме слово "so" замінене на "#so#"
curl.exe http://localhost:8000/html

# Стрімінг байтів
curl.exe -N http://localhost:8000/stream/50000 --output bytes.bin
```

Локальний httpbin віддає не більше 102400 байтів, навіть якщо `n` більше.

### Помилки

| Ситуація | Відповідь |
|---|---|
| з'єднання з upstream не вдалося, він повернув не-2xx або неочікуване тіло | 502 |
| upstream не з'єднався чи не відповів за відведений час (так буде й із зупиненим контейнером httpbin) | 504 |
| у шлюзу немає вільного з'єднання з upstream | 503 |
| тіло POST не є JSON, `n` від'ємне або не ціле число | 422 |
| тіло POST більше за 1 МіБ | 413 |

Тіло помилки: `{"detail": "..."}`.

Якщо upstream обриває відповідь посеред стріму, статус 200 уже відправлений і змінити його не можна.
Тому шлюз розриває з'єднання: клієнт отримує помилку, а не обрізане тіло, схоже на повне.

### Тести та лінтер

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pytest
ruff check .
ruff format --check .
```
