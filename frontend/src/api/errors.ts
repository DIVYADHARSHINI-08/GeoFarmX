import axios from "axios";

export class ApiError extends Error {
  readonly status: number | null;
  readonly code: string;

  constructor(
    message: string,
    status: number | null,
    code: string
  ) {
    super(message);

    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

export function normalizeApiError(
  error: unknown
): ApiError {
  if (error instanceof ApiError) {
    return error;
  }

  if (!axios.isAxiosError(error)) {
    return new ApiError(
      "An unexpected application error occurred.",
      null,
      "UNKNOWN_ERROR"
    );
  }

  if (error.code === "ERR_CANCELED") {
    return new ApiError(
      "The request was cancelled.",
      null,
      "REQUEST_CANCELLED"
    );
  }

  if (
    error.code === "ECONNABORTED" ||
    error.code === "ETIMEDOUT"
  ) {
    return new ApiError(
      "The request timed out. Please try again.",
      null,
      "REQUEST_TIMEOUT"
    );
  }

  if (!error.response) {
    return new ApiError(
      "Unable to connect to the GeoFarmX server.",
      null,
      "NETWORK_ERROR"
    );
  }

  const status = error.response.status;

  switch (status) {
    case 400:
      return new ApiError(
        "The request could not be processed.",
        status,
        "BAD_REQUEST"
      );

    case 401:
      return new ApiError(
        "Authentication required or credentials invalid.",
        status,
        "UNAUTHORIZED"
      );

    case 403:
      return new ApiError(
        "You do not have permission to perform this action.",
        status,
        "FORBIDDEN"
      );

    case 404:
      return new ApiError(
        "The requested resource was not found.",
        status,
        "NOT_FOUND"
      );

    case 409:
      return new ApiError(
        "The request conflicts with an existing resource.",
        status,
        "CONFLICT"
      );

    case 422:
      return new ApiError(
        "Please check the submitted information.",
        status,
        "VALIDATION_ERROR"
      );

    case 429:
      return new ApiError(
        "Too many requests. Please try again later.",
        status,
        "RATE_LIMITED"
      );

    default:
      return new ApiError(
        status >= 500
          ? "The GeoFarmX server encountered an error."
          : "The request could not be completed.",
        status,
        status >= 500
          ? "SERVER_ERROR"
          : "HTTP_ERROR"
      );
  }
}