// Works out what to show for a list that comes in pages. The server does the slicing; this only words it.

export function pageInfo({ total, offset, limit }) {
  if (total === 0) return { offset: 0, label: "No results", hasPrev: false, hasNext: false, prevOffset: 0, nextOffset: 0 };
  // Rows may have been deleted since the last look; never sit on a page that no longer exists.
  const start = offset >= total ? Math.floor((total - 1) / limit) * limit : offset;
  const end = Math.min(start + limit, total);
  const range = end - start === 1 && start === 0 && total === 1 ? "1" : `${start + 1}–${end}`;
  return {
    offset: start,
    label: `${range} of ${total}`,
    hasPrev: start > 0,
    hasNext: end < total,
    prevOffset: Math.max(0, start - limit),
    nextOffset: start + limit,
  };
}
