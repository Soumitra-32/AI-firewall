"""Print the Gemini models your API key can use. Reads GEMINI_API_KEY from backend/.env."""

import sys

from google import genai

from app.config import get_settings


def main() -> None:
    key = get_settings().gemini_api_key
    if key is None:
        sys.exit("Set GEMINI_API_KEY in backend/.env first.")
    for model in genai.Client(api_key=key.get_secret_value()).models.list():
        print(model.name)


if __name__ == "__main__":
    main()
