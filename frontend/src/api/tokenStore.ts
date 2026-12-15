type TokenClearListener = (
  reason?: string
) => void;

let accessToken: string | null = null;

const clearListeners =
  new Set<TokenClearListener>();

export function setAccessToken(
  token: string
): void {
  const normalizedToken = token.trim();

  if (!normalizedToken) {
    throw new Error(
      "Access token cannot be empty."
    );
  }

  accessToken = normalizedToken;
}

export function getAccessToken():
  string | null {
  return accessToken;
}

export function hasAccessToken(): boolean {
  return accessToken !== null;
}

export function clearAccessToken(
  reason?: string
): void {
  if (accessToken === null) {
    return;
  }

  accessToken = null;

  for (const listener of clearListeners) {
    listener(reason);
  }
}

export function subscribeToTokenClear(
  listener: TokenClearListener
): () => void {
  clearListeners.add(listener);

  return () => {
    clearListeners.delete(listener);
  };
}

export function invalidateAccessToken(
  expectedToken: string,
  reason?: string
): boolean {
  if (accessToken !== expectedToken) {
    return false;
  }

  clearAccessToken(reason);

  return true;
}