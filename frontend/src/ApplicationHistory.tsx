import { applicationStatuses, type ApplicationEvent } from "./types";

export function ApplicationHistory({ events }: { events: ApplicationEvent[] }) {
  if (!events.length) return null;
  return (
    <ul className="application-history" aria-label="История заявки">
      {events.map((event) => (
        <li key={event.id}>
          {new Date(event.created_at).toLocaleString("ru-RU")} —{" "}
          {applicationStatuses[event.to_status]}
          {event.points_delta < 0 && ` · штраф: ${event.points_delta} балл(ов)`}
          {event.comment && <p className="prewrap">{event.comment}</p>}
        </li>
      ))}
    </ul>
  );
}
