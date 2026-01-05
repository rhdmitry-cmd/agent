import json
from pathlib import Path
from typing import Any, Dict, List

import sys
from pathlib import Path

from dotenv import load_dotenv

# Добавляем корень проекта в sys.path для импорта
BASE_PROJECT_DIR = Path(__file__).resolve().parent.parent
if str(BASE_PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_PROJECT_DIR))

import agent.tools as agent_tools
from api_client import ProxyAPIClient


BASE_DIR = Path(__file__).resolve().parent


def load_env() -> None:
    """Загрузить переменные окружения из .env."""
    env_path = BASE_DIR / ".env"
    # Также позволяем .env в корне проекта
    if not env_path.exists():
        env_path = BASE_DIR.parent / ".env"
    load_dotenv(dotenv_path=env_path, override=False)


def get_proxy_client() -> ProxyAPIClient:
    """Создать/получить клиента ProxyAPI."""
    return ProxyAPIClient()


def call_llm(messages: List[Dict[str, str]]) -> str:
    """
    Синхронный вызов LLM через ProxyAPIClient (внутри async).
    """
    import asyncio

    client = get_proxy_client()

    async def _run() -> str:
        resp = await client.chat_completion(messages)
        return resp or ""

    return asyncio.run(_run())


def get_tool_specs() -> Dict[str, Dict[str, Any]]:
    """Описание доступных инструментов для выбора моделью."""
    return {
        "web_search": {
            "func": agent_tools.web_search,
            "description": "Поиск информации в интернете через DuckDuckGo.",
        },
        "http_get": {
            "func": agent_tools.http_get,
            "description": "HTTP GET запрос по URL.",
        },
        "http_post": {
            "func": agent_tools.http_post,
            "description": "HTTP POST запрос по URL с телом запроса.",
        },
        "read_file": {
            "func": agent_tools.read_file,
            "description": "Чтение файла по указанному пути.",
        },
        "write_file": {
            "func": agent_tools.write_file,
            "description": "Запись текста в файл по указанному пути.",
        },
        "run_command": {
            "func": agent_tools.run_command,
            "description": "Выполнение безопасной терминальной команды.",
        },
        "get_weather": {
            "func": agent_tools.get_weather,
            "description": "Получение текущей погоды по названию города.",
        },
        "get_crypto_price": {
            "func": agent_tools.get_crypto_price,
            "description": "Получение курса криптовалюты по названию монеты и валюты.",
        },
    }


def choose_tool(user_input: str) -> Dict[str, Any]:
    """
    Попросить модель выбрать инструмент.

    Модель должна вернуть JSON: {"tool": <name or "none">, "tool_input": <string or object>}.
    """
    tool_specs = get_tool_specs()
    tools_description = "\n".join(
        f"- {name}: {spec['description']}" for name, spec in tool_specs.items()
    )

    system_message = (
        "Ты управляешь набором инструментов и должен выбрать ОДИН лучший инструмент или 'none', "
        "если достаточно просто ответить текстом без вызова инструментов.\n"
        "Отвечай строго в формате JSON: {\"tool\": <string>, \"tool_input\": <string>} "
        "и без какого-либо дополнительного текста."
    )
    user_message = (
        f"Запрос пользователя: {user_input}\n\n"
        f"Доступные инструменты:\n{tools_description}\n\n"
        f"Если вопрос о погоде, выбирай get_weather.\n"
        f"Если вопрос о криптовалюте, выбирай get_crypto_price.\n"
        f"Если нужен поиск информации в интернете, выбирай web_search.\n"
        f"Если работа с файлами — read_file / write_file.\n"
        f"Если нужно выполнить команду терминала — run_command.\n"
        f"Если нужно просто объяснить что-то и не вызывать внешние инструменты — выбери tool = \"none\"."
    )

    content = call_llm(
        [
            {"role": "system", "content": system_message},
            {"role": "user", "content": user_message},
        ]
    )
    try:
        data = json.loads(content)
        if not isinstance(data, dict):
            raise ValueError("JSON is not an object")
        tool_name = data.get("tool", "none")
        tool_input = data.get("tool_input", "")
    except Exception:
        # Фоллбек: без инструмента
        tool_name = "none"
        tool_input = ""

    return {"tool": tool_name, "tool_input": tool_input}


def run_tool(tool_name: str, tool_input: Any) -> str:
    """Вызвать указанный инструмент и вернуть строковый результат."""
    tool_specs = get_tool_specs()
    if tool_name not in tool_specs or tool_name == "none":
        return ""
    func = tool_specs[tool_name]["func"]
    try:
        # Для простоты считаем, что инструмент принимает одну строку или dict
        if isinstance(tool_input, dict):
            return str(func(**tool_input))
        else:
            return str(func(str(tool_input)))
    except TypeError:
        # Если сигнатура не совпала, пробуем вызвать без аргументов
        try:
            return str(func())
        except Exception as e:
            return f"Ошибка при вызове инструмента {tool_name}: {e}"
    except Exception as e:
        return f"Ошибка при вызове инструмента {tool_name}: {e}"


def generate_final_answer(user_input: str, tool_name: str, tool_result: str) -> str:
    """Сгенерировать финальный ответ пользователю, учитывая результат инструмента (если он был)."""
    if tool_name == "none" or not tool_result:
        messages = [
            {"role": "system", "content": "Ответь на запрос пользователя на русском языке, понятно и структурированно."},
            {"role": "user", "content": user_input},
        ]
    else:
        messages = [
            {
                "role": "system",
                "content": "Тебе передан результат работы инструмента. Используй его, чтобы дать понятный ответ на русском языке.",
            },
            {
                "role": "user",
                "content": f"Запрос пользователя: {user_input}\n\nРезультат инструмента ({tool_name}):\n{tool_result}",
            },
        ]
    content = call_llm(messages)
    return str(content).strip()


def summarize_dialogue(user_input: str, agent_output: str) -> str:
    """Получить краткое резюме диалога (один шаг запрос-ответ)."""
    messages = [
        {
            "role": "system",
            "content": "Сделай очень короткое резюме этого шага диалога на русском языке.",
        },
        {
            "role": "user",
            "content": f"Пользователь: {user_input}\nАссистент: {agent_output}",
        },
    ]
    content = call_llm(messages)
    return content.strip() if isinstance(content, str) else "Шаг диалога: см. детали в истории."


def process_user_input(raw_input: str) -> str:
    """
    Обработать запрос пользователя с помощью агента и сохранить резюме в memory.json.

    Возвращает текст ответа ассистента.
    """
    load_env()

    # 1) Выбор инструмента
    choice = choose_tool(raw_input)
    tool_name = choice.get("tool", "none")
    tool_input = choice.get("tool_input", "")

    # 2) Вызов инструмента (если выбран)
    tool_result = run_tool(tool_name, tool_input)

    # 3) Генерация финального ответа
    answer = generate_final_answer(raw_input, tool_name, tool_result)

    # Сохранение резюме в долговременную память
    summary = summarize_dialogue(raw_input, answer)
    entry: Dict[str, Any] = {
        "user": raw_input,
        "assistant": answer,
        "summary": summary,
    }
    agent_tools.append_memory_entry(entry)

    return answer


__all__ = ["build_agent", "process_user_input"]


