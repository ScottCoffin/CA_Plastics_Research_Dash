// Public data may provide link targets. Reject browser URL normalization of unsafe input.
export function safeHttpUrl(value) {
  if (typeof value !== "string" || !/^https?:\/\/[^\s<>"'\\]+$/i.test(value) || /[\u0000-\u001f\u007f]/.test(value) || /^https?:\/\/[^/?#]*@/i.test(value)) return null;
  try {
    const url = new URL(value);
    return (url.protocol === "http:" || url.protocol === "https:") && url.hostname && !url.username && !url.password ? value : null;
  } catch {
    return null;
  }
}
