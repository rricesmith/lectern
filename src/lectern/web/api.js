/* Fetch wrapper: JSON in and out; failures become ApiError with a message fit for a toast, and
   `detail`, the server's own message, when it sent one. */
export class ApiError extends Error {
  constructor(status, message, detail) {
    super(message);
    this.status = status;
    this.detail = detail || null;
  }
}

export async function getJSON(path) {
  const r = await fetch(path, { headers: { Accept: "application/json" }, cache: "no-store" });
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw new ApiError(r.status, body.error || "HTTP " + r.status);
  return body;
}

export async function postJSON(path, body) {
  let r;
  try {
    r = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  } catch (e) {
    throw new ApiError(0, "Save failed — is the server still running?");
  }
  const data = await r.json().catch(() => ({}));
  if (r.status === 409) {
    throw new ApiError(409, "The thread file changed on disk — reload before commenting.",
                       data.error);
  }
  if (!r.ok) throw new ApiError(r.status, "Save failed: " + (data.error || r.status), data.error);
  return data;
}

export function toast(message) {
  const t = document.createElement("div");
  t.className = "toast";
  t.textContent = message;
  document.body.appendChild(t);
  setTimeout(() => t.remove(), 6000);
}

export const api = { get: getJSON, post: postJSON };
