import type { InfiniteData, QueryClient } from "@tanstack/react-query";
import { infiniteQueryOptions, keepPreviousData, queryOptions, useInfiniteQuery, useQuery, useQueryClient } from "@tanstack/react-query";
import type { Featured, Show, ShowDetail } from "../domain/show";
import type { EventsApi, EventsQuery, ShowsPage, ShowsQuery } from "./events-api";
import { eventsApi } from "./events-api";
import { VISIBLE_CATEGORY } from "../application/visible-category";

/** What GET /events can filter by; the cursor is handled by the query. */
export type EventFilters = Omit<EventsQuery, "cursor" | "limit">;

/** Empty filters ask for the same events as no filter, so they share its cache entry. Key order
 * needs no care: TanStack Query hashes object keys sorted. */
function withoutEmpty<T extends object>(value: T): T {
  return Object.fromEntries(Object.entries(value).filter(([, v]) => v !== undefined && v !== null && v !== "" && !(Array.isArray(v) && v.length === 0))) as T;
}

/** What GET /shows can filter and sort by; the cursor is handled by the query. */
export type ShowFilters = Omit<ShowsQuery, "cursor">;

export const eventKeys = {
  all: ["events"] as const,
  list: (filters: EventFilters) => ["events", "list", withoutEmpty(filters)] as const,
  detail: (id: string) => ["events", "detail", id] as const,
  venues: ["venues", VISIBLE_CATEGORY] as const,
  shows: (filters: ShowFilters) => ["shows", "list", VISIBLE_CATEGORY, withoutEmpty(filters)] as const,
  featured: ["featured", VISIBLE_CATEGORY] as const,
  show: (id: string) => ["shows", "detail", id] as const,
  venueShows: (venue: string) => ["shows", "venue", VISIBLE_CATEGORY, venue] as const,
};

/** Upcoming events, a page at a time: each next page is asked for with the previous next_cursor. */
export function eventsQueryOptions(api: EventsApi, filters: EventFilters = {}) {
  return infiniteQueryOptions({
    queryKey: eventKeys.list(filters),
    queryFn: ({ pageParam }) => api.listEvents({ ...filters, cursor: pageParam }),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (last) => last.nextCursor ?? undefined,
  });
}

export function eventQueryOptions(api: EventsApi, id: string) {
  return queryOptions({ queryKey: eventKeys.detail(id), queryFn: () => api.getEvent(id) });
}

export function venuesQueryOptions(api: EventsApi) {
  return queryOptions({ queryKey: eventKeys.venues, queryFn: () => api.listVenues({ category: VISIBLE_CATEGORY }) });
}

/** Upcoming shows of the kind the app shows (VISIBLE_CATEGORY), a page at a time, like eventsQueryOptions. */
/** `keepPrevious`: while other filters load, the previous results stay on screen instead of an empty list. */
export function showsQueryOptions(api: EventsApi, filters: ShowFilters = {}, { keepPrevious = false } = {}) {
  return infiniteQueryOptions({
    placeholderData: keepPrevious ? keepPreviousData : undefined,
    queryKey: eventKeys.shows(filters),
    queryFn: ({ pageParam }) => api.listShows({ ...filters, category: VISIBLE_CATEGORY, cursor: pageParam }),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (last) => last.nextCursor ?? undefined,
  });
}

/** Enough shows at one venue for a show page's "more at" row (4) plus the page's own show, which it leaves out. */
const VENUE_SHOWS_LIMIT = 5;

/** The soonest shows at one venue, first page only. */
export function venueShowsQueryOptions(api: EventsApi, venue: string) {
  return queryOptions({
    queryKey: eventKeys.venueShows(venue),
    queryFn: async () => (await api.listShows({ venue: [venue], limit: VENUE_SHOWS_LIMIT, category: VISIBLE_CATEGORY })).items,
  });
}

type CachedShows = InfiniteData<ShowsPage> | Featured | Show[] | ShowDetail | null | undefined;

function showsIn(data: CachedShows): Show[] {
  if (!data) return [];
  if (Array.isArray(data)) return data;
  if ("pages" in data) return data.pages.flatMap((page) => page.items);
  if ("kind" in data) return data.items;
  return [];
}

/** The show as a list already loaded it (a listing page, the featured fan, a venue row), so its page
 * can be drawn at once; the list has everything but the venue's location. */
export function cachedShow(client: QueryClient, id: string): ShowDetail | undefined {
  const cached = [...client.getQueriesData<CachedShows>({ queryKey: ["shows"] }), ...client.getQueriesData<CachedShows>({ queryKey: eventKeys.featured })];
  for (const [, data] of cached) {
    const show = showsIn(data).find((item) => item.id === id);
    if (show) return { ...show, venueLocation: null };
  }
  return undefined;
}

/** One show for its page; null when it does not exist. With `client`, the page shows the cached
 * show while its detail loads. */
export function showQueryOptions(api: EventsApi, id: string, client?: QueryClient) {
  return queryOptions({
    queryKey: eventKeys.show(id),
    queryFn: () => api.getShow(id),
    placeholderData: client ? () => cachedShow(client, id) : undefined,
  });
}

/** Starts loading a show's page before it opens (on press-in or hover), so the page waits less. */
export function prefetchShow(client: QueryClient, id: string) {
  void client.prefetchQuery(showQueryOptions(eventsApi(), id));
}

export function featuredQueryOptions(api: EventsApi) {
  return queryOptions({ queryKey: eventKeys.featured, queryFn: () => api.getFeatured({ category: VISIBLE_CATEGORY }) });
}

export const useEvents = (filters: EventFilters = {}) => useInfiniteQuery(eventsQueryOptions(eventsApi(), filters));
export const useEvent = (id: string) => useQuery(eventQueryOptions(eventsApi(), id));
export const useVenues = () => useQuery(venuesQueryOptions(eventsApi()));
export const useShows = (filters: ShowFilters = {}, options: { keepPrevious?: boolean } = {}) =>
  useInfiniteQuery(showsQueryOptions(eventsApi(), filters, options));
export const useFeatured = () => useQuery(featuredQueryOptions(eventsApi()));
export const useShow = (id: string) => {
  const client = useQueryClient();
  return useQuery(showQueryOptions(eventsApi(), id, client));
};
export const useVenueShows = (venue: string) => useQuery(venueShowsQueryOptions(eventsApi(), venue));
