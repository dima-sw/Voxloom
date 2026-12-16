# Local API

Start the server with Start.cmd. Browse the OpenAPI schema at http://127.0.0.1:8765/openapi.json. Browser clients need the same origin. The API is intended for use on the same machine.

Submit `POST /api/tts` with JSON containing `text`, plus a `model` and `language`. The response is a job. Poll `GET /api/jobs/{id}` until completion. The result includes an audio URL. Use `POST /api/jobs/{id}/cancel` to cancel. Voice design uses `POST /api/voices/design` with a style description. The OpenAPI schema documents multipart consent fields, the pronunciation dictionary, export controls and the rest of the production endpoints.
