import sys
from pathlib import Path

# Добавляем корень проекта в sys.path для корректных импортов
BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from agent.agent import process_user_input


def main() -> None:
    print("Локальный AI-агент запущен. Введите запрос (или 'exit' / 'выход' для выхода).")
    try:
        while True:
            try:
                user_input = input("\n>> ").strip()
            except EOFError:
                break

            if not user_input:
                continue
            if user_input.lower() in {"exit", "выход", "quit"}:
                print("Выход из агента.")
                break

            try:
                answer = process_user_input(user_input)
                print("\nОтвет агента:")
                print(answer)
            except Exception as e:
                print(f"\nОшибка при обработке запроса: {e}", file=sys.stderr)
    except KeyboardInterrupt:
        print("\nПрервано пользователем.")


if __name__ == "__main__":
    main()


