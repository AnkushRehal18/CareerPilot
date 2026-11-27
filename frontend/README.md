# CareerPilot Frontend

Next.js App Router UI for the CareerPilot FastAPI backend.

## Stack

- Next.js + TypeScript
- Tailwind CSS + shadcn/ui
- Axios + TanStack React Query

## Setup

```bash
cd ~/projects/AIjobs/frontend
cp .env.example .env.local
npm install
```

`.env.local` should contain:

```env
NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8010
```

## Run

Backend (terminal 1):

```bash
cd ~/projects/AIjobs/backend
source venv/bin/activate
uvicorn app.main:app --host 127.0.0.1 --port 8010
```

Frontend (terminal 2):

```bash
cd ~/projects/AIjobs/frontend
npm run dev
```

Open [http://localhost:3000](http://localhost:3000).

Use `localhost`, not `127.0.0.1`, in the browser. The backend CORS allowlist defaults to `http://localhost:3000`.
