// Stand-in for @kirocrew/app-sdk, used only by the standalone preview.
// The preview server serves the UI and the real backend on one origin (port 5288),
// so paths like /api/apps/ghostwater-nightwatch/sites resolve to http://127.0.0.1:5288/...
interface AppApi {
  get<T>(path: string): Promise<T>
  post<T>(path: string, body?: unknown): Promise<T>
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, init)
  if (!res.ok) throw new Error(`Request failed (${res.status})`)
  return (await res.json()) as T
}

const api: AppApi = {
  get: <T,>(path: string) => call<T>(path),
  post: <T,>(path: string, body?: unknown) =>
    call<T>(path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body ?? {}),
    }),
}

export function useAppApi(): AppApi {
  return api
}
