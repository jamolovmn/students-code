# Dasturlash Engine

Programming homework solver service for the [Students platform](https://students.jamolov.tech).

Stateless FastAPI worker — runs on an internal Docker network, not exposed publicly.
Laravel handles auth, payments, and rate limiting; this service only solves problems.

## Environment variables

Copy `.env.example` to `.env` and fill in your values:

| Variable | Default | Description |
|---|---|---|
| `GEMINI_API_KEY` | **required** | Google Gemini API key |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Model to use |
| `LOG_LEVEL` | `INFO` | Python log level |
| `DEFAULT_LANGUAGE` | `uz` | Output language (`uz` or `ru`) |
| `ENV` | `development` | Runtime environment |

## Run locally

```bash
cp .env.example .env
# edit .env and add your GEMINI_API_KEY
docker compose up --build
```

Service is available at `http://localhost:8001`.

## Run tests

```bash
pip install -r requirements.txt
pytest tests/
```

## API

- `GET /health` — liveness check
- `GET /health/ai` — verifies Gemini client can be instantiated

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

