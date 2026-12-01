// In development the Vite proxy forwards /api to the local backend (VITE_API_URL is empty).
// In production (Vercel) set VITE_API_URL to the Render backend address.
const API_URL = (import.meta.env.VITE_API_URL || "").replace(/\/+$/, "");
const BASE = API_URL + "/api";
const KEY_STORAGE = "documind_access_key";
const OFFLINE =
  "Cannot reach the server. If this is the free demo, it may still be waking up. Please try again in a minute.";

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

export function getAccessKey() {
  try {
    return localStorage.getItem(KEY_STORAGE) || "";
  } catch {
    return "";
  }
}

export function setAccessKey(key) {
  try {
    if (key) localStorage.setItem(KEY_STORAGE, key);
    else localStorage.removeItem(KEY_STORAGE);
  } catch {
    /* storage unavailable */
  }
}

function authHeaders(extra = {}) {
  const key = getAccessKey();
  return key ? { ...extra, "X-Access-Key": key } : extra;
}

function notifyAuthRequired() {
  window.dispatchEvent(new Event("documind-auth-required"));
}

function errorMessage(data, status) {
  const detail = data && data.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length) {
    return detail.map((e) => e.msg || "Invalid input").join("; ");
  }
  return `Request failed (${status})`;
}

async function request(method, path, body) {
  let res;
  try {
    res = await fetch(BASE + path, {
      method,
      headers: authHeaders(body !== undefined ? { "Content-Type": "application/json" } : {}),
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError(OFFLINE, 0);
  }
  let data = null;
  try {
    data = await res.json();
  } catch {
    data = null;
  }
  if (res.status === 401) notifyAuthRequired();
  if (!res.ok) throw new ApiError(errorMessage(data, res.status), res.status);
  return data;
}

export const api = {
  get: (path) => request("GET", path),
  post: (path, body) => request("POST", path, body ?? {}),
  put: (path, body) => request("PUT", path, body ?? {}),
  del: (path) => request("DELETE", path),
};

export function qs(params) {
  const sp = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") sp.append(key, value);
  });
  const text = sp.toString();
  return text ? `?${text}` : "";
}

// Wake-up and login check. Waits as long as the free server needs to wake up.
export async function pingServer() {
  let res;
  try {
    res = await fetch(`${BASE}/ping`, { headers: authHeaders() });
  } catch {
    throw new ApiError(OFFLINE, 0);
  }
  if (!res.ok) throw new ApiError(`The server responded with an error (${res.status}).`, res.status);
  return res.json();
}

export function uploadFiles(files, onProgress) {
  return new Promise((resolve, reject) => {
    const form = new FormData();
    files.forEach((f) => form.append("files", f));
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${BASE}/documents/upload`);
    const key = getAccessKey();
    if (key) xhr.setRequestHeader("X-Access-Key", key);
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable && onProgress) onProgress(Math.round((e.loaded / e.total) * 100));
    };
    xhr.onload = () => {
      let data = null;
      try {
        data = JSON.parse(xhr.responseText);
      } catch {
        data = null;
      }
      if (xhr.status === 401) notifyAuthRequired();
      if (xhr.status >= 200 && xhr.status < 300) resolve(data);
      else reject(new ApiError(errorMessage(data, xhr.status), xhr.status));
    };
    xhr.onerror = () => reject(new ApiError(OFFLINE, 0));
    xhr.send(form);
  });
}