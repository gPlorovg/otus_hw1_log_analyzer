# 📊 Nginx Log Analyzer

Утилита для анализа логов Nginx. Находит самый свежий лог-файл, парсит его, считает статистику по URL-адресам и генерирует HTML-отчёт.

---

## ✨ Возможности

- Автоматический поиск последнего лог-файла (по дате в имени)
- Поддержка обычных и gzip-сжатых логов (`.gz`)
- Генерация HTML-отчёта с таблицей статистики (сортировка, поиск)
- Пропуск уже обработанных файлов (проверка по размеру и дате изменения)
- Гибкая конфигурация через JSON-файл
- Логирование в stdout или файл (JSON или консольный формат)
- **Запуск через Docker**

---

## 📁 Структура проекта

```
.
├── log_analyzer.py        # Основной скрипт
├── report.html            # Шаблон HTML-отчёта
├── config.json            # Конфигурационный файл (по умолчанию)
├── nginx_logs/            # Директория с лог-файлами Nginx
└── analysis_reports/      # Директория для сохранения отчётов
```

---

## ⚙️ Конфигурация

Настройки задаются в JSON-файле. По умолчанию используется `config.json` из директории скрипта.

| Параметр              | По умолчанию        | Описание                                                       |
|-----------------------|---------------------|----------------------------------------------------------------|
| `LOG_DIR`             | `nginx_logs`        | Директория с лог-файлами Nginx                                 |
| `REPORT_DIR`          | `analysis_reports`  | Директория для сохранения отчётов                              |
| `REPORT_TEMPLATE`     | `report.html`       | Путь к шаблону HTML-отчёта                                     |
| `REPORT_SIZE`         | `1000`              | Количество URL-адресов в отчёте (топ по суммарному времени)    |
| `LOG_FILE`            | `""` (stdout)       | Путь к файлу логов скрипта (пусто — вывод в консоль)          |
| `MAX_PARSE_ERROR_RATE`| `0.5`               | Максимально допустимая доля ошибок парсинга (0.0–1.0)          |

Пример `config.json`:

```json
{
    "REPORT_SIZE": 100,
    "REPORT_DIR": "analysis_reports",
    "LOG_DIR": "nginx_logs",
    "LOG_FILE": ""
}
```

---

## 🚀 Запуск

### Требования

- Python 3.12+
- [uv](https://github.com/astral-sh/uv) (менеджер зависимостей)

### Установка зависимостей

```bash
make install
# или
uv sync
```

### Запуск скрипта

```bash
make run
# или
uv run python log_analyzer.py
```

С указанием пути к конфигурационному файлу:

```bash
uv run python log_analyzer.py --config /path/to/my_config.json
```

---

## 📋 Формат лог-файлов

Скрипт ожидает файлы с именем вида:

```
nginx-access-ui.log-YYYYMMDD
nginx-access-ui.log-YYYYMMDD.gz
```

Обрабатывается файл с **наибольшей датой** в имени.

Формат строки лога:

```
$remote_addr $remote_user $http_x_real_ip [$time_local] "$request" $status $body_bytes_sent "$http_referer" "$http_user_agent" "$http_x_forwarded_for" "$http_X_REQUEST_ID" "$http_X_RB_USER" $request_time
```

---

## 📈 Отчёт

HTML-отчёт сохраняется в `REPORT_DIR` под именем `report-YYYY.MM.DD.html`.

Отчёт содержит интерактивную таблицу со статистикой по URL-адресам:

| Поле         | Описание                                                              |
|--------------|-----------------------------------------------------------------------|
| `url`        | URL-адрес                                                             |
| `count`      | Количество запросов                                                   |
| `count_perc` | Доля запросов от общего числа (%)                                     |
| `time_sum`   | Суммарное время ответа (сек.)                                         |
| `time_perc`  | Доля суммарного времени от общего (%)                                 |
| `time_avg`   | Среднее время ответа (сек.)                                           |
| `time_max`   | Максимальное время ответа (сек.)                                      |
| `time_med`   | Медианное время ответа (сек.)                                         |

Если отчёт для данного лог-файла уже существует и файл не изменился — повторная обработка **пропускается**.

---

## 🧪 Тестирование

```bash
make test
# или
uv run python -m pytest tests.py
```

С отчётом о покрытии:

```bash
make test-cov
```

---

## 🐳 Docker

### Сборка образа для запуска

```bash
make docker-build
# или
docker build --target run -t log-analyzer-run .
```

### Запуск в контейнере
Важно: в конфиге должны быть указаны пути LOG_DIR: `nginx_logs`, REPORT_DIR: `analysis_reports`
```bash
make docker-run
# или
docker run --rm \
  -v $(pwd)/nginx_logs:/app/nginx_logs:ro \
  -v $(pwd)/analysis_reports:/app/analysis_reports \
  -v $(pwd)/config.json:/app/config.json:ro \
  log-analyzer-run
```

### Запуск тестов в контейнере

```bash
make docker-build MODE=test
make docker-test
# или
docker build --target test -t log-analyzer-test . && docker run --rm log-analyzer-test
```

---

## 🔍 Линтинг и проверка типов

```bash
make lint
# или
uv run ruff check .
uv run mypy .
```

---

## 📦 Зависимости

| Пакет       | Назначение                        |
|-------------|-----------------------------------|
| `structlog` | Структурированное логирование     |

> Dev-зависимости: `mypy`, `ruff`, `pytest`, `pytest-cov`, `pre-commit`
