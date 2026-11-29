# SIS 2 · Paris 2024 Olympic Medal Data Pipeline

Учебный проект по Data Collection & Preparation в КБТУ. Пайплайн собирает медальный зачёт Парижа 2024 из HTML и показатели за тот же год из World Bank API. Объединённые записи проходят через Kafka, затем Pandera, Pandas/NumPy и SQLite. В конце строятся три графика.

- [HTML-таблица медалей](https://en.wikipedia.org/wiki/2024_Summer_Olympics_medal_table)
- [World Bank API — население](https://api.worldbank.org/v2/country/all/indicator/SP.POP.TOTL?date=2024&format=json)
- [World Bank API — ВВП на душу населения](https://api.worldbank.org/v2/country/all/indicator/NY.GDP.PCAP.CD?date=2024&format=json)

## Установка и запуск

Из корня репозитория с Python 3.11 и Docker Compose:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
docker compose up -d kafka
docker exec sis2-kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 \
  --create --if-not-exists --topic sis2-paris-2024 --partitions 1 --replication-factor 1
python main.py
```

По умолчанию используется сохранённый снимок `data/raw_data.json`. В нём хранятся извлечённые строки медальной таблицы и наблюдения обоих индикаторов World Bank. Для нового сбора и отдельных файлов SQLite и графиков:

```bash
python main.py --live --database data/live_output.db --figures figures/live
```

Этапы можно запускать отдельно:

```bash
python -m src.api_client
python -m src.producer --snapshot data/raw_data.json --manifest data/kafka_run.json
python -m src.consumer --manifest data/kafka_run.json
python -m src.analysis --database data/output.db --figures figures/analysis
```

Consumer читает подтверждённые Kafka позиции из manifest, проверяет ключ прогона и возвращает записи в исходном порядке. SQLite хранит команды текущего снимка. При повторной записи UPSERT должен изменить ноль строк. CSV с реальными ошибками и отдельный CSV с намеренно испорченными контрольными строками обновляются при каждом прогоне.

## Проверка и отчёт

```bash
sqlite3 -readonly data/output.db 'SELECT team, gold, silver, bronze, total FROM paris_2024_medals ORDER BY total DESC LIMIT 10;'
sqlite3 -readonly data/output.db 'PRAGMA integrity_check;'
python -m json.tool data/verification.json
python main.py
python report/build_report.py
```

Перед сборкой PDF повторите запуск на фиксированном снимке, если последним был запуск с `--live`. Генератор сверяет контрольные суммы снимка и графиков с метриками прогона.

- [Словарь данных](docs/data_dictionary.md)
- [Разбор пайплайна для защиты](docs/study_guide_ru.md)
- [Отчёт на английском](report/project_report.pdf)
