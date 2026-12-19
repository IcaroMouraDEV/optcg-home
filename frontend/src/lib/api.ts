import type {
  ApiErrorEnvelope,
  CreateDeckRequest,
  DeckDetailDTO,
  FormatListResponse,
  ParseDecklistResponse,
  ParseErrorDTO,
} from "@/types/deck";

const DEFAULT_API_BASE_URL = "http://localhost:8000";

function getApiBaseUrl(): string {
  const configured = process.env.NEXT_PUBLIC_API_URL?.trim();
  if (!configured) {
    return DEFAULT_API_BASE_URL;
  }
  return configured.replace(/\/+$/, "");
}

export class ApiError extends Error {
  readonly status: number;
  readonly errorCode: string;
  readonly parseErrors: ParseErrorDTO[];
  readonly details: Record<string, unknown>;

  constructor(
    status: number,
    errorCode: string,
    message: string,
    parseErrors: ParseErrorDTO[] = [],
    details: Record<string, unknown> = {},
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.errorCode = errorCode;
    this.parseErrors = parseErrors;
    this.details = details;
  }
}

async function parseErrorResponse(response: Response): Promise<ApiError> {
  const fallbackMessage = `Request failed with HTTP ${response.status}.`;
  try {
    const body = (await response.json()) as Partial<ApiErrorEnvelope>;
    const errorCode =
      typeof body.error_code === "string"
        ? body.error_code
        : `HTTP_${response.status}`;
    const message =
      typeof body.message === "string" ? body.message : fallbackMessage;
    const parseErrors = Array.isArray(body.parse_errors)
      ? body.parse_errors
      : [];
    const details =
      body.details && typeof body.details === "object"
        ? (body.details as Record<string, unknown>)
        : {};
    return new ApiError(
      response.status,
      errorCode,
      message,
      parseErrors,
      details,
    );
  } catch {
    return new ApiError(response.status, `HTTP_${response.status}`, fallbackMessage);
  }
}

export async function getFormats(
  signal?: AbortSignal,
): Promise<FormatListResponse> {
  const response = await fetch(`${getApiBaseUrl()}/api/v1/formats`, {
    method: "GET",
    headers: { Accept: "application/json" },
    signal,
  });
  if (!response.ok) {
    throw await parseErrorResponse(response);
  }
  return (await response.json()) as FormatListResponse;
}

export async function parseDecklist(
  rawText: string,
  formatCode: string,
  signal?: AbortSignal,
): Promise<ParseDecklistResponse> {
  const response = await fetch(`${getApiBaseUrl()}/api/v1/decklists/parse`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
    },
    body: JSON.stringify({
      raw_text: rawText,
      format_code: formatCode,
    }),
    signal,
  });
  if (!response.ok) {
    throw await parseErrorResponse(response);
  }
  return (await response.json()) as ParseDecklistResponse;
}

export async function createDeck(
  payload: CreateDeckRequest,
  signal?: AbortSignal,
): Promise<DeckDetailDTO> {
  const response = await fetch(`${getApiBaseUrl()}/api/v1/decks`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
    },
    body: JSON.stringify(payload),
    signal,
  });
  if (!response.ok) {
    throw await parseErrorResponse(response);
  }
  return (await response.json()) as DeckDetailDTO;
}

export async function exportDeckVersion(
  deckId: string,
  versionNumber: number,
  signal?: AbortSignal,
): Promise<string> {
  const response = await fetch(
    `${getApiBaseUrl()}/api/v1/decks/${encodeURIComponent(deckId)}/versions/${versionNumber}/export`,
    {
      method: "GET",
      headers: { Accept: "text/plain" },
      signal,
    },
  );
  if (!response.ok) {
    throw await parseErrorResponse(response);
  }
  return response.text();
}
