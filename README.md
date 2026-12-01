# LangChain AI Agent Studio

Plateforme de création, configuration et test d'agents IA avec **LangChain**, **Google AI Studio (Gemini)**, **FastAPI**, **PostgreSQL** et **React + TypeScript**.

## Architecture (Clean Architecture)

### Backend (`backend/app/`)
- `domain/` : Entités métier, Value Objects (`AVAILABLE_GEMINI_MODELS`), exceptions et interfaces (Ports) sans dépendance externe.
- `application/` : Cas d'usage (Use Cases), DTOs et orchestration applicative.
- `infrastructure/` : Implémentations concrètes — PostgreSQL/SQLAlchemy, `GeminiKeyPool` (rotation & failover sur 10 clés), LangChain (`langchain-google-genai`) & outils.
- `presentation/` : Routes FastAPI, schémas Pydantic HTTP, streaming SSE et injection de dépendances.

### Frontend (`frontend/src/`)
- `domain/` : Types et modèles métier TypeScript.
- `application/` : Hooks / cas d'usage côté client.
- `infrastructure/` : Client HTTP/SSE vers l'API FastAPI.
- `presentation/` : Composants UI, pages (Agent Studio, Playground, Pool Monitor).
