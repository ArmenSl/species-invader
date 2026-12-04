// The typed client of the backend API, generated from the domain model "LuxBiodiversity".
// The backend generated with every HTTP method (as the web app generator does) serves exactly these
// routes; its api_contract.json and API.md describe them. Regenerating rewrites this file: put your
// own calls elsewhere.
//
// Every function returns the plain value: a record, an array of records, a count. The
// backend's wrappers (`{"task": ..., "tag_ids": [...]}`, `{"tags_count": ..., "tags": [...]}`,
// `{"params": {...}}`) never reach the caller. Every failure is thrown as one ApiError.
// Requests go through axios, so the app's axios defaults and interceptors apply to them.
//
// The names this file fixes start with "api"/"Api"/"API" and never end in "Api"; the objects
// generated per class end in "Api" (`taskApi`), so no class name can collide with them.
import axios from "axios";
import type * as T from "./types";

/** The backend's address (VITE_API_URL, without a trailing slash): the one place it is defined. */
export const API_BASE_URL: string = String(import.meta.env.VITE_API_URL || "http://localhost:8000").replace(/\/+$/, "");

/** GET /<class>/paginated/. */
export interface ApiPage<Item> {
  total: number;
  skip: number;
  limit: number;
  data: Item[];
}

/** POST /<class>/bulk/. */
export interface ApiBulkCreateResult<Id> {
  created_count: number;
  created_ids: Id[];
  message: string;
}

/** DELETE /<class>/bulk/. */
export interface ApiBulkDeleteResult<Id> {
  deleted_count: number;
  not_found: Id[];
  message: string;
}

/** What a method route returns: its result and anything it printed. */
export interface ApiMethodResult<Result> {
  result: Result;
  output: string | null;
}

/**
 * A failed request. `status` is the HTTP status (0 when the backend was not reached),
 * `message` what to show the user, `fields` the message per invalid body field (422),
 * `body` the response body as the backend sent it.
 */
export class ApiError extends Error {
  status: number;
  fields: Record<string, string>;
  body: unknown;

  constructor(status: number, message: string, fields: Record<string, string> = {}, body: unknown = null) {
    super(message);
    Object.setPrototypeOf(this, ApiError.prototype);
    this.name = "ApiError";
    this.status = status;
    this.fields = fields;
    this.body = body;
  }
}

const apiDescribe = (value: unknown): string => (typeof value === "string" ? value : JSON.stringify(value));

/** Every error body the backend sends: {error, message, detail}, FastAPI's 422 {detail: [...]}, plain text. */
const apiErrorFromResponse = (status: number, body: unknown): ApiError => {
  const data = (body && typeof body === "object" ? body : {}) as Record<string, any>;
  const detail = data.detail;
  if (Array.isArray(detail)) {
    const fields: Record<string, string> = {};
    const parts = detail.map((item: any) => {
      const field = Array.isArray(item?.loc) && item.loc.length ? String(item.loc[item.loc.length - 1]) : "field";
      fields[field] = String(item?.msg ?? "invalid");
      return `${field}: ${fields[field]}`;
    });
    return new ApiError(status, parts.join("; "), fields, body);
  }
  if (detail !== undefined && detail !== null && detail !== "") {
    const message = typeof detail === "object" && typeof detail.message === "string" ? detail.message : apiDescribe(detail);
    return new ApiError(status, message, {}, body);
  }
  if (typeof data.message === "string" && data.message) return new ApiError(status, data.message, {}, body);
  if (typeof body === "string" && body) return new ApiError(status, body, {}, body);
  return new ApiError(status, `Request failed with status ${status}`, {}, body);
};

/** A path joined to API_BASE_URL (an http(s) URL is kept as it is), with its query parameters. */
export const apiUrl = (path: string, query?: object): string => {
  const joined = /^https?:\/\//i.test(path) ? path : API_BASE_URL + (path.startsWith("/") ? path : `/${path}`);
  const params = Object.entries(query || {})
    .filter(([, value]) => value !== undefined && value !== null && value !== "")
    .map(([key, value]) => `${encodeURIComponent(key)}=${encodeURIComponent(String(value))}`);
  if (!params.length) return joined;
  return joined + (joined.includes("?") ? "&" : "?") + params.join("&");
};

/** One request to the backend: the response body, or an ApiError. */
export async function apiRequest<R>(method: string, path: string, options: { query?: object; body?: unknown } = {}): Promise<R> {
  try {
    const response = await axios.request<R>({ method, url: apiUrl(path, options.query), data: options.body });
    return response.data;
  } catch (err) {
    if (!axios.isAxiosError(err)) throw err;
    if (err.response) throw apiErrorFromResponse(err.response.status, err.response.data);
    throw new ApiError(0, "Network error. Please try again.", {}, err);
  }
}

const apiSegment = (value: string | number): string => encodeURIComponent(String(value));

/** The ConservationStatus routes (/conservationstatus/). */
export const conservationStatusApi = {
  /** GET /conservationstatus/ */
  list: (): Promise<T.ConservationStatus[]> => apiRequest<T.ConservationStatus[]>("GET", "/conservationstatus/"),
  /** GET /conservationstatus/?detailed=true: each record with its related records. */
  listDetailed: (): Promise<T.ConservationStatusDetailed[]> =>
    apiRequest<T.ConservationStatusDetailed[]>("GET", "/conservationstatus/", { query: { detailed: true } }),
  /** GET /conservationstatus/count/ */
  count: async (): Promise<number> => (await apiRequest<{ count: number }>("GET", "/conservationstatus/count/")).count,
  /** GET /conservationstatus/paginated/: `limit` records from `skip` on (defaults 0 and 100). */
  page: (query: { skip?: number; limit?: number } = {}): Promise<ApiPage<T.ConservationStatus>> =>
    apiRequest<ApiPage<T.ConservationStatus>>("GET", "/conservationstatus/paginated/", { query: { skip: query.skip, limit: query.limit } }),
  /** GET /conservationstatus/search/ */
  search: (filters: T.ConservationStatusSearch): Promise<T.ConservationStatus[]> =>
    apiRequest<T.ConservationStatus[]>("GET", "/conservationstatus/search/", { query: filters }),
  /** GET /conservationstatus/{conservationstatus_id}/ */
  get: async (conservationstatus_id: number): Promise<T.ConservationStatus> =>
    (await apiRequest<{ conservationstatus: T.ConservationStatus }>("GET", `/conservationstatus/${apiSegment(conservationstatus_id)}/`)).conservationstatus,
  /** POST /conservationstatus/ */
  create: async (body: T.ConservationStatusCreate): Promise<T.ConservationStatus> =>
    (await apiRequest<{ conservationstatus: T.ConservationStatus }>("POST", `/conservationstatus/`, { body })).conservationstatus,
  /** POST /conservationstatus/bulk/ */
  bulkCreate: (items: T.ConservationStatusCreate[]): Promise<ApiBulkCreateResult<number>> =>
    apiRequest<ApiBulkCreateResult<number>>("POST", "/conservationstatus/bulk/", { body: items }),
  /** PUT /conservationstatus/{conservationstatus_id}/: replaces every field. */
  update: async (conservationstatus_id: number, body: T.ConservationStatusCreate): Promise<T.ConservationStatus> =>
    (await apiRequest<{ conservationstatus: T.ConservationStatus }>("PUT", `/conservationstatus/${apiSegment(conservationstatus_id)}/`, { body })).conservationstatus,
  /** DELETE /conservationstatus/{conservationstatus_id}/: returns the deleted record. */
  delete: (conservationstatus_id: number): Promise<T.ConservationStatus> =>
    apiRequest<T.ConservationStatus>("DELETE", `/conservationstatus/${apiSegment(conservationstatus_id)}/`),
  /** DELETE /conservationstatus/bulk/ */
  bulkDelete: (ids: number[]): Promise<ApiBulkDeleteResult<number>> =>
    apiRequest<ApiBulkDeleteResult<number>>("DELETE", "/conservationstatus/bulk/", { body: ids }),
  relations: {
    taxa: {
      /** GET /conservationstatus/{conservationstatus_id}/taxa/: the related Taxon records. */
      list: async (conservationstatus_id: number): Promise<T.Taxon[]> =>
        (await apiRequest<{ taxa: T.Taxon[] }>("GET", `/conservationstatus/${apiSegment(conservationstatus_id)}/taxa/`)).taxa,
      /** POST /conservationstatus/{conservationstatus_id}/taxa/{taxon_id}/ */
      add: async (conservationstatus_id: number, taxon_id: number): Promise<void> => {
        await apiRequest("POST", `/conservationstatus/${apiSegment(conservationstatus_id)}/taxa/${apiSegment(taxon_id)}/`);
      },
      /** DELETE /conservationstatus/{conservationstatus_id}/taxa/{taxon_id}/ */
      remove: async (conservationstatus_id: number, taxon_id: number): Promise<void> => {
        await apiRequest("DELETE", `/conservationstatus/${apiSegment(conservationstatus_id)}/taxa/${apiSegment(taxon_id)}/`);
      },
    },
  },
};

/** The Dataset routes (/dataset/). */
export const datasetApi = {
  /** GET /dataset/ */
  list: (): Promise<T.Dataset[]> => apiRequest<T.Dataset[]>("GET", "/dataset/"),
  /** GET /dataset/?detailed=true: each record with its related records. */
  listDetailed: (): Promise<T.DatasetDetailed[]> =>
    apiRequest<T.DatasetDetailed[]>("GET", "/dataset/", { query: { detailed: true } }),
  /** GET /dataset/count/ */
  count: async (): Promise<number> => (await apiRequest<{ count: number }>("GET", "/dataset/count/")).count,
  /** GET /dataset/paginated/: `limit` records from `skip` on (defaults 0 and 100). */
  page: (query: { skip?: number; limit?: number } = {}): Promise<ApiPage<T.Dataset>> =>
    apiRequest<ApiPage<T.Dataset>>("GET", "/dataset/paginated/", { query: { skip: query.skip, limit: query.limit } }),
  /** GET /dataset/search/ */
  search: (filters: T.DatasetSearch): Promise<T.Dataset[]> =>
    apiRequest<T.Dataset[]>("GET", "/dataset/search/", { query: filters }),
  /** GET /dataset/{dataset_id}/ */
  get: async (dataset_id: number): Promise<T.Dataset> =>
    (await apiRequest<{ dataset: T.Dataset }>("GET", `/dataset/${apiSegment(dataset_id)}/`)).dataset,
  /** POST /dataset/ */
  create: async (body: T.DatasetCreate): Promise<T.Dataset> =>
    (await apiRequest<{ dataset: T.Dataset }>("POST", `/dataset/`, { body })).dataset,
  /** POST /dataset/bulk/ */
  bulkCreate: (items: T.DatasetCreate[]): Promise<ApiBulkCreateResult<number>> =>
    apiRequest<ApiBulkCreateResult<number>>("POST", "/dataset/bulk/", { body: items }),
  /** PUT /dataset/{dataset_id}/: replaces every field. */
  update: async (dataset_id: number, body: T.DatasetCreate): Promise<T.Dataset> =>
    (await apiRequest<{ dataset: T.Dataset }>("PUT", `/dataset/${apiSegment(dataset_id)}/`, { body })).dataset,
  /** DELETE /dataset/{dataset_id}/: returns the deleted record. */
  delete: (dataset_id: number): Promise<T.Dataset> =>
    apiRequest<T.Dataset>("DELETE", `/dataset/${apiSegment(dataset_id)}/`),
  /** DELETE /dataset/bulk/ */
  bulkDelete: (ids: number[]): Promise<ApiBulkDeleteResult<number>> =>
    apiRequest<ApiBulkDeleteResult<number>>("DELETE", "/dataset/bulk/", { body: ids }),
  relations: {
    occurrences: {
      /** GET /dataset/{dataset_id}/occurrences/: the related Occurrence records. */
      list: async (dataset_id: number): Promise<T.Occurrence[]> =>
        (await apiRequest<{ occurrences: T.Occurrence[] }>("GET", `/dataset/${apiSegment(dataset_id)}/occurrences/`)).occurrences,
    },
  },
};

/** The DatasetSummary routes (/datasetsummary/). */
export const datasetSummaryApi = {
  /** GET /datasetsummary/ */
  list: (): Promise<T.DatasetSummary[]> => apiRequest<T.DatasetSummary[]>("GET", "/datasetsummary/"),
  /** GET /datasetsummary/count/ */
  count: async (): Promise<number> => (await apiRequest<{ count: number }>("GET", "/datasetsummary/count/")).count,
  /** GET /datasetsummary/paginated/: `limit` records from `skip` on (defaults 0 and 100). */
  page: (query: { skip?: number; limit?: number } = {}): Promise<ApiPage<T.DatasetSummary>> =>
    apiRequest<ApiPage<T.DatasetSummary>>("GET", "/datasetsummary/paginated/", { query: { skip: query.skip, limit: query.limit } }),
  /** GET /datasetsummary/search/ */
  search: (filters: T.DatasetSummarySearch): Promise<T.DatasetSummary[]> =>
    apiRequest<T.DatasetSummary[]>("GET", "/datasetsummary/search/", { query: filters }),
  /** GET /datasetsummary/{datasetsummary_id}/ */
  get: async (datasetsummary_id: number): Promise<T.DatasetSummary> =>
    (await apiRequest<{ datasetsummary: T.DatasetSummary }>("GET", `/datasetsummary/${apiSegment(datasetsummary_id)}/`)).datasetsummary,
  /** POST /datasetsummary/ */
  create: async (body: T.DatasetSummaryCreate): Promise<T.DatasetSummary> =>
    apiRequest<T.DatasetSummary>("POST", `/datasetsummary/`, { body }),
  /** POST /datasetsummary/bulk/ */
  bulkCreate: (items: T.DatasetSummaryCreate[]): Promise<ApiBulkCreateResult<number>> =>
    apiRequest<ApiBulkCreateResult<number>>("POST", "/datasetsummary/bulk/", { body: items }),
  /** PUT /datasetsummary/{datasetsummary_id}/: replaces every field. */
  update: async (datasetsummary_id: number, body: T.DatasetSummaryCreate): Promise<T.DatasetSummary> =>
    apiRequest<T.DatasetSummary>("PUT", `/datasetsummary/${apiSegment(datasetsummary_id)}/`, { body }),
  /** DELETE /datasetsummary/{datasetsummary_id}/: returns the deleted record. */
  delete: (datasetsummary_id: number): Promise<T.DatasetSummary> =>
    apiRequest<T.DatasetSummary>("DELETE", `/datasetsummary/${apiSegment(datasetsummary_id)}/`),
  /** DELETE /datasetsummary/bulk/ */
  bulkDelete: (ids: number[]): Promise<ApiBulkDeleteResult<number>> =>
    apiRequest<ApiBulkDeleteResult<number>>("DELETE", "/datasetsummary/bulk/", { body: ids }),
};

/** The Event routes (/event/). */
export const eventApi = {
  /** GET /event/ */
  list: (): Promise<T.Event[]> => apiRequest<T.Event[]>("GET", "/event/"),
  /** GET /event/?detailed=true: each record with its related records. */
  listDetailed: (): Promise<T.EventDetailed[]> =>
    apiRequest<T.EventDetailed[]>("GET", "/event/", { query: { detailed: true } }),
  /** GET /event/count/ */
  count: async (): Promise<number> => (await apiRequest<{ count: number }>("GET", "/event/count/")).count,
  /** GET /event/paginated/: `limit` records from `skip` on (defaults 0 and 100). */
  page: (query: { skip?: number; limit?: number } = {}): Promise<ApiPage<T.Event>> =>
    apiRequest<ApiPage<T.Event>>("GET", "/event/paginated/", { query: { skip: query.skip, limit: query.limit } }),
  /** GET /event/search/ */
  search: (filters: T.EventSearch): Promise<T.Event[]> =>
    apiRequest<T.Event[]>("GET", "/event/search/", { query: filters }),
  /** GET /event/{event_id}/ */
  get: async (event_id: number): Promise<T.Event> =>
    (await apiRequest<{ event: T.Event }>("GET", `/event/${apiSegment(event_id)}/`)).event,
  /** POST /event/ */
  create: async (body: T.EventCreate): Promise<T.Event> =>
    (await apiRequest<{ event: T.Event }>("POST", `/event/`, { body })).event,
  /** POST /event/bulk/ */
  bulkCreate: (items: T.EventCreate[]): Promise<ApiBulkCreateResult<number>> =>
    apiRequest<ApiBulkCreateResult<number>>("POST", "/event/bulk/", { body: items }),
  /** PUT /event/{event_id}/: replaces every field. */
  update: async (event_id: number, body: T.EventCreate): Promise<T.Event> =>
    (await apiRequest<{ event: T.Event }>("PUT", `/event/${apiSegment(event_id)}/`, { body })).event,
  /** DELETE /event/{event_id}/: returns the deleted record. */
  delete: (event_id: number): Promise<T.Event> =>
    apiRequest<T.Event>("DELETE", `/event/${apiSegment(event_id)}/`),
  /** DELETE /event/bulk/ */
  bulkDelete: (ids: number[]): Promise<ApiBulkDeleteResult<number>> =>
    apiRequest<ApiBulkDeleteResult<number>>("DELETE", "/event/bulk/", { body: ids }),
  relations: {
    occurrences: {
      /** GET /event/{event_id}/occurrences/: the related Occurrence records. */
      list: async (event_id: number): Promise<T.Occurrence[]> =>
        (await apiRequest<{ occurrences: T.Occurrence[] }>("GET", `/event/${apiSegment(event_id)}/occurrences/`)).occurrences,
    },
  },
};

/** The KingdomSummary routes (/kingdomsummary/). */
export const kingdomSummaryApi = {
  /** GET /kingdomsummary/ */
  list: (): Promise<T.KingdomSummary[]> => apiRequest<T.KingdomSummary[]>("GET", "/kingdomsummary/"),
  /** GET /kingdomsummary/count/ */
  count: async (): Promise<number> => (await apiRequest<{ count: number }>("GET", "/kingdomsummary/count/")).count,
  /** GET /kingdomsummary/paginated/: `limit` records from `skip` on (defaults 0 and 100). */
  page: (query: { skip?: number; limit?: number } = {}): Promise<ApiPage<T.KingdomSummary>> =>
    apiRequest<ApiPage<T.KingdomSummary>>("GET", "/kingdomsummary/paginated/", { query: { skip: query.skip, limit: query.limit } }),
  /** GET /kingdomsummary/search/ */
  search: (filters: T.KingdomSummarySearch): Promise<T.KingdomSummary[]> =>
    apiRequest<T.KingdomSummary[]>("GET", "/kingdomsummary/search/", { query: filters }),
  /** GET /kingdomsummary/{kingdomsummary_id}/ */
  get: async (kingdomsummary_id: number): Promise<T.KingdomSummary> =>
    (await apiRequest<{ kingdomsummary: T.KingdomSummary }>("GET", `/kingdomsummary/${apiSegment(kingdomsummary_id)}/`)).kingdomsummary,
  /** POST /kingdomsummary/ */
  create: async (body: T.KingdomSummaryCreate): Promise<T.KingdomSummary> =>
    apiRequest<T.KingdomSummary>("POST", `/kingdomsummary/`, { body }),
  /** POST /kingdomsummary/bulk/ */
  bulkCreate: (items: T.KingdomSummaryCreate[]): Promise<ApiBulkCreateResult<number>> =>
    apiRequest<ApiBulkCreateResult<number>>("POST", "/kingdomsummary/bulk/", { body: items }),
  /** PUT /kingdomsummary/{kingdomsummary_id}/: replaces every field. */
  update: async (kingdomsummary_id: number, body: T.KingdomSummaryCreate): Promise<T.KingdomSummary> =>
    apiRequest<T.KingdomSummary>("PUT", `/kingdomsummary/${apiSegment(kingdomsummary_id)}/`, { body }),
  /** DELETE /kingdomsummary/{kingdomsummary_id}/: returns the deleted record. */
  delete: (kingdomsummary_id: number): Promise<T.KingdomSummary> =>
    apiRequest<T.KingdomSummary>("DELETE", `/kingdomsummary/${apiSegment(kingdomsummary_id)}/`),
  /** DELETE /kingdomsummary/bulk/ */
  bulkDelete: (ids: number[]): Promise<ApiBulkDeleteResult<number>> =>
    apiRequest<ApiBulkDeleteResult<number>>("DELETE", "/kingdomsummary/bulk/", { body: ids }),
};

/** The Location routes (/location/). */
export const locationApi = {
  /** GET /location/ */
  list: (): Promise<T.Location[]> => apiRequest<T.Location[]>("GET", "/location/"),
  /** GET /location/?detailed=true: each record with its related records. */
  listDetailed: (): Promise<T.LocationDetailed[]> =>
    apiRequest<T.LocationDetailed[]>("GET", "/location/", { query: { detailed: true } }),
  /** GET /location/count/ */
  count: async (): Promise<number> => (await apiRequest<{ count: number }>("GET", "/location/count/")).count,
  /** GET /location/paginated/: `limit` records from `skip` on (defaults 0 and 100). */
  page: (query: { skip?: number; limit?: number } = {}): Promise<ApiPage<T.Location>> =>
    apiRequest<ApiPage<T.Location>>("GET", "/location/paginated/", { query: { skip: query.skip, limit: query.limit } }),
  /** GET /location/search/ */
  search: (filters: T.LocationSearch): Promise<T.Location[]> =>
    apiRequest<T.Location[]>("GET", "/location/search/", { query: filters }),
  /** GET /location/{location_id}/ */
  get: async (location_id: number): Promise<T.Location> =>
    (await apiRequest<{ location: T.Location }>("GET", `/location/${apiSegment(location_id)}/`)).location,
  /** POST /location/ */
  create: async (body: T.LocationCreate): Promise<T.Location> =>
    (await apiRequest<{ location: T.Location }>("POST", `/location/`, { body })).location,
  /** POST /location/bulk/ */
  bulkCreate: (items: T.LocationCreate[]): Promise<ApiBulkCreateResult<number>> =>
    apiRequest<ApiBulkCreateResult<number>>("POST", "/location/bulk/", { body: items }),
  /** PUT /location/{location_id}/: replaces every field. */
  update: async (location_id: number, body: T.LocationCreate): Promise<T.Location> =>
    (await apiRequest<{ location: T.Location }>("PUT", `/location/${apiSegment(location_id)}/`, { body })).location,
  /** DELETE /location/{location_id}/: returns the deleted record. */
  delete: (location_id: number): Promise<T.Location> =>
    apiRequest<T.Location>("DELETE", `/location/${apiSegment(location_id)}/`),
  /** DELETE /location/bulk/ */
  bulkDelete: (ids: number[]): Promise<ApiBulkDeleteResult<number>> =>
    apiRequest<ApiBulkDeleteResult<number>>("DELETE", "/location/bulk/", { body: ids }),
  relations: {
    occurrences: {
      /** GET /location/{location_id}/occurrences/: the related Occurrence records. */
      list: async (location_id: number): Promise<T.Occurrence[]> =>
        (await apiRequest<{ occurrences: T.Occurrence[] }>("GET", `/location/${apiSegment(location_id)}/occurrences/`)).occurrences,
    },
  },
};

/** The MapCell routes (/mapcell/). */
export const mapCellApi = {
  /** GET /mapcell/ */
  list: (): Promise<T.MapCell[]> => apiRequest<T.MapCell[]>("GET", "/mapcell/"),
  /** GET /mapcell/count/ */
  count: async (): Promise<number> => (await apiRequest<{ count: number }>("GET", "/mapcell/count/")).count,
  /** GET /mapcell/paginated/: `limit` records from `skip` on (defaults 0 and 100). */
  page: (query: { skip?: number; limit?: number } = {}): Promise<ApiPage<T.MapCell>> =>
    apiRequest<ApiPage<T.MapCell>>("GET", "/mapcell/paginated/", { query: { skip: query.skip, limit: query.limit } }),
  /** GET /mapcell/search/ */
  search: (filters: T.MapCellSearch): Promise<T.MapCell[]> =>
    apiRequest<T.MapCell[]>("GET", "/mapcell/search/", { query: filters }),
  /** GET /mapcell/{mapcell_id}/ */
  get: async (mapcell_id: number): Promise<T.MapCell> =>
    (await apiRequest<{ mapcell: T.MapCell }>("GET", `/mapcell/${apiSegment(mapcell_id)}/`)).mapcell,
  /** POST /mapcell/ */
  create: async (body: T.MapCellCreate): Promise<T.MapCell> =>
    apiRequest<T.MapCell>("POST", `/mapcell/`, { body }),
  /** POST /mapcell/bulk/ */
  bulkCreate: (items: T.MapCellCreate[]): Promise<ApiBulkCreateResult<number>> =>
    apiRequest<ApiBulkCreateResult<number>>("POST", "/mapcell/bulk/", { body: items }),
  /** PUT /mapcell/{mapcell_id}/: replaces every field. */
  update: async (mapcell_id: number, body: T.MapCellCreate): Promise<T.MapCell> =>
    apiRequest<T.MapCell>("PUT", `/mapcell/${apiSegment(mapcell_id)}/`, { body }),
  /** DELETE /mapcell/{mapcell_id}/: returns the deleted record. */
  delete: (mapcell_id: number): Promise<T.MapCell> =>
    apiRequest<T.MapCell>("DELETE", `/mapcell/${apiSegment(mapcell_id)}/`),
  /** DELETE /mapcell/bulk/ */
  bulkDelete: (ids: number[]): Promise<ApiBulkDeleteResult<number>> =>
    apiRequest<ApiBulkDeleteResult<number>>("DELETE", "/mapcell/bulk/", { body: ids }),
};

/** The Multimedia routes (/multimedia/). */
export const multimediaApi = {
  /** GET /multimedia/ */
  list: (): Promise<T.Multimedia[]> => apiRequest<T.Multimedia[]>("GET", "/multimedia/"),
  /** GET /multimedia/?detailed=true: each record with its related records. */
  listDetailed: (): Promise<T.MultimediaDetailed[]> =>
    apiRequest<T.MultimediaDetailed[]>("GET", "/multimedia/", { query: { detailed: true } }),
  /** GET /multimedia/count/ */
  count: async (): Promise<number> => (await apiRequest<{ count: number }>("GET", "/multimedia/count/")).count,
  /** GET /multimedia/paginated/: `limit` records from `skip` on (defaults 0 and 100). */
  page: (query: { skip?: number; limit?: number } = {}): Promise<ApiPage<T.Multimedia>> =>
    apiRequest<ApiPage<T.Multimedia>>("GET", "/multimedia/paginated/", { query: { skip: query.skip, limit: query.limit } }),
  /** GET /multimedia/search/ */
  search: (filters: T.MultimediaSearch): Promise<T.Multimedia[]> =>
    apiRequest<T.Multimedia[]>("GET", "/multimedia/search/", { query: filters }),
  /** GET /multimedia/{multimedia_id}/ */
  get: async (multimedia_id: number): Promise<T.Multimedia> =>
    (await apiRequest<{ multimedia: T.Multimedia }>("GET", `/multimedia/${apiSegment(multimedia_id)}/`)).multimedia,
  /** POST /multimedia/ */
  create: async (body: T.MultimediaCreate): Promise<T.Multimedia> =>
    apiRequest<T.Multimedia>("POST", `/multimedia/`, { body }),
  /** POST /multimedia/bulk/ */
  bulkCreate: (items: T.MultimediaCreate[]): Promise<ApiBulkCreateResult<number>> =>
    apiRequest<ApiBulkCreateResult<number>>("POST", "/multimedia/bulk/", { body: items }),
  /** PUT /multimedia/{multimedia_id}/: replaces every field. */
  update: async (multimedia_id: number, body: T.MultimediaCreate): Promise<T.Multimedia> =>
    apiRequest<T.Multimedia>("PUT", `/multimedia/${apiSegment(multimedia_id)}/`, { body }),
  /** DELETE /multimedia/{multimedia_id}/: returns the deleted record. */
  delete: (multimedia_id: number): Promise<T.Multimedia> =>
    apiRequest<T.Multimedia>("DELETE", `/multimedia/${apiSegment(multimedia_id)}/`),
  /** DELETE /multimedia/bulk/ */
  bulkDelete: (ids: number[]): Promise<ApiBulkDeleteResult<number>> =>
    apiRequest<ApiBulkDeleteResult<number>>("DELETE", "/multimedia/bulk/", { body: ids }),
};

/** The Occurrence routes (/occurrence/). */
export const occurrenceApi = {
  /** GET /occurrence/ */
  list: (): Promise<T.Occurrence[]> => apiRequest<T.Occurrence[]>("GET", "/occurrence/"),
  /** GET /occurrence/?detailed=true: each record with its related records. */
  listDetailed: (): Promise<T.OccurrenceDetailed[]> =>
    apiRequest<T.OccurrenceDetailed[]>("GET", "/occurrence/", { query: { detailed: true } }),
  /** GET /occurrence/count/ */
  count: async (): Promise<number> => (await apiRequest<{ count: number }>("GET", "/occurrence/count/")).count,
  /** GET /occurrence/paginated/: `limit` records from `skip` on (defaults 0 and 100). */
  page: (query: { skip?: number; limit?: number } = {}): Promise<ApiPage<T.Occurrence>> =>
    apiRequest<ApiPage<T.Occurrence>>("GET", "/occurrence/paginated/", { query: { skip: query.skip, limit: query.limit } }),
  /** GET /occurrence/search/ */
  search: (filters: T.OccurrenceSearch): Promise<T.Occurrence[]> =>
    apiRequest<T.Occurrence[]>("GET", "/occurrence/search/", { query: filters }),
  /** GET /occurrence/{occurrence_id}/ */
  get: async (occurrence_id: number): Promise<T.Occurrence> =>
    (await apiRequest<{ occurrence: T.Occurrence }>("GET", `/occurrence/${apiSegment(occurrence_id)}/`)).occurrence,
  /** POST /occurrence/ */
  create: async (body: T.OccurrenceCreate): Promise<T.Occurrence> =>
    (await apiRequest<{ occurrence: T.Occurrence }>("POST", `/occurrence/`, { body })).occurrence,
  /** POST /occurrence/bulk/ */
  bulkCreate: (items: T.OccurrenceCreate[]): Promise<ApiBulkCreateResult<number>> =>
    apiRequest<ApiBulkCreateResult<number>>("POST", "/occurrence/bulk/", { body: items }),
  /** PUT /occurrence/{occurrence_id}/: replaces every field. */
  update: async (occurrence_id: number, body: T.OccurrenceCreate): Promise<T.Occurrence> =>
    (await apiRequest<{ occurrence: T.Occurrence }>("PUT", `/occurrence/${apiSegment(occurrence_id)}/`, { body })).occurrence,
  /** DELETE /occurrence/{occurrence_id}/: returns the deleted record. */
  delete: (occurrence_id: number): Promise<T.Occurrence> =>
    apiRequest<T.Occurrence>("DELETE", `/occurrence/${apiSegment(occurrence_id)}/`),
  /** DELETE /occurrence/bulk/ */
  bulkDelete: (ids: number[]): Promise<ApiBulkDeleteResult<number>> =>
    apiRequest<ApiBulkDeleteResult<number>>("DELETE", "/occurrence/bulk/", { body: ids }),
  relations: {
    multimedias: {
      /** GET /occurrence/{occurrence_id}/multimedias/: the related Multimedia records. */
      list: async (occurrence_id: number): Promise<T.Multimedia[]> =>
        (await apiRequest<{ multimedias: T.Multimedia[] }>("GET", `/occurrence/${apiSegment(occurrence_id)}/multimedias/`)).multimedias,
    },
  },
};

/** The SpeciesAtRisk routes (/speciesatrisk/). */
export const speciesAtRiskApi = {
  /** GET /speciesatrisk/ */
  list: (): Promise<T.SpeciesAtRisk[]> => apiRequest<T.SpeciesAtRisk[]>("GET", "/speciesatrisk/"),
  /** GET /speciesatrisk/count/ */
  count: async (): Promise<number> => (await apiRequest<{ count: number }>("GET", "/speciesatrisk/count/")).count,
  /** GET /speciesatrisk/paginated/: `limit` records from `skip` on (defaults 0 and 100). */
  page: (query: { skip?: number; limit?: number } = {}): Promise<ApiPage<T.SpeciesAtRisk>> =>
    apiRequest<ApiPage<T.SpeciesAtRisk>>("GET", "/speciesatrisk/paginated/", { query: { skip: query.skip, limit: query.limit } }),
  /** GET /speciesatrisk/search/ */
  search: (filters: T.SpeciesAtRiskSearch): Promise<T.SpeciesAtRisk[]> =>
    apiRequest<T.SpeciesAtRisk[]>("GET", "/speciesatrisk/search/", { query: filters }),
  /** GET /speciesatrisk/{speciesatrisk_id}/ */
  get: async (speciesatrisk_id: number): Promise<T.SpeciesAtRisk> =>
    (await apiRequest<{ speciesatrisk: T.SpeciesAtRisk }>("GET", `/speciesatrisk/${apiSegment(speciesatrisk_id)}/`)).speciesatrisk,
  /** POST /speciesatrisk/ */
  create: async (body: T.SpeciesAtRiskCreate): Promise<T.SpeciesAtRisk> =>
    apiRequest<T.SpeciesAtRisk>("POST", `/speciesatrisk/`, { body }),
  /** POST /speciesatrisk/bulk/ */
  bulkCreate: (items: T.SpeciesAtRiskCreate[]): Promise<ApiBulkCreateResult<number>> =>
    apiRequest<ApiBulkCreateResult<number>>("POST", "/speciesatrisk/bulk/", { body: items }),
  /** PUT /speciesatrisk/{speciesatrisk_id}/: replaces every field. */
  update: async (speciesatrisk_id: number, body: T.SpeciesAtRiskCreate): Promise<T.SpeciesAtRisk> =>
    apiRequest<T.SpeciesAtRisk>("PUT", `/speciesatrisk/${apiSegment(speciesatrisk_id)}/`, { body }),
  /** DELETE /speciesatrisk/{speciesatrisk_id}/: returns the deleted record. */
  delete: (speciesatrisk_id: number): Promise<T.SpeciesAtRisk> =>
    apiRequest<T.SpeciesAtRisk>("DELETE", `/speciesatrisk/${apiSegment(speciesatrisk_id)}/`),
  /** DELETE /speciesatrisk/bulk/ */
  bulkDelete: (ids: number[]): Promise<ApiBulkDeleteResult<number>> =>
    apiRequest<ApiBulkDeleteResult<number>>("DELETE", "/speciesatrisk/bulk/", { body: ids }),
};

/** The Taxon routes (/taxon/). */
export const taxonApi = {
  /** GET /taxon/ */
  list: (): Promise<T.Taxon[]> => apiRequest<T.Taxon[]>("GET", "/taxon/"),
  /** GET /taxon/?detailed=true: each record with its related records. */
  listDetailed: (): Promise<T.TaxonDetailed[]> =>
    apiRequest<T.TaxonDetailed[]>("GET", "/taxon/", { query: { detailed: true } }),
  /** GET /taxon/count/ */
  count: async (): Promise<number> => (await apiRequest<{ count: number }>("GET", "/taxon/count/")).count,
  /** GET /taxon/paginated/: `limit` records from `skip` on (defaults 0 and 100). */
  page: (query: { skip?: number; limit?: number } = {}): Promise<ApiPage<T.Taxon>> =>
    apiRequest<ApiPage<T.Taxon>>("GET", "/taxon/paginated/", { query: { skip: query.skip, limit: query.limit } }),
  /** GET /taxon/search/ */
  search: (filters: T.TaxonSearch): Promise<T.Taxon[]> =>
    apiRequest<T.Taxon[]>("GET", "/taxon/search/", { query: filters }),
  /** GET /taxon/{taxon_id}/ */
  get: async (taxon_id: number): Promise<T.Taxon> =>
    (await apiRequest<{ taxon: T.Taxon }>("GET", `/taxon/${apiSegment(taxon_id)}/`)).taxon,
  /** POST /taxon/ */
  create: async (body: T.TaxonCreate): Promise<T.Taxon> =>
    (await apiRequest<{ taxon: T.Taxon }>("POST", `/taxon/`, { body })).taxon,
  /** POST /taxon/bulk/ */
  bulkCreate: (items: T.TaxonCreate[]): Promise<ApiBulkCreateResult<number>> =>
    apiRequest<ApiBulkCreateResult<number>>("POST", "/taxon/bulk/", { body: items }),
  /** PUT /taxon/{taxon_id}/: replaces every field. */
  update: async (taxon_id: number, body: T.TaxonCreate): Promise<T.Taxon> =>
    (await apiRequest<{ taxon: T.Taxon }>("PUT", `/taxon/${apiSegment(taxon_id)}/`, { body })).taxon,
  /** DELETE /taxon/{taxon_id}/: returns the deleted record. */
  delete: (taxon_id: number): Promise<T.Taxon> =>
    apiRequest<T.Taxon>("DELETE", `/taxon/${apiSegment(taxon_id)}/`),
  /** DELETE /taxon/bulk/ */
  bulkDelete: (ids: number[]): Promise<ApiBulkDeleteResult<number>> =>
    apiRequest<ApiBulkDeleteResult<number>>("DELETE", "/taxon/bulk/", { body: ids }),
  relations: {
    conservation_statuses: {
      /** GET /taxon/{taxon_id}/conservation_statuses/: the related ConservationStatus records. */
      list: async (taxon_id: number): Promise<T.ConservationStatus[]> =>
        (await apiRequest<{ conservation_statuses: T.ConservationStatus[] }>("GET", `/taxon/${apiSegment(taxon_id)}/conservation_statuses/`)).conservation_statuses,
      /** POST /taxon/{taxon_id}/conservation_statuses/{conservationstatus_id}/ */
      add: async (taxon_id: number, conservationstatus_id: number): Promise<void> => {
        await apiRequest("POST", `/taxon/${apiSegment(taxon_id)}/conservation_statuses/${apiSegment(conservationstatus_id)}/`);
      },
      /** DELETE /taxon/{taxon_id}/conservation_statuses/{conservationstatus_id}/ */
      remove: async (taxon_id: number, conservationstatus_id: number): Promise<void> => {
        await apiRequest("DELETE", `/taxon/${apiSegment(taxon_id)}/conservation_statuses/${apiSegment(conservationstatus_id)}/`);
      },
    },
    occurrences: {
      /** GET /taxon/{taxon_id}/occurrences/: the related Occurrence records. */
      list: async (taxon_id: number): Promise<T.Occurrence[]> =>
        (await apiRequest<{ occurrences: T.Occurrence[] }>("GET", `/taxon/${apiSegment(taxon_id)}/occurrences/`)).occurrences,
    },
  },
};

/** The YearSummary routes (/yearsummary/). */
export const yearSummaryApi = {
  /** GET /yearsummary/ */
  list: (): Promise<T.YearSummary[]> => apiRequest<T.YearSummary[]>("GET", "/yearsummary/"),
  /** GET /yearsummary/count/ */
  count: async (): Promise<number> => (await apiRequest<{ count: number }>("GET", "/yearsummary/count/")).count,
  /** GET /yearsummary/paginated/: `limit` records from `skip` on (defaults 0 and 100). */
  page: (query: { skip?: number; limit?: number } = {}): Promise<ApiPage<T.YearSummary>> =>
    apiRequest<ApiPage<T.YearSummary>>("GET", "/yearsummary/paginated/", { query: { skip: query.skip, limit: query.limit } }),
  /** GET /yearsummary/search/ */
  search: (filters: T.YearSummarySearch): Promise<T.YearSummary[]> =>
    apiRequest<T.YearSummary[]>("GET", "/yearsummary/search/", { query: filters }),
  /** GET /yearsummary/{yearsummary_id}/ */
  get: async (yearsummary_id: number): Promise<T.YearSummary> =>
    (await apiRequest<{ yearsummary: T.YearSummary }>("GET", `/yearsummary/${apiSegment(yearsummary_id)}/`)).yearsummary,
  /** POST /yearsummary/ */
  create: async (body: T.YearSummaryCreate): Promise<T.YearSummary> =>
    apiRequest<T.YearSummary>("POST", `/yearsummary/`, { body }),
  /** POST /yearsummary/bulk/ */
  bulkCreate: (items: T.YearSummaryCreate[]): Promise<ApiBulkCreateResult<number>> =>
    apiRequest<ApiBulkCreateResult<number>>("POST", "/yearsummary/bulk/", { body: items }),
  /** PUT /yearsummary/{yearsummary_id}/: replaces every field. */
  update: async (yearsummary_id: number, body: T.YearSummaryCreate): Promise<T.YearSummary> =>
    apiRequest<T.YearSummary>("PUT", `/yearsummary/${apiSegment(yearsummary_id)}/`, { body }),
  /** DELETE /yearsummary/{yearsummary_id}/: returns the deleted record. */
  delete: (yearsummary_id: number): Promise<T.YearSummary> =>
    apiRequest<T.YearSummary>("DELETE", `/yearsummary/${apiSegment(yearsummary_id)}/`),
  /** DELETE /yearsummary/bulk/ */
  bulkDelete: (ids: number[]): Promise<ApiBulkDeleteResult<number>> =>
    apiRequest<ApiBulkDeleteResult<number>>("DELETE", "/yearsummary/bulk/", { body: ids }),
};

/** The routes every generated backend has. */
export const apiSystem = {
  /** GET / */
  root: (): Promise<{ name: string; version: string; status: string }> => apiRequest("GET", "/"),
  /** GET /health */
  health: (): Promise<{ status: string; timestamp: string; database: string }> => apiRequest("GET", "/health"),
  /** GET /statistics: `<class>_count` per class and `total_entities`. */
  statistics: (): Promise<Record<string, number>> => apiRequest("GET", "/statistics"),
};