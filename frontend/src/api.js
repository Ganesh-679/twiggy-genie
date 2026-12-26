export async function request(path, token, method = "GET", body) {
  const response = await fetch("/api/" + path, {
    method,
    headers: {
      ...(token ? { Authorization: "Bearer " + token } : {}),
      ...(body ? { "Content-Type": "application/json" } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    const d = payload?.detail;
    const message = Array.isArray(d)
      ? d.map((i) => i.loc.at(-1) + " — " + i.msg).join(" · ")
      : typeof d === "string"
        ? d
        : "Request failed (" +
          response.status +
          "). Check the backend on port 8010.";
    throw Object.assign(new Error(message), { status: response.status });
  }
  return payload;
}
