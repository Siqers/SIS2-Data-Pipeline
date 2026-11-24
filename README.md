# SIS 2 · USGS Earthquake Data Pipeline

Учебный проект для курса Data Collection & Preparation в КБТУ. Источник — USGS Earthquake Catalog. Порядок обработки — GeoJSON → Kafka → Pandera → Pandas/NumPy → SQLite и EDA.

## Установка

Из корня репозитория, с Python 3.11 и Docker Compose:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
```

## Kafka и topic

Если `sis2-kafka` уже запущен и слушает `localhost:9092`, переходите к команде создания topic. Для новой установки:

```bash
docker compose up -d kafka
docker compose logs -f kafka
```

После запуска брокера выйдите из просмотра логов через Ctrl+C и выполните:

```bash
docker exec sis2-kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 \
  --create --if-not-exists --topic sis2-data --partitions 1 --replication-factor 1
docker exec sis2-kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 \
  --describe --topic sis2-data
```

Compose использует Apache Kafka 4.1.2 в режиме KRaft. Порт доступен на loopback, сообщения переживают пересоздание контейнера благодаря именованному тому.

## Компоненты и полный pipeline

```bash
# Запрос к USGS через requests и сохранение полного ответа в data/live_data.json
python -m src.api_client

# Отдельный Kafka Producer для сохранённого снимка
python -m src.producer --snapshot data/raw_data.json --manifest data/kafka_run.json

# Отдельный Kafka Consumer для запуска из файла manifest
python -m src.consumer --manifest data/kafka_run.json

# Полная обработка зафиксированного снимка для воспроизведения отчёта
python main.py

# Свежие данные с отдельной БД и графиками
python main.py --live --database data/live_output.db --figures figures/live
```

Параметр `--snapshot PATH` позволяет обработать другой сохранённый ответ. Для каждой публикации Producer генерирует UUID и сохраняет подтверждённые Kafka номера partition/offset. Consumer читает эти позиции, проверяет ключ запуска и завершает чтение после получения всех ожидаемых сообщений или выходит с ошибкой по таймауту. Повторный вызов Consumer с тем же manifest намеренно воспроизводит именно этот запуск. Полный pipeline сравнивает десериализованные записи с исходными.

`data/raw_data.json` — сохранённый снимок проекта. Live-запуск сохраняет новый ответ в `data/live_data.json`. Файлы `verification.json`, `kafka_run.json` и CSV-диагностика обновляются при каждом запуске. Метрики отчёта относятся к фиксированному снимку. Для просмотра этих же метрик после live-запуска повторите `python main.py`.

## Проверка SQLite, графики и отчёт

```bash
sqlite3 -readonly data/output.db "SELECT COUNT(*), COUNT(DISTINCT event_id), MIN(event_time), MAX(event_time) FROM events;"
sqlite3 -readonly data/output.db "SELECT event_type, COUNT(*) FROM events GROUP BY event_type ORDER BY event_type;"
sqlite3 -readonly data/output.db "PRAGMA integrity_check;"
python -m src.analysis --database data/output.db --figures figures
python -m json.tool data/verification.json
python report/build_report.py
```

В каждом прогоне загрузчик дважды передаёт один и тот же набор данных в SQLite без удаления базы. Он сравнивает все столбцы всех строк, отсортированных по ключу, и проверяет SHA-256 и число записей после каждой загрузки. Второй вызов UPSERT должен изменить ноль строк. Если база уже содержит события других снимков, общий размер таблицы может превышать число событий текущего запуска.

Диагностика валидации хранится в `data/validation_errors.csv`. Три намеренно испорченные копии проверяются отдельно и записывают ошибки в `data/validation_test_errors.csv`. Они не входят в метрики USGS и не поступают в загрузчик.

- [Словарь данных](docs/data_dictionary.md)
- [Разбор файлов и 20 вопросов для защиты](docs/study_guide_ru.md)
- [Англоязычный учебный PDF-отчёт](report/project_report.pdf)
