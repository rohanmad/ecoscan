export type ScoreComponent = {
  name: string;
  weight: number;
  score: number;
  weighted: number;
  detail: string;
};

export type ScoreResult = {
  known: boolean;
  grade: string | null;
  score: number | null;
  components?: ScoreComponent[];
  metrics?: Record<string, number | string | null>;
};

export type Product = {
  code: string;
  name: string;
  brand: string | null;
  category: string | null;
  image_url: string | null;
  quantity: string | null;
  eco: ScoreResult;
  health?: ScoreResult;
  nutri_grade: string | null;
  nova_group: number | null;
};

export type Alternative = Product & {
  eco_gain: number;
  /** Share of the scanned product's specific categories this alternative also has (0-1). */
  similarity: number;
};

export type AlternativesResponse = {
  product: Product;
  category: string | null;
  alternatives: Alternative[];
  note: string | null;
  pool_size: number;
  attribution: string;
};

export type SearchResponse = {
  results: Product[];
  attribution: string;
};

export class ApiError extends Error {
  readonly status: number;
  readonly retryAfter: number | null;

  constructor(message: string, status: number, retryAfter: number | null = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.retryAfter = retryAfter;
  }
}

async function getJson<T>(path: string): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`);
  } catch {
    throw new ApiError("Can't reach the EcoSwap server. Is the backend running?", 0);
  }

  if (!response.ok) {
    let message = `Request failed (${response.status}).`;
    try {
      const body = (await response.json()) as { detail?: unknown };
      if (typeof body.detail === "string") message = body.detail;
    } catch {
      // Keep the generic message when the body is not JSON.
    }
    const retryAfter = Number(response.headers.get("Retry-After"));
    throw new ApiError(message, response.status, Number.isFinite(retryAfter) ? retryAfter : null);
  }
  return (await response.json()) as T;
}

export const api = {
  product: (code: string) => getJson<Product>(`/products/${code}`),
  alternatives: (code: string, limit = 5) =>
    getJson<AlternativesResponse>(`/products/${code}/alternatives?limit=${limit}`),
  search: (query: string) =>
    getJson<SearchResponse>(`/search?q=${encodeURIComponent(query)}`),
  topRated: (category?: string, sort: "eco" | "health" | "both" = "eco", limit = 20) => {
    const params = new URLSearchParams({ sort, limit: String(limit) });
    if (category) params.set("category", category);
    return getJson<SearchResponse>(`/top-rated?${params.toString()}`);
  },
};

/** Barcodes are 8-14 digits (EAN-8, UPC-A, EAN-13, GTIN-14). */
export function isBarcode(value: string): boolean {
  return /^\d{8,14}$/.test(value.trim());
}
