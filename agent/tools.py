import json
import os
import subprocess
from pathlib import Path
from typing import Any, Dict, Optional

import requests
from duckduckgo_search import DDGS


BASE_DIR = Path(__file__).resolve().parent
MEMORY_FILE = BASE_DIR / "memory.json"


def ensure_memory_file() -> None:
    """Ensure that memory.json exists."""
    if not MEMORY_FILE.exists():
        MEMORY_FILE.write_text(json.dumps({"history": []}, ensure_ascii=False, indent=2), encoding="utf-8")


# ==========
# Memory I/O
# ==========

def load_memory() -> Dict[str, Any]:
    ensure_memory_file()
    with MEMORY_FILE.open("r", encoding="utf-8") as f:
        return json.load(f)


def append_memory_entry(entry: Dict[str, Any]) -> None:
    data = load_memory()
    data.setdefault("history", []).append(entry)
    MEMORY_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


# ==========
# Web Search
# ==========

def web_search(query: str, max_results: int = 5) -> str:
    """Поиск в интернете через DuckDuckGo."""
    with DDGS() as ddgs:
        results = list(ddgs.text(query, max_results=max_results))
    lines = []
    for r in results:
        title = r.get("title") or ""
        body = r.get("body") or ""
        url = r.get("href") or ""
        lines.append(f"- {title}\n{body}\n{url}")
    return "\n\n".join(lines) if lines else "Ничего не найдено."


# ================
# Generic HTTP API
# ================

def http_get(url: str, params: Optional[Dict[str, Any]] = None, headers: Optional[Dict[str, str]] = None) -> str:
    """Выполнить HTTP GET запрос и вернуть текст ответа."""
    resp = requests.get(url, params=params, headers=headers, timeout=20)
    try:
        resp.raise_for_status()
    except requests.HTTPError as e:
        return f"HTTP error: {e} | body: {resp.text}"
    content_type = resp.headers.get("Content-Type", "")
    if "application/json" in content_type:
        return json.dumps(resp.json(), ensure_ascii=False, indent=2)
    return resp.text


def http_post(url: str, data: Optional[Dict[str, Any]] = None, json_body: Optional[Dict[str, Any]] = None,
              headers: Optional[Dict[str, str]] = None) -> str:
    """Выполнить HTTP POST запрос и вернуть текст ответа."""
    resp = requests.post(url, data=data, json=json_body, headers=headers, timeout=20)
    try:
        resp.raise_for_status()
    except requests.HTTPError as e:
        return f"HTTP error: {e} | body: {resp.text}"
    content_type = resp.headers.get("Content-Type", "")
    if "application/json" in content_type:
        return json.dumps(resp.json(), ensure_ascii=False, indent=2)
    return resp.text


# =========
# File I/O
# =========

def read_file(path: str) -> str:
    """Прочитать файл из файловой системы."""
    try:
        p = Path(path)
        if not p.exists():
            return f"Файл не найден: {path}"
        return p.read_text(encoding="utf-8")
    except Exception as e:
        return f"Ошибка чтения файла {path}: {e}"


def write_file(path: str, content: str) -> str:
    """Записать файл в файловую систему (создаст директории при необходимости)."""
    try:
        p = Path(path)
        if p.is_dir():
            return f"Указан каталог, а не файл: {path}"
        if not p.parent.exists():
            p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        return f"Файл успешно записан: {path}"
    except Exception as e:
        return f"Ошибка записи файла {path}: {e}"


# ==================
# Terminal execution
# ==================

def run_command(command: str, timeout: int = 30) -> str:
    """
    Выполнить безопасную терминальную команду.

    Ограничения (минимальные для безопасности):
    - нет интерактивного ввода
    - ограниченный таймаут
    """
    try:
        completed = subprocess.run(
            command,
            shell=True,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        out = completed.stdout.strip()
        err = completed.stderr.strip()
        result = []
        if out:
            result.append(f"STDOUT:\n{out}")
        if err:
            result.append(f"STDERR:\n{err}")
        if not result:
            result.append(f"Команда выполнена с кодом {completed.returncode}, вывода нет.")
        return "\n\n".join(result)
    except subprocess.TimeoutExpired:
        return f"Команда превысила таймаут {timeout} секунд."
    except Exception as e:
        return f"Ошибка выполнения команды: {e}"


# ============
# Weather tool
# ============

GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
WEATHER_URL = "https://api.open-meteo.com/v1/forecast"


def get_city_coordinates(city: str) -> Optional[Dict[str, float]]:
    """Получить координаты города через Open-Meteo geocoding API."""
    params = {"name": city, "count": 1, "language": "ru", "format": "json"}
    resp = requests.get(GEOCODING_URL, params=params, timeout=15)
    resp.raise_for_status()
    data = resp.json()
    results = data.get("results") or []
    if not results:
        return None
    first = results[0]
    return {
        "latitude": first.get("latitude"),
        "longitude": first.get("longitude"),
        "name": first.get("name"),
        "country": first.get("country"),
    }


def get_weather(city: str) -> str:
    """
    Получить текущую погоду по названию города.

    Используется Open-Meteo:
    - сначала геокодирование города → координаты
    - затем запрос текущей погоды
    """
    try:
        coords = get_city_coordinates(city)
        if not coords:
            return f"Не удалось найти координаты для города '{city}'."

        params = {
            "latitude": coords["latitude"],
            "longitude": coords["longitude"],
            "current_weather": "true",
        }
        resp = requests.get(WEATHER_URL, params=params, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        current = data.get("current_weather")
        if not current:
            return f"Не удалось получить текущую погоду для города '{city}'."

        temp = current.get("temperature")
        windspeed = current.get("windspeed")
        weather_code = current.get("weathercode")

        return (
            f"Погода в городе {coords['name']}, {coords.get('country', '')}:\n"
            f"- Температура: {temp}°C\n"
            f"- Ветер: {windspeed} км/ч\n"
            f"- Код погоды: {weather_code} (см. описание на сайте Open-Meteo)"
        )
    except Exception as e:
        return f"Ошибка при получении погоды: {e}"


# ===================
# Crypto price (CoinGecko)
# ===================

COINGECKO_URL = "https://api.coingecko.com/api/v3/simple/price"


def get_crypto_price(coin: str, currency: str) -> str:
    """
    Получить курс криптовалюты через CoinGecko.

    Формат: get_crypto_price(\"bitcoin\", \"usd\") → строковое описание цены.
    """
    try:
        params = {
            "ids": coin.lower(),
            "vs_currencies": currency.lower(),
        }
        resp = requests.get(COINGECKO_URL, params=params, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        price = data.get(coin.lower(), {}).get(currency.lower())
        if price is None:
            return f"Не удалось получить цену для {coin} в {currency}."
        return f"Текущая цена {coin} в {currency}: {price}"
    except Exception as e:
        return f"Ошибка при получении цены криптовалюты: {e}"


__all__ = [
    "web_search",
    "http_get",
    "http_post",
    "read_file",
    "write_file",
    "run_command",
    "get_weather",
    "get_crypto_price",
    "load_memory",
    "append_memory_entry",
]


