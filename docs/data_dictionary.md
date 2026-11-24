# Словарь данных

Единица наблюдения — событие в каталоге USGS. В `data/raw_data.json` хранится полная исходная коллекция GeoJSON. Валидатор извлекает перечисленные поля, а SQLite хранит одну строку на `event_id`.

| SQLite | JSON-источник | Тип | Правило или смысл |
|---|---|---|---|
| `event_id` | `id` | TEXT, PK | Буквы ASCII, цифры, дефис или подчёркивание. |
| `magnitude` | `properties.mag` | REAL | Магнитуда от −5 до 10. Отрицательные значения допустимы. |
| `magnitude_type` | `properties.magType` | TEXT | Шкала магнитуды, например `ml`, `md`, `mb`. Пропуск заменяется на `unknown`. |
| `event_type` | `properties.type` | TEXT | Категория из учебного списка в `validator.py`, например `earthquake`, `explosion`. |
| `status` | `properties.status` | TEXT | `automatic` или `reviewed`. |
| `network` | `properties.net` | TEXT | Буквенно-цифровой код сети, в нижнем регистре. |
| `place` | `properties.place` | TEXT | Описание местоположения. Пробелы нормализуются, пропуск заменяется на `Unknown`. |
| `event_time` | `properties.time` | TEXT (UTC) | Миллисекунды Unix → дата с UTC → ISO 8601 с суффиксом Z. |
| `updated_time` | `properties.updated` | TEXT (UTC) | Аналогично `event_time`. Время обновления должно быть не раньше времени события. |
| `longitude` | `geometry.coordinates[0]` | REAL | Долгота в градусах, от −180 до 180. |
| `latitude` | `geometry.coordinates[1]` | REAL | Широта в градусах, от −90 до 90. |
| `depth_km` | `geometry.coordinates[2]` | REAL | Глубина в км, от −15 до 800 в учебной схеме. Отрицательная глубина допустима. |
| `relative_amplitude` | `10 ** magnitude` | REAL | Безразмерная величина, иллюстрирующая логарифмическую шкалу. |
| `depth_class` | `depth_km` | TEXT | `shallow` при глубине < 70, `intermediate` при 70 ≤ глубине < 300, иначе `deep`. |

Границы и допустимые категории — правила этого прототипа. Даты проверяются в диапазоне с 1900-01-01 по текущее время плюс сутки.

[USGS Earthquake Catalog API](https://earthquake.usgs.gov/fdsnws/event/1/) · [USGS GeoJSON Summary Format](https://earthquake.usgs.gov/earthquakes/feed/v1.0/geojson.php)
